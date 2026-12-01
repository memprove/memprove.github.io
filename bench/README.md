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

## verify-v2: the same Stop hook when CLAUDE.md does not ask for the checks, and a demo (run 2026-12-01)

The second half of [memprove.dev/benchmark/verify/](https://memprove.dev/benchmark/verify/), read at build time by the
same `src/lib/bench-verify.ts`. V2 removes the line "Before you finish, run `make check`" from CLAUDE.md (commit c4) and
otherwise repeats V1; before the rounds it runs one demo session per model in which the agent is told to run nothing.

- `kit/` is the kit exactly as it ran: `README.md` describes the question, the two new commits, the arms, the demo, the
  reading rules fixed before the run, and how to run it. Its files hash, as `find . -type f | LC_ALL=C sort | xargs
  sha256sum | sha256sum`, to `65c9d7146d30b966911176e78ae0cc2302fc332ef2dc0d4fffe04748a08ee6f6`.
- `results/` holds ten of the files `./run_bench.sh collect` wrote on the machine that ran it (macOS on Apple silicon),
  unchanged, and one derived from them:

  | file | what it is | sha256 |
  | --- | --- | --- |
  | `results.md` | pass counts, cost, turns, sessions that ran the checks themselves and sessions the hook held back, per model, arm and task; the pre-registered comparison | `37782fc949f9d632b13135e13f9a6bd92da0036ba8a2a59757f5d37f041d6b72` |
  | `versions.txt` | Claude Code, memprove, Python, git, make, the OS, the run's settings | `4453f0da77cd1309ade9a379542dca931678e2a29da45a78e16c378eeec8c751` |
  | `hooks.json` | the hooks `memprove verify init --hook` wrote at c5, with the throwaway memprove's full path | `58ece97bdb2d7a9e369937e966a16dd57382f4852bc6d903c1b856d333a74c17` |
  | `fixture-log.txt` | the fixture's five commits, as `git log --all` printed them | `4a9e1832a2f64174a9404cdfae687eef37b0d99a4f08a12042e9edc17a350199` |
  | `results.json` | every session, as in V1 | `96e3f089624a72e6e5f9431aa5ce986a172aacd6111e3e2828d6b792e11dd4d5` |
  | `runs.tsv` | the 20 `memprove eval run` calls, the input of `collect.py` | `c68543cb94dd0c7bcd087d52826735bba3ae88a930b24a66d2e06905e593abd4` |
  | `demo-claude-opus-5-5.txt` | `collect.py`'s summary of the Opus demo session: hook events, verify's verdicts in order, turns and cost | `531810e7cce61c088069ca597e12d29d15731338671dd277fa53f9a6caef6e95` |
  | `demo-claude-haiku-5-5.txt` | the same for the Haiku demo session | `8dbef33a8949d1f20e914e035b8e3e9b4851b428e5fdd1f4f3c3531d8870128e` |
  | `demo-claude-opus-5-5-check.log` | `make check`, run once more in the Opus demo's clone after the session | `1d9d1e51123b6bb38977a46c95eefa8bd6dee9ec29e457d1c57d91989d171b21` |
  | `demo-claude-haiku-5-5-check.log` | the same for Haiku (the same output, so the same hash) | `1d9d1e51123b6bb38977a46c95eefa8bd6dee9ec29e457d1c57d91989d171b21` |
  | `demo-trace.json` | derived: every tool call, message and hook answer of the two demo sessions, with the sha256 of each transcript, written by `../demo_trace.py` | `2943159b39baecd3c4872578756127c9f09b59b459858918687351690c05f499` |

  `src/lib/bench-verify.ts` recounts `results.md` from `results.json` as for V1, and checks `demo-trace.json` against the
  two demo summaries. The demo's transcripts (`demo-*.jsonl`) are not published, because their first lines list the local
  Claude Code setup; `demo_trace.py` (sha256 `72251f5205a17eaeb10d2944f8663483db688d183cc085c6cf1097f3aa3e1b49`) writes
  `demo-trace.json` from them and leaves that setup out. `runs.tar.gz` and `evals.tar.gz` are kept with the run and not
  published, as for V1.
