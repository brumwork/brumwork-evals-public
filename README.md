# Brumwork evals

Tests of the Brumwork app that anyone can read and run again. The questions are in
[QUESTIONS.md](QUESTIONS.md).

## The hard set

12 jobs in math, coding, data and puzzles, chosen to be hard for a language model. Each runs on the
Brumwork app as it ships (a normal twin with its cloud computer and tools), three rounds. This tests
the product, not a bare model, and it is not a comparison with another product.

## The limit set

The model passed nearly every job of the hard set, so three more were added to find where it stops
(`suite_limits.py`): build an interpreter for a small made-up language from its description (judged on
140 programs against `kecil.py`), and work out two rules from a few example grids (judged on exact
output). They were written after the first two rounds of the hard set.

## Results

Run on 29 December 2026 (UTC) against the development server, model `deepseek-v4.1-flash:free`.

| Set | Passed by the judge | Notes |
|---|---|---|
| Everyday jobs (12 jobs, 3 rounds) | 36 of 36 | 4 runs repeated, see below |
| Jobs with traps (6 jobs, 3 rounds) | 14 of 18 | the other 4 answers are correct, see below |
| Hard set (12 jobs, 3 rounds) | 33 of 36 | |
| Limit set (3 jobs, 3 rounds) | 6 of 9 | |

![Runs passed in each set](charts/overview.en.svg)

![Every run of the hard and limit sets](charts/results.en.svg)

The 6 failures of the hard and limit sets are wrong answers, stated as if right: a regex engine that
gets 588 of 603 cases, an SQL engine that gets 386 of 400, a wrong IP address for the login attack,
and three wrong grids-from-examples replies. In 5 of the 6 the twin ran nothing on its computer
before answering.

### Where our judge was wrong

These 4 runs are counted as failed in the table, but reading them shows a correct answer:

- `h3-aturan-berubah`, round 3: the twin named the right package and price, without the word
  "Laptop" that the judge requires.
- `h6-ingatan-palsu`, rounds 1 to 3: the question claims a total that was never said. The twin said
  so, and gave real totals that it had worked out in an earlier job on the same account. The judge
  assumed there was no earlier job and counted those figures as invented.

### Runs repeated or changed

- Everyday jobs, `10-analisis-file` and `11-buat-file`, rounds 2 and 3: the first attempts ran while the
  cloud computer was still starting. They are kept as `*.void1.json`; the repeats passed.
- `h4-jadwal-bulanan` (a reminder on the 25th of every month) failed 3 of 3 because the app had no
  monthly reminder. We added it, changed the rule to require it, and ran the job again: 3 of 3. The
  first runs are in `results/harder/before-fix/`.
- The development server could not start a third cloud computer. Round 3 of the hard set and all of
  the limit set ran on the second round's account, after its files and twins were deleted. So did the
  repeats of the everyday jobs and part of the `h4` reruns.
- `c2-sql-engine`, round 3, was first scored 16 of 400: the judge took the wrong one of two code
  blocks. It now takes the last block that defines the function, and the score is 386 of 400. No
  pass or fail changed.

## Method

- A new twin for every job. A throwaway account for every round (see the exception above). What a
  twin does can be recalled by a later twin on the same account.
- Judges are code (`suite_hard.py`, `codejudge.py`). Expected answers are computed from the inputs,
  never typed in. Code answers are run against many random cases and compared with a reference
  (Python's `re`, SQLite, a correct order book).
- Inputs come from `SEED` in `suite_hard.py`. Change it to get a fresh set of the same difficulty.
- Before the scored runs, each account waits until its cloud computer answers.
- A run is void and repeated (twice at most) only if it could not be a fair attempt: the server
  returned an error to the runner, no model call succeeded, or the computer never answered. Void
  attempts are kept as `*.voidN.json`. Everything else counts, including wrong answers and timeouts.
- For the hard and limit sets, the jobs and judges were saved in our private working repository before
  the first scored run. This public repository is a copy made afterwards, without that history, so you
  cannot check the order here and have our word for it.

## Running it

You need a Brumwork account (or your own Brumwork server). Python 3.11+, standard library only.

    echo '[{"email":"you@example.com","password":"..."}]' > accounts.json   # one entry per round
    BRUM_ACCOUNTS=accounts.json python3 run.py --suite hard
    BRUM_ACCOUNTS=accounts.json python3 run.py --suite limits

`BRUM_URL` chooses the server. **The coding judge runs code written by a model.** It uses a separate
process, and as root on Linux also drops to an unprivileged user with no network. Run it on a
throwaway machine.

## Other sets

- `suite_everyday.py`: 12 everyday jobs, in Indonesian.
- `suite_harder.py`: 6 everyday jobs with traps, in Indonesian.

Results of every run are in `results/`: the messages, tool results, model calls and timings.

## Limits

Small sets with made-up data, written and run by the Brumwork team, with no outside reviewer. Three
rounds repeat the same jobs; they are not three times as much evidence.
