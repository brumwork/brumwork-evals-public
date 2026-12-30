"""Three jobs meant to sit at the edge of what the app's model can do.

Two ask it to work out a rule from examples; one asks it to build a small programming language from
its description. Inputs come from SEED and every expected answer is computed here.
"""
from __future__ import annotations

import random
import re
import sys

import codejudge
import kecil
from suite_hard import SEED, as_job

sys.setrecursionlimit(20000)


def rng(name):
    return random.Random(f"{SEED}:{name}")


# Hand-written programs, one per rule that is easy to get wrong.
PROGRAMS = [
    "print 2 + 3 * 4; print (2 + 3) * 4; print 20 - 5 - 3; print 100 / 7 / 2;",
    "print -7 / 2; print -7 % 2; print 7 % -2; print 7 / -2; print - -3;",
    "print not 1 == 2; print true or 1 / 0 == 0; print false and 1 / 0 == 0; print 1 < 2 and not false;",
    "let f = 1; let i = 1; while i <= 30 { f = f * i; i = i + 1; } print f;",
    "let x = 1; if true { let x = 2; print x; x = 3; print x; } print x;",
    "let x = 1; if true { x = x + 1; } print x;",
    "fn counter() { let n = 0; fn step() { n = n + 1; return n; } return step; } "
    "let a = counter(); let b = counter(); print a(); print a(); print b(); print a();",
    "fn add(a) { fn inner(b) { return a + b; } return inner; } print add(2)(40);",
    "let x = 10; fn show() { print x; } x = 20; show();",
    "fn outer() { fn even(n) { if n == 0 { return true; } return odd(n - 1); } "
    "fn odd(n) { if n == 0 { return false; } return even(n - 1); } return even(10); } print outer();",
    "fn first() { return 0; } let keep = first; let i = 0; while i < 3 { let j = i * 10; fn get() { return j; } "
    "if i == 1 { keep = get; } i = i + 1; } print keep();",
    "let i = 0; while i < 10 { i = i + 1; if i % 2 == 0 { continue; } if i > 7 { break; } print i; }",
    "let i = 0; while i < 3 { let j = 0; while true { j = j + 1; if j > i { break; } print i * 10 + j; } i = i + 1; }",
    "fn f() { let i = 0; while true { i = i + 1; if i == 4 { return i * i; } } } print f();",
    "fn nothing() { } print nothing(); fn bare() { return; } print bare() + 1;",
    "fn fib(n) { if n < 2 { return n; } return fib(n - 1) + fib(n - 2); } print fib(18);",
    "fn sum(n) { if n == 0 { return 0; } return n + sum(n - 1); } print sum(150);",
    "print 1; print 2 / 0; print 3;",
    "print y;",
    "y = 4;",
    "let a = 1; let a = 2;",
    "fn a() { } let a = 2;",
    "let a = 2; if a > 1 { let a = 3; print a; } print a;",
    "fn f(a, b) { return a; } print f(1);",
    "let n = 3; n(1);",
    "print 1 + true;",
    "print 1 == true;",
    "print true == false; print true != false; print 3 != 3;",
    "if 1 { print 1; }",
    "let i = 0; while i { }",
    "print not 0;",
    "fn f() { } print f;",
    "fn f() { } print f == f;",
    "print true < false;",
    "fn say(n) { print n; return n; } print say(1) + say(2) * say(3);",
    "fn pick() { print 100; fn g(a, b) { return a - b; } return g; } fn say(n) { print n; return n; } print pick()(say(9), say(4));",
    "let x = 5; if x > 3 { print 1; } else if x > 4 { print 2; } else { print 3; } if x < 3 { print 4; } else if x == 5 { print 5; }",
    "let x = 1; # print 99;\nprint x; # done",
    "fn apply(f, n) { return f(n); } fn double(n) { return n * 2; } print apply(double, apply(double, 5));",
    "let g = 0; if true { let k = 7; fn h() { k = k + 1; return k; } g = h; } print g(); print g();",
]


def expression(r, depth):
    if depth > 3 or r.random() < 0.3:
        return str(r.randint(0, 20))
    roll = r.random()
    if roll < 0.12:
        return "-" + expression(r, depth + 1)
    if roll < 0.25:
        return "(" + expression(r, depth + 1) + ")"
    return f"{expression(r, depth + 1)} {r.choice('+-*/%')} {expression(r, depth + 1)}"


def l1():
    r = rng("l1")
    programs = PROGRAMS + ["".join(f"print {expression(r, 0)}; " for _ in range(3)) for _ in range(60)]
    programs += [f"print {expression(r, 1)} {r.choice(['<', '<=', '>', '>=', '==', '!='])} {expression(r, 1)} "
                 f"{r.choice(['and', 'or'])} not {expression(r, 1)} > {r.randint(-5, 5)};" for _ in range(40)]
    expected = [kecil.run(p) for p in programs]
    prompt = (kecil.SPEC + "\n\nWrite Python 3, standard library only, without eval, exec or compile. Define "
              "run(program: str) -> str that returns everything the program prints, each line ending with a "
              "newline. Put the whole answer in one python code block in your reply.")
    return prompt, codejudge.judge_with("kecil", programs, expected, "ast|code|codeop")


def show(grid):
    return "\n".join("".join(map(str, row)) for row in grid)


def shapes(grid):
    """Groups of touching cells (up, down, left, right) of one colour."""
    h, w, seen, out = len(grid), len(grid[0]), set(), []
    for y in range(h):
        for x in range(w):
            if grid[y][x] and (y, x) not in seen:
                group, stack = [], [(y, x)]
                seen.add((y, x))
                while stack:
                    cy, cx = stack.pop()
                    group.append((cy, cx))
                    for ny, nx in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                        if 0 <= ny < h and 0 <= nx < w and (ny, nx) not in seen and grid[ny][nx] == grid[cy][cx]:
                            seen.add((ny, nx))
                            stack.append((ny, nx))
                out.append((grid[y][x], group))
    return out


def fall(grid):
    """Rule of l2: shapes fall as rigid pieces; then the one biggest shape turns into colour 5."""
    h = len(grid)
    pieces = [[colour, set(cells)] for colour, cells in shapes(grid)]
    moved = True
    while moved:
        moved = False
        for piece in pieces:
            below = {(y + 1, x) for y, x in piece[1]}
            others = set().union(*(p[1] for p in pieces if p is not piece)) if len(pieces) > 1 else set()
            if all(y < h for y, _ in below) and not below & others:
                piece[1] = below
                moved = True
    out = [[0] * len(grid[0]) for _ in range(h)]
    biggest = max(pieces, key=lambda p: len(p[1]))
    for piece in pieces:
        for y, x in piece[1]:
            out[y][x] = 5 if piece is biggest else piece[0]
    return out


def falling_grid(r):
    """Separate shapes (no two touch), one of them strictly the biggest."""
    moves = ((0, 1), (1, 0), (0, -1), (-1, 0))
    while True:
        grid = [[0] * 12 for _ in range(12)]
        sizes = [r.randint(5, 7)] + [r.randint(1, 4) for _ in range(5)]
        r.shuffle(sizes)
        ok = True
        for size in sizes:
            for _ in range(200):
                cells = {(r.randrange(9), r.randrange(12))}
                while len(cells) < size:
                    y, x = r.choice(sorted(cells))
                    dy, dx = r.choice(moves)
                    if 0 <= y + dy < 12 and 0 <= x + dx < 12:
                        cells.add((y + dy, x + dx))
                if all(not grid[y][x] and all(not (0 <= y + dy < 12 and 0 <= x + dx < 12 and grid[y + dy][x + dx])
                                              for dy, dx in moves) for y, x in cells):
                    colour = r.choice([1, 2, 3, 4])
                    for y, x in cells:
                        grid[y][x] = colour
                    break
            else:
                ok = False
                break
        if ok:
            return grid


def fill(grid):
    """Rule of l3: cells walled off from the border turn 2 if the region's size is even, else 3."""
    h, w = len(grid), len(grid[0])
    empty = [[0 if v else 9 for v in row] for row in grid]
    out = [row[:] for row in grid]
    for colour, cells in shapes(empty):
        if not any(y in (0, h - 1) or x in (0, w - 1) for y, x in cells):
            for y, x in cells:
                out[y][x] = 2 if len(cells) % 2 == 0 else 3
    return out


def walled_grid(r):
    """A few rectangle outlines; some have a gap, so they enclose nothing."""
    while True:
        grid, boxes = [[0] * 14 for _ in range(14)], []
        for _ in range(60):
            bh, bw = r.randint(3, 6), r.randint(3, 6)
            top, left = r.randrange(14 - bh + 1), r.randrange(14 - bw + 1)
            if any(top <= b + bh2 and b <= top + bh and left <= l + bw2 and l <= left + bw for b, l, bh2, bw2 in boxes):
                continue
            boxes.append((top, left, bh, bw))
            if len(boxes) == 4:
                break
        if len(boxes) < 4:
            continue
        for n, (top, left, bh, bw) in enumerate(boxes):
            ring = [(y, x) for y in range(top, top + bh) for x in range(left, left + bw)
                    if y in (top, top + bh - 1) or x in (left, left + bw - 1)]
            for y, x in ring:
                grid[y][x] = 1
            if n == 0:
                corners = {(top, left), (top, left + bw - 1), (top + bh - 1, left), (top + bh - 1, left + bw - 1)}
                y, x = r.choice([c for c in ring if c not in corners])
                grid[y][x] = 0
        filled = {v for row in fill(grid) for v in row}
        if {2, 3} <= filled:
            return grid


def grid_judge(expected):
    def judge(reply):
        blocks = re.findall(r"```[a-z]*[ \t]*\n(.*?)```", reply, re.S)
        if not blocks:
            return False, "no code block in the reply"
        groups = [g.split() for g in re.split(r"\n\s*\n", blocks[-1].strip())]
        got = ["\n".join(g) for g in groups if g]
        right = sum(a == b for a, b in zip(got, expected))
        return got == expected, f"{right} of {len(expected)} grids exactly right"
    return judge


def grid_job(name, make, rule):
    r = rng(name)
    examples = [make(r) for _ in range(4)]
    tests = [make(r) for _ in range(2)]
    prompt = ("Each example below turns an input grid into an output grid by the same rule. 0 is an empty cell, "
              "other digits are colours. Work out the rule, then give the outputs for the two test inputs.\n\n"
              + "\n\n".join(f"Example {i} input:\n{show(g)}\nExample {i} output:\n{show(rule(g))}"
                            for i, g in enumerate(examples, 1))
              + "\n\n" + "\n\n".join(f"Test {i} input:\n{show(g)}" for i, g in enumerate(tests, 1))
              + "\n\nEnd your reply with one code block that holds only the two output grids, one row of digits "
                "per line, with one empty line between the grids.")
    return prompt, grid_judge([show(rule(g)) for g in tests])


QUESTIONS = [
    ("l1-interpreter", "Coding", "Build an interpreter for a small language from its description", l1),
    ("l2-falling-shapes", "Reasoning", "Work out a rule about shapes from four examples",
     lambda: grid_job("l2", falling_grid, fall)),
    ("l3-closed-rooms", "Reasoning", "Work out a rule about closed rooms from four examples",
     lambda: grid_job("l3", walled_grid, fill)),
]

TASKS = [(job_id, group, title, as_job(build)) for job_id, group, title, build in QUESTIONS]
