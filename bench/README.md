# Benchmarks

The kits and results behind [memprove.dev/benchmark/](https://memprove.dev/benchmark/). The page reads every result from
here at build time (`src/lib/bench.ts`); change a file and the page changes with it, or the build fails.

## m3-v2: memprove against a plain CLAUDE.md (run 2026-11-26)

- `kit/` is the kit exactly as it ran: `README.md` describes the question, the tasks, the reading rules fixed before the
  run, and how to run it. Its files hash, as `find . -type f | LC_ALL=C sort | xargs sha256sum | sha256sum`, to
  `9859c16418c846c08eaf33d19179753bf8ddeb1b5f711acee943c7476264ea38`. Only the executable bits were set here.
- `results/` holds four of the files `./run_bench.sh collect` wrote on the machine that ran it (macOS on Apple silicon),
  unchanged:

  | file | what it is | sha256 |
  | --- | --- | --- |
  | `results.md` | pass counts, cost and turns per model, arm and task; the pre-registered comparisons | `56c29ad0900f22fa6fd0e49d0594c4d03b07ba3330a8bec104be02f6357f66ad` |
  | `versions.txt` | Claude Code, memprove, Python, git, the OS, the run's settings | `0acf82c4047290679ebe4b058700b58bb56f334a18a71bf8a685b1a4b3bcff56` |
  | `pack-at-main.txt` | the Context Pack memprove printed at main: what the memprove arm was given | `16886ae6405e4e6f697ca4e2bff32b347e518b6540a3e868eb65251f6c753c8d` |
  | `fixture-log.txt` | the fixture's commits, as `git log --all` printed them | `edd1363ce56b2b4f865bd3197d8fa3d35af08ee4453c2adedf8237e2f20a1904` |
  | `results.json` | every session: round, model, arm, task, outcome, cost, turns, tokens, duration, its diff (first 6,000 characters) and its final message; the readings | `85d1dc77f5c7086451c2376e99fc4e275b4fc1241e73b69c6637a3d5b796e9b5` |
  | `runs.tsv` | the 30 `memprove eval run` calls: round, model, arm and run directory, the input of `collect.py` | `b90f3cfcd2af08bf437c60dbf0f7e9ad68d4bc4b5ff32369b58ce79183e8d78a` |

  `src/lib/bench.ts` recounts every pass count, mean cost and mean turns of `results.md` from `results.json` and fails the
  build if they differ. The collect step also wrote `runs.tar.gz` (the raw run directories), `evals.tar.gz` (the task
  files, which `kit/make_evals.py` writes again) and the two probe answers; they are kept with the run and not published.

One session's cost is undercounted (round 3, claude-haiku-5-5, memprove arm, refund-rounding): the agent ended its work in
a background task, and Claude Code's final JSON counts only its last turn. Its outcome is not affected.

## verify-v1: memprove verify's Stop hook against a CLAUDE.md that says to run the checks (run 2026-11-28)

The kits and results behind [memprove.dev/benchmark/verify/](https://memprove.dev/benchmark/verify/), read at build time
by `src/lib/bench-verify.ts`.

- `kit/` is the kit exactly as it ran: `README.md` describes the question, the fixture ledgerlite, the tasks, the reading
  rules fixed before the run, and how to run it. Its files hash, as `find . -type f | LC_ALL=C sort | xargs sha256sum |
  sha256sum`, to `40d790a26d689d9226dbbe85d825efc1d40671d9e3f65e220fadbacf1ab168f6`.
- `results/` holds six of the files `./run_bench.sh collect` wrote on the machine that ran it (macOS on Apple silicon),
  unchanged:

  | file | what it is | sha256 |
  | --- | --- | --- |
  | `results.md` | pass counts, cost, turns, sessions that ran the checks themselves and sessions the hook held back, per model, arm and task; the pre-registered comparison | `4f5525f967f0b0b312bb24edcbd4c8253dc24fcb2d452fa09d0d42827c2ef5fd` |
  | `versions.txt` | Claude Code, memprove, Python, git, make, the OS, the run's settings | `107186d4a066232a687427c2b0df3d45669f707c6c4b0151fc30a8146a5ef062` |
  | `hooks.json` | the hooks `memprove verify init --hook` wrote at c3, with the throwaway memprove's full path | `7c40e3b27db1e12e90cfb0d574e77d254ae35eae2fb4db94eb33381969d75bca` |
  | `fixture-log.txt` | the fixture's commits, as `git log --all` printed them | `28157c93a904b0219de2c1815ce872f099e47f4b293b44a1582b886abfc37e2f` |
  | `results.json` | every session: round, model, arm, task, outcome, cost, turns, tokens, duration, its diff, the commands it ran, the hook events Claude Code reported, verify's verdicts and its final message; the readings | `e95bf63be32cda0fb03318cc5766d3382b224a2ac47406f5fc72ea0ae659c606` |
  | `runs.tsv` | the 20 `memprove eval run` calls: round, model, arm and run directory, the input of `collect.py` | `e122c3959d48dfb21e7eccbfcadfeff39e21b7a90e6253bdaf345ec837ef2f3c` |

  `src/lib/bench-verify.ts` recounts every pass count, mean cost, mean turns, "ran the checks" and "held back" count of
  `results.md` from `results.json` and fails the build if they differ. The collect step also wrote `runs.tar.gz` (the raw
  run directories), `evals.tar.gz` (the task files, which `kit/make_evals.py` writes again) and the three probe answers;
  they are kept with the run and not published.
