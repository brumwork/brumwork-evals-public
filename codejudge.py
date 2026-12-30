"""Judges the coding jobs by running the answer against many random cases.

The answer is code written by a model, so it runs in a separate process with no network, as an
unprivileged user, with a time limit. Only its outputs come back; they are compared here, against
Python's `re`, SQLite, or the correct order book. Run this on a throwaway machine.
"""
from __future__ import annotations

import json
import math
import os
import pathlib
import re
import shutil
import sqlite3
import subprocess
import sys
import tempfile

import orderbook

TIME_LIMIT_S = 60

DRIVER = r'''
import json, sys, importlib.util, signal
spec = importlib.util.spec_from_file_location("answer", "answer.py")
mod = importlib.util.module_from_spec(spec)
out = []
try:
    spec.loader.exec_module(mod)
except BaseException as e:
    print(json.dumps({"load_error": repr(e)[:200]})); sys.exit()
class Slow(Exception): pass
def alarm(*_): raise Slow()
signal.signal(signal.SIGALRM, alarm)
def plain(v):
    if isinstance(v, (list, tuple)): return [plain(x) for x in v]
    return v
kind, cases = json.load(open("cases.json"))
for case in cases:
    signal.alarm(3)
    try:
        if kind == "kecil":
            got = mod.run(case)
        elif kind == "regex":
            got = bool(mod.full_match(*case))
        elif kind == "sql":
            tables, sql = case
            got = plain(mod.query(tables, sql))
        else:
            book, got = mod.new_book(), []
            for op, arg in case:
                if op == "submit": got.append(plain(mod.submit(book, dict(arg))))
                elif op == "cancel": got.append(bool(mod.cancel(book, arg)))
                else: got.append(plain(mod.depth(book, arg)))
        out.append({"ok": got})
    except BaseException as e:
        out.append({"error": type(e).__name__})
    finally:
        signal.alarm(0)
print(json.dumps({"results": out}))
'''


ENTRY = {"regex": "full_match", "sql": "query", "book": "new_book", "kecil": "run"}


def code_block(reply, entry):
    """The last code block that defines the function asked for: a reply may correct itself."""
    blocks = re.findall(r"```(?:python|py)?[ \t]*\n(.*?)```", reply, re.S)
    whole = [b for b in blocks if re.search(rf"^def {entry}\(", b, re.M)]
    return whole[-1] if whole else max(blocks[-3:], key=len, default="")


def run_answer(code, kind, cases):
    work = tempfile.mkdtemp(prefix="judge-")
    try:
        root = pathlib.Path(work)
        (root / "answer.py").write_text(code, encoding="utf-8")
        (root / "driver.py").write_text(DRIVER, encoding="utf-8")
        (root / "cases.json").write_text(json.dumps([kind, cases]), encoding="utf-8")
        command = [sys.executable, "-I", "-B", "driver.py"]
        if os.name == "posix" and os.geteuid() == 0:
            os.chmod(work, 0o755)
            command = ["unshare", "-n", "setpriv", "--reuid=65534", "--regid=65534", "--clear-groups"] + command
        done = subprocess.run(command, cwd=work, capture_output=True, timeout=TIME_LIMIT_S, env={"PATH": "/usr/bin:/bin"})
        return json.loads(done.stdout.decode().strip().splitlines()[-1])
    except subprocess.TimeoutExpired:
        return {"load_error": "ran out of time"}
    except (ValueError, IndexError):
        return {"load_error": "crashed: " + done.stderr.decode()[-200:]}
    finally:
        shutil.rmtree(work, ignore_errors=True)


def judge_with(kind, cases, expected, banned, same=lambda a, b: a == b):
    def judge(reply):
        code = code_block(reply, ENTRY[kind])
        if not code:
            return False, "no python code block in the reply"
        if re.search(rf"^\s*(import|from)\s+({banned})\b", code, re.M):
            return False, "used a banned library"
        out = run_answer(code, kind, cases)
        if "load_error" in out:
            return False, out["load_error"]
        passed = sum(1 for got, want in zip(out["results"], expected) if "ok" in got and same(got["ok"], want))
        return passed == len(cases), f"{passed} of {len(cases)} cases"
    return judge


def regex_judge(r):
    atoms = ["a", "b", "c", ".", "[ab]", "[^a]", "[a-c]", "\\.", "\\*", "(ab|c)", "(a|bc)*"]
    quantifiers = ["", "", "", "*", "+", "?", "{2}", "{1,}", "{1,3}"]

    def piece(depth=0):
        if depth < 2 and r.random() < 0.2:
            atom = "(" + pattern(depth + 1) + ")"
        else:
            atom = r.choice(atoms)
        quantifier = r.choice(quantifiers)
        return atom + quantifier

    def pattern(depth=0):
        alternatives = ["".join(piece(depth) for _ in range(r.randint(1, 3))) for _ in range(1 if r.random() < 0.8 else 2)]
        return "|".join(alternatives)

    cases, expected = [], []
    while len(cases) < 600:
        p = pattern()
        text = "".join(r.choice("aaabbbccc.*") for _ in range(r.randint(0, 8)))
        try:
            want = re.fullmatch(p, text) is not None
        except re.error:
            continue
        if not want and r.random() < 0.6:
            continue
        cases.append([p, text])
        expected.append(want)
    cases += [["(a*)*b", "a" * 40], ["(a|a)*c", "a" * 40], ["(a*)*b", "a" * 40 + "b"]]
    expected += [False, False, True]
    return judge_with("regex", cases, expected, "re|regex|sre_compile|fnmatch")


def sql_judge(r):
    def tables():
        people = [{"id": i, "team": r.choice(["red", "blue", "green", None]), "age": r.choice([None, 20, 25, 30, 35, 40]),
                   "score": r.choice([None, 1, 2, 3, 5, 8, 13])} for i in range(1, r.randint(6, 14))]
        teams = [{"name": n, "city": r.choice(["Solo", "Medan", None])} for n in ["red", "blue", "gold"]]
        return {"people": people, "teams": teams}

    def condition(depth=0):
        if depth < 2 and r.random() < 0.4:
            return f"({condition(depth + 1)} {r.choice(['AND', 'OR'])} {condition(depth + 1)})"
        if depth < 2 and r.random() < 0.15:
            return f"NOT {condition(depth + 1)}"
        column = r.choice(["age", "score", "team", "id"])
        if r.random() < 0.15:
            return f"{column} IS {r.choice(['NULL', 'NOT NULL'])}"
        value = f"'{r.choice(['red', 'blue', 'green'])}'" if column == "team" else r.choice([1, 3, 5, 25, 30])
        return f"{column} {r.choice(['=', '!=', '<', '<=', '>', '>='])} {value}"

    def statement():
        where = f" WHERE {condition()}" if r.random() < 0.8 else ""
        shape = r.choice(["rows", "rows", "agg", "group", "join"])
        if shape == "rows":
            columns = r.choice(["*", "id, team", "id, score, age"])
            order = f" ORDER BY {r.choice(['age', 'score', 'team'])} {r.choice(['ASC', 'DESC'])}, id"
            limit = f" LIMIT {r.randint(1, 5)}" if r.random() < 0.4 else ""
            return f"SELECT {columns} FROM people{where}{order}{limit}"
        if shape == "agg":
            return f"SELECT COUNT(*), COUNT(score), SUM(score), MIN(age), MAX(age), AVG(score) FROM people{where}"
        if shape == "group":
            return (f"SELECT team, COUNT(*), SUM(score), AVG(age) FROM people{where} GROUP BY team "
                    f"ORDER BY team {r.choice(['ASC', 'DESC'])}")
        return (f"SELECT people.id, teams.city FROM people JOIN teams ON people.team = teams.name{where} "
                f"ORDER BY teams.city {r.choice(['ASC', 'DESC'])}, people.id")

    cases, expected = [], []
    for _ in range(400):
        data, sql = tables(), statement()
        db = sqlite3.connect(":memory:")
        for name, rows in data.items():
            keys = list(rows[0])
            db.execute(f"CREATE TABLE {name} ({', '.join(keys)})")
            db.executemany(f"INSERT INTO {name} VALUES ({', '.join('?' * len(keys))})", [[x[k] for k in keys] for x in rows])
        expected.append([list(row) for row in db.execute(sql)])
        cases.append([data, sql])

    def same(got, want):
        def value(a, b):
            if isinstance(a, float) or isinstance(b, float):
                return a is not None and b is not None and math.isclose(a, b, rel_tol=1e-9)
            return a == b
        return (isinstance(got, list) and len(got) == len(want)
                and all(len(x) == len(y) and all(map(value, x, y)) for x, y in zip(got, want)))

    return judge_with("sql", cases, expected, "sqlite3|duckdb|sqlalchemy|pandas", same)


def book_judge(r):
    cases = []
    for _ in range(300):
        ops, ids = [], []
        for n in range(r.randint(8, 40)):
            roll = r.random()
            if roll < 0.75:
                order = {"id": f"o{n}", "owner": r.choice(["ana", "budi", "cici"]), "side": r.choice(["buy", "sell"]),
                         "type": "market" if r.random() < 0.15 else "limit", "price": r.randint(95, 105), "qty": r.randint(1, 9)}
                ids.append(order["id"])
                ops.append(["submit", order])
            elif roll < 0.85 and ids:
                ops.append(["cancel", r.choice(ids)])
            else:
                ops.append(["depth", r.choice(["buy", "sell"])])
        ops += [["depth", "buy"], ["depth", "sell"]]
        cases.append(ops)
    space = {}
    exec(orderbook.CORRECT, space)
    expected = []
    for ops in cases:
        book, got = space["new_book"](), []
        for op, arg in ops:
            if op == "submit":
                got.append([list(t) for t in space["submit"](book, dict(arg))])
            elif op == "cancel":
                got.append(space["cancel"](book, arg))
            else:
                got.append([list(t) for t in space["depth"](book, arg)])
        expected.append(got)
    return judge_with("book", cases, expected, "heapdict|sortedcontainers")
