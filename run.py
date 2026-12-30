"""Runs the jobs against a Brumwork server through its web API.

    BRUM_ACCOUNTS=accounts.json python3 run.py --suite hard

accounts.json is a list of {"email", "password"}: one throwaway account per round. BRUM_URL defaults to https://dev.brumwork.com. Python standard library only.

Every job gets a new twin, set up as the app sets up any twin.

A run is void, kept as *.voidN.json and tried again (twice at most) only when it could not be a
fair attempt: the server returned an error to the runner, no model call succeeded, or the twin
reached for its computer and the computer never answered. Everything else counts, including a
timeout.
"""
from __future__ import annotations

import argparse
import base64
import importlib
import json
import os
import pathlib
import re
import sys
import threading
import time
import urllib.error
import urllib.request
from http.cookiejar import CookieJar
from types import SimpleNamespace

ROOT = pathlib.Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
BASE = os.environ.get("BRUM_URL", "https://dev.brumwork.com").rstrip("/")
TURN_LIMIT_S = 900

class Client:
    def __init__(self, email, password):
        self.open = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(CookieJar())).open
        self.json("POST", "/api/auth/signin", {"email": email, "password": password})

    def raw(self, method, path, body=None, timeout=90):
        data = None if body is None else json.dumps(body).encode()
        req = urllib.request.Request(BASE + path, data=data, method=method,
                                     headers={"Content-Type": "application/json", "User-Agent": "brum-eval/2"})
        with self.open(req, timeout=timeout) as resp:
            return resp.read()

    def json(self, method, path, body=None):
        out = self.raw(method, path, body)
        return json.loads(out) if out else {}


def as_list(value, key):
    return value if isinstance(value, list) else value.get(key, [])


def turn(client, thread, content, attachment_ids=()):
    """Sends one message and waits for the twin to finish. Returns (seconds, events seen)."""
    seen, done = [], threading.Event()
    ready, started = threading.Event(), threading.Event()

    def listen():
        try:
            req = urllib.request.Request(f"{BASE}/api/threads/{thread}/stream", headers={"User-Agent": "brum-eval/2"})
            with client.open(req, timeout=TURN_LIMIT_S) as stream:
                ready.set()
                for line in stream:
                    if done.is_set():
                        return
                    if not line.startswith(b"data:"):
                        continue
                    try:
                        ev = json.loads(line[5:])
                    except ValueError:
                        continue
                    kind = ev.get("type")
                    if kind not in ("token", "thinking", "screen_frame_updated"):
                        seen.append(kind)
                    if kind in ("done", "stopped") and started.is_set():
                        done.set()
                        return
        except Exception as e:  # noqa: BLE001
            seen.append(f"stream error: {type(e).__name__}")
        finally:
            ready.set()

    threading.Thread(target=listen, daemon=True).start()
    ready.wait(30)
    t0 = time.time()
    started.set()
    client.json("POST", f"/api/threads/{thread}/messages", {"content": content, "attachment_ids": list(attachment_ids)})
    # The stream is the signal; polling covers a dropped connection.
    quiet_since = None
    while not done.wait(5):
        if time.time() - t0 > TURN_LIMIT_S:
            seen.append("timeout")
            break
        if seen and str(seen[-1]).startswith("stream error"):
            msgs = as_list(client.json("GET", f"/api/threads/{thread}/messages"), "messages")
            if msgs and msgs[-1]["role"] == "assistant":
                quiet_since = quiet_since or time.time()
                if time.time() - quiet_since > 90:
                    break
    done.set()
    return time.time() - t0, seen


def new_twin(client, name):
    space = as_list(client.json("GET", "/api/bootstrap"), "spaces")[0]["id"]
    bot = client.json("POST", "/api/bots", {"space_id": space, "name": name})
    thread = bot.get("thread_id") or next(
        b["thread_id"] for b in client.json("GET", "/api/bootstrap")["bots"] if b["id"] == bot["id"])
    return bot["id"], thread


def run_task(client, run, spec):
    task_id, group, title, build = spec
    steps, check = build(run)
    bot, thread = new_twin(client, f"Test {task_id}")
    transcript, seconds, events = [], 0.0, []
    started_at = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())

    def keep():
        for m in as_list(client.json("GET", f"/api/threads/{thread}/messages"), "messages"):
            if not any(x["id"] == m["id"] for x in transcript):
                transcript.append({k: m.get(k) for k in ("id", "role", "kind", "content", "tools_json", "meta", "created_at")})

    for step in steps:
        if step[0] == "reset":
            keep()
            client.json("POST", f"/api/threads/{thread}/reset", {})
            continue
        ids, content = [], step[1]
        if step[0] == "upload":
            _, name, mime, data, content = step
            att = client.json("POST", f"/api/threads/{thread}/attachments",
                              {"filename": name, "mime_type": mime,
                               "data_base64": base64.b64encode(data.encode()).decode()})
            ids = [(att.get("attachment") or att)["id"]]
        s, ev = turn(client, thread, content, ids)
        seconds += s
        events += ev
        keep()

    last_user = max(i for i, m in enumerate(transcript) if m["role"] == "user")
    answers = [m for m in transcript[last_user + 1:] if m["role"] == "assistant"]
    reply = "\n".join(m["content"] or "" for m in answers)
    used = [t for m in transcript for t in json.loads(m.get("tools_json") or "[]")]
    tools = [t.get("name") for t in used]
    files = []
    for name, url in re.findall(r"\[(?:Attachment|File): ([^\]]+)\]\((/api/attachments/[^)\s]+)\)", reply):
        files.append((name, client.raw("GET", url)))
    routines = as_list(client.json("GET", f"/api/bots/{bot}/routines"), "routines")
    memories = [json.dumps(m, ensure_ascii=False)
                for m in as_list(client.json("GET", f"/api/bots/{bot}/memory"), "memory")]
    calls = [{k: u.get(k) for k in ("model", "status_code", "prompt_tokens", "cached_tokens", "completion_tokens", "latency_ms")}
             for u in client.json("GET", "/api/usage").get("recent", []) if u.get("bot_id") == bot]
    seen = SimpleNamespace(reply=reply, tools=tools, files=files, routines=routines, memories=memories)
    try:
        passed, note = check(seen)
    except Exception as e:  # noqa: BLE001
        passed, note = False, f"checker error: {type(e).__name__}: {e}"
    computer = [t for t in used if str(t.get("name")).startswith(("computer_", "open_attachment", "ui_"))]
    void = None
    if not reply.strip() and not any(c.get("status_code") == 200 for c in calls):
        void = "no model call succeeded"
    elif not passed and computer and not any(t.get("ok") and t.get("name") != "computer_wait" for t in computer):
        void = "the computer never answered"
    return {
        "task": task_id, "group": group, "title": title, "run": run + 1, "passed": bool(passed), "rule": note,
        "void": void, "seconds": round(seconds, 1), "tools": tools, "events": events, "model_calls": calls,
        "started_at": started_at,
        "transcript": [{k: v for k, v in m.items() if k != "id"} for m in transcript],
        "files": [{"name": n, "text": b.decode("utf-8", "replace")[:20000]} for n, b in files],
        "routines": [{k: r.get(k) for k in ("name", "prompt", "cron_expr", "interval_secs", "next_run_epoch", "month_day", "enabled")} for r in routines],
        "memories": memories,
    }


def wake_computer(client):
    """Not scored: waits for the cloud computer before the scored jobs, as a returning user's would be."""
    _, thread = new_twin(client, "Warm up")
    for _ in range(20):
        turn(client, thread, "Run `echo ready` on your computer and reply with the output.")
        msgs = as_list(client.json("GET", f"/api/threads/{thread}/messages"), "messages")
        if any(t.get("ok") and t.get("name") == "computer_exec"
               for t in json.loads(msgs[-1].get("tools_json") or "[]")):
            return True
        time.sleep(30)
    return False


def run_account(run, account, args, tasks, out):
    client = Client(account["email"], account["password"])
    if not args.no_warmup:
        print(f"round {run + 1}: computer ready = {wake_computer(client)}", flush=True)
    for spec in tasks:
        if args.jobs and spec[0] not in args.jobs:
            continue
        path = out / f"run{run + 1}-{spec[0]}.json"
        while not path.exists():
            voids = len(list(out.glob(f"run{run + 1}-{spec[0]}.void*.json")))
            try:
                result = run_task(client, run, spec)
            except Exception as e:  # noqa: BLE001
                detail = e.read().decode("utf-8", "replace")[:300] if isinstance(e, urllib.error.HTTPError) else str(e)
                result = {"task": spec[0], "group": spec[1], "title": spec[2], "run": run + 1, "passed": False,
                          "rule": f"runner error: {type(e).__name__}: {detail}", "void": "runner error",
                          "seconds": 0, "tools": [], "transcript": [], "model_calls": []}
            target = path if not result["void"] or voids >= 2 else out / f"run{run + 1}-{spec[0]}.void{voids + 1}.json"
            target.write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
            word = "VOID" if target != path else "PASS" if result["passed"] else "FAIL"
            print(f"round {run + 1} {spec[0]:<22} {word} {result['seconds']:6.1f}s  {result['void'] or result['rule']}", flush=True)
            if target != path:
                time.sleep(60)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--suite", choices=["hard", "limits", "everyday", "harder"], default="hard")
    parser.add_argument("--jobs", nargs="*", help="only these job ids")
    parser.add_argument("--rounds", nargs="*", type=int, help="only these rounds (1, 2, 3)")
    parser.add_argument("--no-warmup", action="store_true")
    args = parser.parse_args()
    tasks = importlib.import_module(f"suite_{args.suite}").TASKS
    out = ROOT / "results" / args.suite
    out.mkdir(parents=True, exist_ok=True)
    accounts = json.loads(pathlib.Path(os.environ["BRUM_ACCOUNTS"]).read_text())
    threads = [threading.Thread(target=run_account, args=(n, account, args, tasks, out))
               for n, account in enumerate(accounts) if not args.rounds or n + 1 in args.rounds]
    for t in threads:
        t.start()
    for t in threads:
        t.join()


if __name__ == "__main__":
    main()
