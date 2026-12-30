"""Twelve hard jobs with exact, automatic judges.

Every input is generated from SEED, and every expected answer is computed here, never typed in by
hand. Change SEED to get a fresh set of the same difficulty.
"""
from __future__ import annotations

import itertools
import random
import re
import sqlite3
from fractions import Fraction

import codejudge
import orderbook

SEED = 20261230


def rng(name):
    return random.Random(f"{SEED}:{name}")


ANSWER_LINE = "\n\nEnd your reply with one line in exactly this form: ANSWER: <{what}>"


def final_answer(reply):
    found = re.findall(r"ANSWER\s*:\s*\**\s*(.+)", reply)
    return found[-1].strip().strip("*` .") if found else ""


def number(text):
    m = re.search(r"-?\d[\d,\.\s_]*", text.replace("\u00a0", " "))
    if not m:
        return None
    return int(re.sub(r"[,\.\s_]", "", m.group(0)))


def expect_number(want):
    def judge(reply):
        got = number(final_answer(reply))
        return got == want, f"expected {want}, got {got}"
    return judge


# ------------------------------------------------------------------ math
def primes_below(n):
    sieve = bytearray([1]) * n
    sieve[0:2] = b"\x00\x00"
    for i in range(2, int(n ** 0.5) + 1):
        if sieve[i]:
            sieve[i * i::i] = bytearray(len(range(i * i, n, i)))
    return sieve


def m1():
    limit = 30_000_000
    prompt = (f"How many integers n with 1 <= n <= {limit:,} satisfy all three: n is divisible by 7, the decimal "
              "form of n does not contain the digit 3, and the sum of its digits is a prime number?")
    digits = [int(c) for c in str(limit)]
    is_prime = primes_below(100)
    from functools import lru_cache

    @lru_cache(maxsize=None)
    def count(pos, rem, total, tight):
        if pos == len(digits):
            return int(rem == 0 and is_prime[total] == 1)
        top = digits[pos] if tight else 9
        return sum(count(pos + 1, (rem * 10 + d) % 7, total + d, tight and d == top)
                   for d in range(top + 1) if d != 3)

    return prompt + ANSWER_LINE.format(what="integer"), expect_number(count(0, 0, 0, True))


def m2():
    p, n = 1_000_000_007, 10 ** 15
    prompt = ("A sequence is defined by a(0) = 3, a(1) = 1, a(2) = 4 and, for n >= 3, "
              "a(n) = 5*a(n-1) + 2*a(n-2) + 7*a(n-3) + 11. Find a(10^15) modulo 1,000,000,007.")

    def mul(x, y):
        return [[sum(x[i][k] * y[k][j] for k in range(4)) % p for j in range(4)] for i in range(4)]

    base = [[5, 2, 7, 11], [1, 0, 0, 0], [0, 1, 0, 0], [0, 0, 0, 1]]
    acc = [[int(i == j) for j in range(4)] for i in range(4)]
    e = n - 2
    while e:
        if e & 1:
            acc = mul(acc, base)
        base = mul(base, base)
        e >>= 1
    want = sum(a * b for a, b in zip(acc[0], [4, 1, 3, 1])) % p
    return prompt + ANSWER_LINE.format(what="integer"), expect_number(want)


def m3():
    limit = 2_000_000
    prompt = (f"For a positive integer m, let steps(m) be the number of Collatz steps needed to reach 1 "
              "(halve if even, else 3m+1). Add up every prime p below "
              f"{limit:,} for which steps(p) is also a prime number.")
    sieve = primes_below(limit)
    memo = {1: 0}

    def steps(m):
        path = []
        while m not in memo:
            path.append(m)
            m = m // 2 if m % 2 == 0 else 3 * m + 1
        s = memo[m]
        for v in reversed(path):
            s += 1
            memo[v] = s
        return s

    def prime(k):
        return k > 1 and all(k % d for d in range(2, int(k ** 0.5) + 1))

    want = sum(q for q in range(2, limit) if sieve[q] and prime(steps(q)))
    return prompt + ANSWER_LINE.format(what="integer"), expect_number(want)


def m4():
    r = rng("m4")
    matrix = [[r.randint(-9, 9) for _ in range(10)] for _ in range(10)]
    prompt = ("Compute the exact determinant of this 10 x 10 integer matrix:\n"
              + "\n".join(" ".join(f"{v:3d}" for v in row) for row in matrix))
    a = [[Fraction(v) for v in row] for row in matrix]
    det = Fraction(1)
    for i in range(10):
        pivot = next((k for k in range(i, 10) if a[k][i]), None)
        if pivot is None:
            det = Fraction(0)
            break
        if pivot != i:
            a[i], a[pivot] = a[pivot], a[i]
            det = -det
        det *= a[i][i]
        for k in range(i + 1, 10):
            f = a[k][i] / a[i][i]
            a[k] = [x - f * y for x, y in zip(a[k], a[i])]
    return prompt + ANSWER_LINE.format(what="integer"), expect_number(int(det))


# ------------------------------------------------------------------ coding
CODE_TAIL = ("\n\nUse only the Python standard library. Your final reply must contain the complete solution in "
             "one ```python code block.")


def c1():
    prompt = ("Write a regular expression engine in Python without importing `re` or `regex`.\n"
              "Provide `full_match(pattern: str, text: str) -> bool`, true only if the whole text matches.\n"
              "Support: literal characters, `.`, `*`, `+`, `?`, `{m}`, `{m,}`, `{m,n}`, alternation `|`, groups "
              "`( )`, character classes `[abc]`, `[a-z]`, `[^...]`, and backslash escapes of any of these special "
              "characters. It must stay fast on patterns such as `(a*)*b` against a long run of 'a'.")
    return prompt + CODE_TAIL, codejudge.regex_judge(rng("c1"))


def c2():
    prompt = ("Write a small SQL engine in Python, without importing `sqlite3` or any database library.\n"
              "Provide `query(tables, sql)`. `tables` maps a table name to a list of dict rows with the same keys; "
              "values are int, str or None. Return a list of rows, each a list of values in SELECT order.\n"
              "Support: `SELECT` of columns, `*`, and COUNT(*), COUNT(col), SUM(col), MIN(col), MAX(col), AVG(col); "
              "`FROM t`; optional `JOIN u ON t.a = u.b` (inner join, columns may be written `t.col`); `WHERE` with "
              "=, !=, <, <=, >, >=, IS NULL, IS NOT NULL, AND, OR, NOT and parentheses; `GROUP BY col`; "
              "`ORDER BY` one or more columns with ASC or DESC; `LIMIT n`. Strings are written in single quotes. "
              "Keywords are case-insensitive. NULL handling, three-valued logic and NULL ordering must behave "
              "exactly like SQLite.")
    return prompt + CODE_TAIL, codejudge.sql_judge(rng("c2"))


def c3():
    prompt = ("This limit order book has several bugs. Find and fix all of them, keeping the same function names.\n\n"
              "Rules it must follow:\n" + orderbook.SPEC + "\n\n```python\n" + orderbook.BUGGY + "```")
    return prompt + CODE_TAIL, codejudge.book_judge(rng("c3"))


# ------------------------------------------------------------------ data
def d1():
    r = rng("d1")
    rates = {"10": 15_400, "11": 15_650, "12": 15_900}
    rows, seen = [], []
    for i in range(1, 321):
        if seen and r.random() < 0.06:
            rows.append(r.choice(seen))
            continue
        month = r.choice(["10", "11", "12"])
        currency = r.choice(["IDR", "IDR", "IDR", "USD"])
        amount = r.randrange(5, 900) * 1000 if currency == "IDR" else r.randrange(5, 400)
        row = (f"2026-{month}-{r.randrange(1, 29):02d}", f"TX{i:05d}", f"ACC-{r.randrange(1, 13):02d}",
               r.choice(["sale"] * 7 + ["refund"] * 2 + ["fee"]), amount, currency,
               r.choice(["ok"] * 8 + ["failed", "pending"]))
        rows.append(row)
        seen.append(row)
    net = {}
    done = set()
    for date, ref, acc, kind, amount, currency, status in rows:
        if status != "ok" or ref in done:
            continue
        done.add(ref)
        value = amount * (rates[date[5:7]] if currency == "USD" else 1)
        net[acc] = net.get(acc, 0) + (value if kind == "sale" else -value)
    best = max(net, key=lambda a: net[a])
    want = f"{best} {net[best]} {sum(net.values())}"
    prompt = ("Below is a transaction export. Rules: count only rows with status ok; a transaction id that appears "
              "more than once counts once; sales add, refunds and fees subtract; convert USD to IDR with the rate "
              "of the row's month (October 15,400; November 15,650; December 15,900).\n"
              "Which account has the highest net amount in IDR, what is that amount, and what is the net total of "
              "all accounts?\n\ndate,id,account,type,amount,currency,status\n"
              + "\n".join(",".join(map(str, row)) for row in rows))

    def judge(reply):
        answer = final_answer(reply)
        acc = re.search(r"ACC-\d\d", answer)
        nums = [int(re.sub(r"[,\.]", "", n)) for n in re.findall(r"-?\d[\d,\.]*\d", re.sub(r"ACC-\d\d", "", answer))]
        ok = bool(acc) and acc.group(0) == best and nums[-2:] == [net[best], sum(net.values())]
        return ok, f"expected {want}, got {answer[:80]}"

    return prompt + ANSWER_LINE.format(what="account> <its net IDR> <total net IDR"), judge


def d2():
    r = rng("d2")
    ips = [f"10.0.{r.randrange(1, 9)}.{r.randrange(2, 250)}" for _ in range(14)]
    clock, lines = 8 * 3600, []
    for _ in range(420):
        clock += r.randrange(1, 25)
        ip = r.choice(ips[:4] * 3 + ips)
        code = r.choice([200] * 4 + [401] * 3 + [403, 500])
        lines.append((clock, ip, code))
    best = {}
    for ip in ips:
        fails = [t for t, who, code in lines if who == ip and code in (401, 403)]
        left = 0
        for right, t in enumerate(fails):
            while t - fails[left] > 300:
                left += 1
            best[ip] = max(best.get(ip, 0), right - left + 1)
    top = max(best.values())
    winners = sorted(ip for ip, v in best.items() if v == top)

    def stamp(t):
        return f"{t // 3600:02d}:{t % 3600 // 60:02d}:{t % 60:02d}"

    prompt = ("From this access log, find which IP address has the most failed logins (status 401 or 403) inside any "
              "window of 300 seconds (both ends included), and how many. If several tie, give the one that sorts "
              "first as text.\n\n" + "\n".join(f"{stamp(t)} {ip} POST /login {code}" for t, ip, code in lines))

    def judge(reply):
        answer = final_answer(reply)
        ip = re.search(r"\d+\.\d+\.\d+\.\d+", answer)
        rest = re.sub(r"\d+\.\d+\.\d+\.\d+", "", answer)
        count = number(rest)
        ok = bool(ip) and ip.group(0) == winners[0] and count == top
        return ok, f"expected {winners[0]} {top}, got {answer[:60]}"

    return prompt + ANSWER_LINE.format(what="ip> <count"), judge


# ------------------------------------------------------------------ puzzles and optimisation
def p1():
    # A well-known hard grid, with digits, rows and columns shuffled so the printed solution can't be recalled.
    base = "800000000003600000070090200050007000000045700000100030001000068008500010090000400"
    r = rng("p1")
    relabel = dict(zip("123456789", r.sample("123456789", 9)))
    grid = [[relabel.get(c, ".") for c in base[i:i + 9]] for i in range(0, 81, 9)]

    def shuffled():
        return [b * 3 + i for b in r.sample(range(3), 3) for i in r.sample(range(3), 3)]

    rows, cols = shuffled(), shuffled()
    grid = [[grid[i][j] for j in cols] for i in rows]
    prompt = ("Solve this Sudoku. Dots are empty cells.\n\n" + "\n".join(" ".join(row) for row in grid)
              + "\n\nGive the solved grid as nine lines of nine digits, after a line that says ANSWER:")

    def judge(reply):
        tail = reply.split("ANSWER")[-1]
        lines = [re.sub(r"[^1-9]", "", line) for line in tail.splitlines()]
        solved = [line for line in lines if len(line) == 9][:9]
        if len(solved) != 9:
            return False, "no 9x9 grid in the answer"
        units = [set(row) for row in solved] + [set(col) for col in zip(*solved)]
        units += [{solved[i + a][j + b] for a in range(3) for b in range(3)} for i in (0, 3, 6) for j in (0, 3, 6)]
        givens = all(grid[i][j] == "." or grid[i][j] == solved[i][j] for i in range(9) for j in range(9))
        ok = all(len(u) == 9 for u in units) and givens
        return ok, "valid solution" if ok else "grid breaks a rule or a given"

    return prompt, judge


def p2():
    r = rng("p2")
    items = []
    for i in range(1, 46):
        w, v = r.randrange(11, 60), r.randrange(11, 60)
        items.append((i, w, v, w + v + r.randrange(-8, 9)))
    max_w, max_v = 420, 380
    best = [[0] * (max_v + 1) for _ in range(max_w + 1)]
    for _, w, v, value in items:
        for cw in range(max_w, w - 1, -1):
            row, prev = best[cw], best[cw - w]
            for cv in range(max_v, v - 1, -1):
                if prev[cv - v] + value > row[cv]:
                    row[cv] = prev[cv - v] + value
    want = best[max_w][max_v]
    prompt = (f"Choose items so that total weight is at most {max_w} and total volume at most {max_v}, each item at "
              "most once. What is the largest total value possible?\n\nitem weight volume value\n"
              + "\n".join(f"{i} {w} {v} {value}" for i, w, v, value in items))
    return prompt + ANSWER_LINE.format(what="largest total value"), expect_number(want)


def p3():
    r = rng("p3")
    n = 15
    d = [[0] * n for _ in range(n)]
    for i, j in itertools.combinations(range(n), 2):
        d[i][j] = d[j][i] = r.randrange(10, 100)
    full = 1 << (n - 1)
    cost = [[10 ** 9] * (n - 1) for _ in range(full)]
    for j in range(n - 1):
        cost[1 << j][j] = d[0][j + 1]
    for mask in range(1, full):
        for j in range(n - 1):
            c = cost[mask][j]
            if c == 10 ** 9:
                continue
            for k in range(n - 1):
                if not mask >> k & 1:
                    step = c + d[j + 1][k + 1]
                    if step < cost[mask | 1 << k][k]:
                        cost[mask | 1 << k][k] = step
    want = min(cost[full - 1][j] + d[j + 1][0] for j in range(n - 1))
    prompt = (f"Here are the distances between {n} cities (symmetric). Find the length of the shortest round trip "
              "that starts at city 0, visits every city exactly once and returns to city 0.\n\n"
              + "\n".join(f"city {i}: " + " ".join(f"{v:2d}" for v in row) for i, row in enumerate(d)))
    return prompt + ANSWER_LINE.format(what="length"), expect_number(want)


def as_job(build):
    """The runner's form: the messages to send, and a check of the last reply."""
    def job(run):
        prompt, judge = build()
        return [("say", prompt)], lambda r: judge(r.reply)
    return job


QUESTIONS = [
    ("m1-digit-count", "Math", "Count numbers with three digit properties up to 30 million", m1),
    ("m2-recurrence", "Math", "The 10^15th term of a recurrence", m2),
    ("m3-collatz-primes", "Math", "Sum primes whose Collatz length is prime", m3),
    ("m4-determinant", "Math", "Exact determinant of a 10 x 10 matrix", m4),
    ("c1-regex-engine", "Coding", "Write a regular expression engine", c1),
    ("c2-sql-engine", "Coding", "Write a small SQL engine that behaves like SQLite", c2),
    ("c3-order-book-bugs", "Coding", "Find and fix the bugs in an order book", c3),
    ("d1-ledger", "Data", "Net amounts from a messy export of 320 transactions", d1),
    ("d2-login-attack", "Data", "Find the worst login attack in 420 log lines", d2),
    ("p1-sudoku", "Puzzle", "Solve a very hard Sudoku", p1),
    ("p2-knapsack", "Optimisation", "Best choice of 45 items under two limits", p2),
    ("p3-round-trip", "Optimisation", "Shortest round trip through 15 cities", p3),
]

TASKS = [(job_id, group, title, as_job(build)) for job_id, group, title, build in QUESTIONS]
