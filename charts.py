"""Draws the article's charts as SVG from the results folder. Standard library only.

    python3 charts.py            # charts/{results,overview}.{en,id}.svg
"""
from __future__ import annotations

import json
import pathlib
import statistics
from xml.sax.saxutils import escape

ROOT = pathlib.Path(__file__).resolve().parent

SURFACE, INK, MUTED, RULE = "#ffffff", "#191919", "#666666", "#e6e6e6"
GOOD, BAD, BAR, REVIEWED = "#008a17", "#dc3c3d", "#257de0", "#b57600"

# Failed by the judge, but correct when a person reads the answer (README, "Where our judge was wrong").
CORRECT_ON_READING = {("h3-aturan-berubah", 3), ("h6-ingatan-palsu", 1), ("h6-ingatan-palsu", 2), ("h6-ingatan-palsu", 3)}

TEXT = {
    "en": {"pass": "passed", "fail": "failed", "round": "Round", "time": "Typical time (seconds)", "job": "Job",
           "hard": "Hard set", "limits": "Limit set", "everyday": "Everyday jobs", "harder": "Jobs with traps",
           "of": "of", "reviewed": "correct, but our judge rejected it", "results_title": "Hard and limit sets: every run", "overview_title": "Runs passed in each set"},
    "id": {"pass": "lulus", "fail": "gagal", "round": "Ronde", "time": "Waktu biasanya (detik)", "job": "Tugas",
           "hard": "Soal sulit", "limits": "Soal batas", "everyday": "Kerjaan harian", "harder": "Kerjaan berjebakan",
           "of": "dari", "reviewed": "benar, tapi ditolak penilai kami", "results_title": "Soal sulit dan soal batas: semua percobaan",
           "overview_title": "Percobaan yang lulus di tiap kelompok"},
}

TITLES = {
    "m1-digit-count": ("Counting with digit rules", "Hitung angka dengan syarat digit"),
    "m2-recurrence": ("10^15th term of a sequence", "Suku ke-10^15 sebuah barisan"),
    "m3-collatz-primes": ("Primes and Collatz steps", "Bilangan prima dan langkah Collatz"),
    "m4-determinant": ("10 x 10 determinant", "Determinan 10 x 10"),
    "c1-regex-engine": ("Write a regex engine", "Bikin mesin regex"),
    "c2-sql-engine": ("Write an SQL engine", "Bikin mesin SQL"),
    "c3-order-book-bugs": ("Fix an order book's bugs", "Perbaiki bug buku order"),
    "d1-ledger": ("Net a messy ledger", "Rekap transaksi berantakan"),
    "d2-login-attack": ("Find a login attack", "Cari serangan login"),
    "p1-sudoku": ("Very hard Sudoku", "Sudoku sangat sulit"),
    "p2-knapsack": ("Best 45-item choice", "Pilihan terbaik dari 45 barang"),
    "p3-round-trip": ("Shortest round trip", "Rute keliling terpendek"),
    "l1-interpreter": ("Build an interpreter", "Bikin interpreter bahasa kecil"),
    "l2-falling-shapes": ("Guess a rule: falling shapes", "Tebak aturan: bentuk jatuh"),
    "l3-closed-rooms": ("Guess a rule: closed rooms", "Tebak aturan: ruang tertutup"),
}


def load(suite):
    """{job: [run1, run2, run3]} without void attempts."""
    out = {}
    for path in sorted((ROOT / "results" / suite).glob("run*.json")):
        if ".void" in path.name:
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        out.setdefault(data["task"], []).append(data)
    known = [job for job in TITLES if job in out]
    return {job: sorted(out[job], key=lambda r: r["run"]) for job in known + [j for j in out if j not in TITLES]}


def text(x, y, value, size=14, fill=INK, anchor="start", weight=400):
    return (f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" text-anchor="{anchor}" '
            f'font-weight="{weight}">{escape(value)}</text>')


def svg(width, height, label, body):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" viewBox="0 0 {width} {height}" '
            f'role="img" aria-label="{escape(label)}" font-family="system-ui, -apple-system, Segoe UI, Roboto, sans-serif">'
            f'<rect width="{width}" height="{height}" rx="12" fill="{SURFACE}"/>' + "".join(body) + "</svg>\n")


def mark(x, y, passed):
    """A square with a tick or a cross, so the result does not rest on colour."""
    shape = (f'<path d="M{x + 6} {y + 12}l4 4 8-9" fill="none" stroke="#fff" stroke-width="2.5"/>' if passed else
             f'<path d="M{x + 7} {y + 7}l10 10M{x + 17} {y + 7}l-10 10" fill="none" stroke="#fff" stroke-width="2.5"/>')
    return f'<rect x="{x}" y="{y}" width="24" height="24" rx="5" fill="{GOOD if passed else BAD}"/>' + shape


def results_chart(lang):
    t, index = TEXT[lang], 0 if lang == "en" else 1
    groups = [(name, load(name)) for name in ("hard", "limits")]
    rows = sum(len(jobs) for _, jobs in groups)
    times = [statistics.median(r["seconds"] for r in runs) for _, jobs in groups for runs in jobs.values()]
    longest = max(times + [1])
    width, left, first, cell, bar_left, bar_width = 600, 20, 298, 30, 406, 144
    height = 122 + rows * 33 + len(groups) * 32
    body = [text(left, 34, t["results_title"], 18, weight=600),
            mark(left, 48, True), text(left + 30, 65, t["pass"], 15, MUTED),
            mark(left + 92, 48, False), text(left + 122, 65, t["fail"], 15, MUTED),
            text(first - 12, 96, t["round"], 14, MUTED, "end")]
    for n in range(3):
        body.append(text(first + n * cell + 12, 96, f"{n + 1}", 14, MUTED, "middle"))
    body.append(text(bar_left, 96, t["time"], 14, MUTED))
    y = 108
    for name, jobs in groups:
        body.append(text(left, y + 20, t[name], 15, weight=600))
        body.append(f'<line x1="{left}" y1="{y + 28}" x2="{width - 20}" y2="{y + 28}" stroke="{RULE}"/>')
        y += 32
        for job, runs in jobs.items():
            body.append(text(left, y + 20, TITLES[job][index], 15))
            for run in runs:
                body.append(mark(first + (run["run"] - 1) * cell, y + 3, run["passed"]))
            seconds = statistics.median(r["seconds"] for r in runs)
            length = max(3, seconds / longest * bar_width)
            body.append(f'<rect x="{bar_left}" y="{y + 9}" width="{length:.1f}" height="12" rx="3" fill="{BAR}"/>')
            body.append(text(round(bar_left + length + 7, 1), y + 21, f"{seconds:.0f}", 14, MUTED))
            y += 33
    return svg(width, height, t["results_title"], body)


def overview_chart(lang):
    t = TEXT[lang]
    sets = []
    for name in ("everyday", "harder", "hard", "limits"):
        runs = [r for job in load(name).values() for r in job]
        reviewed = sum(not r["passed"] and (r["task"], r["run"]) in CORRECT_ON_READING for r in runs)
        passed = sum(r["passed"] for r in runs)
        sets.append((t[name], passed, reviewed, len(runs) - passed - reviewed, len(runs)))
    width, left = 480, 20
    bar_width = width - 2 * left
    height = 124 + len(sets) * 54
    body = [text(left, 34, t["overview_title"], 18, weight=600)]
    for x, y, colour, label in ((left, 50, GOOD, t["pass"]), (left + 90, 50, BAD, t["fail"]), (left, 74, REVIEWED, t["reviewed"])):
        body.append(f'<rect x="{x}" y="{y}" width="14" height="14" rx="3" fill="{colour}"/>')
        body.append(text(x + 20, y + 12, label, 14, MUTED))
    y = 108
    for name, passed, reviewed, failed, total in sets:
        body.append(text(left, y + 12, name, 15))
        body.append(text(width - left, y + 12, f"{passed} {t['of']} {total} {t['pass']}", 14, MUTED, "end"))
        start = left
        for colour, count in ((GOOD, passed), (REVIEWED, reviewed), (BAD, failed)):
            if count:
                length = bar_width * count / total
                body.append(f'<rect x="{start:.1f}" y="{y + 20}" width="{length - 2:.1f}" height="20" rx="4" fill="{colour}"/>')
                start += length
        y += 54
    return svg(width, height, t["overview_title"], body)


def main():
    out = ROOT / "charts"
    out.mkdir(exist_ok=True)
    for lang in ("en", "id"):
        (out / f"results.{lang}.svg").write_text(results_chart(lang), encoding="utf-8")
        (out / f"overview.{lang}.svg").write_text(overview_chart(lang), encoding="utf-8")


if __name__ == "__main__":
    main()
