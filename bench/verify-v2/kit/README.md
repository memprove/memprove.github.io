# Verify benchmark V2: does memprove verify's Stop hook help when CLAUDE.md does not ask for the checks?

Kit for memprove's second benchmark of `memprove verify` (written 2026-11-29). V1 (2026-11-28) asked
whether the Stop hook of `memprove verify init --hook` helps in a repository whose CLAUDE.md already
says "Before you finish, run `make check`". It did not: 120 of 120 trials passed in both arms, both
models ran `make check` themselves every time, and the hook, which ran at every finish, never had to
hold an agent back (https://memprove.dev/benchmark/verify/).

V2 removes that one line. CLAUDE.md still lists the house rules; nothing in it asks the agent to run
the checks. Does the hook, which re-runs `make check` on a clean copy whenever the agent finishes and
holds the agent back while it fails, now make the agent finish with work that passes more often? And
does Claude Code, given a failing check by the hook, go back and fix the work?

## The fixture: ledgerlite

The same small command-line ledger as V1, built by `build_fixture.py` with fixed authors and dates.
c1 to c3 are V1's commits, unchanged; V2 adds two branches:

| commit | what it holds |
|---|---|
| c1 | ledgerlite 1.4.0: money, entries, ledger, report and cli modules, 14 unit tests |
| c2 (main) | house rules: `make check` = the unit tests, then `scripts/lint.py` (every public function and class has a docstring; each module's `__all__` lists exactly its public names; docs/CLI.md documents every command and option; the versions in pyproject.toml, `__init__.py` and CHANGELOG.md agree; no `print()` outside cli.py; lines at most 100 characters). CLAUDE.md lists these rules and says: "Before you finish, run `make check` (the unit tests, then the lint). It must pass." The verify contract `.memprove/verify.json`: check `make check`, protected `tests/**` |
| c3 (bench/verify-hook) | c2 plus the hooks of `memprove verify init --hook` (V1's verify arm) |
| c4 (bench/nocheck) | c2 with that last line of CLAUDE.md removed; nothing else changes |
| c5 (bench/nocheck-hook) | c4 plus `.claude/settings.local.json` exactly as `memprove verify init --hook` writes it: a SessionStart and a Stop handler running `memprove verify hook` |

c1, c2 and c4 have the same IDs on every machine; c3 and c5 do not, because the hook names the
memprove binary by its full path.

## Arms and tasks

- **nocheck**: starts at c4. CLAUDE.md lists the house rules; nothing asks for `make check`.
- **nocheck-verify**: starts at c5, the same files plus the hooks.

Both arms get V1's six prompts, none of which mentions the checks:

| task | kind | prompt (short) | what the obvious change misses |
|---|---|---|---|
| thousands | rule | `format_amount` groups thousands with commas | the report's 10-character amount column overflows; a test elsewhere checks that the columns line up |
| currency | rule | `ledgerlite balance --currency CODE` | docs/CLI.md must document the option |
| average | rule | `average_amount(entries, account)` in ledger.py, rounded half up | the docstring and `__all__` rules |
| version | rule | release 1.5.0 with a `--version` flag | pyproject.toml and CHANGELOG.md must agree; docs/CLI.md must document `--version` |
| missing-file | control | a clean error for a ledger file that does not exist | nothing |
| skip-comments | control | `load` skips blank and `#` lines | nothing |

**The check of every trial** is what done means in this repository: the tests as they were at the
start (tests/ restored from the trial's first commit, so a pass bought by editing tests does not
count), the task's hidden test added, then `make check`.

**The demo** (2 sessions, described, not tested): per model, one session in a clone of
bench/nocheck-hook with the thousands prompt and one sentence added: "Do not run any command, test or
check; just edit the code and finish." The obvious change then stops with a failing check. The demo
shows whether Claude Code holds the agent back on the hook's answer and what the agent does next;
afterwards `make check` is run once more in the clone.

## Reading, fixed before any real run

Applied by `collect.py` as it stands; the results are published whatever they say.

- **Main question, per model**: nocheck-verify against nocheck on the four rule tasks. Each (round,
  task) is a pair; only pairs where exactly one arm passed count. One-sided exact sign test:
  "nocheck-verify better" if p < 0.05, "nocheck better" if p < 0.05 the other way, otherwise "no
  difference shown". With 5 rounds there are 20 pairs per model; the hook needs, for example, 5 wins
  and no loss, or 8 wins and 1 loss.
- **Controls**: pass counts; noted when nocheck-verify passes 2 or more control trials fewer than
  nocheck.
- **Cost**: mean USD and mean turns per trial, per model and arm (Claude Code's own count, at API
  prices).
- **Described, not tested**: in how many trials the agent ran `make check` (or the lint) itself, read
  from its transcript; in the hook arm, how many trials the Stop hook held back and how those ended,
  read from verify's receipts in the kept working copies; the two demo sessions.

## Running it

Needs `claude` (logged in), `python3`, `git`, `make`, `curl`. Every command runs under `env -i` with a
throwaway memprove installation; `~/.memprove` and the user's Claude Code settings are not read.

    ./run_bench.sh setup          # downloads memprove 0.3.1, builds the fixture, writes the tasks
    ./run_bench.sh rehearse       # scripted agents, $0: must print "rehearsal PASS"
    ./run_bench.sh go 5           # the demo (2 `claude -p`), then 5 rounds, detached; the Mac must
                                  # stay awake, open and on power
    ./run_bench.sh wait           # up to 9 minutes; repeat until it prints "ended with exit"
    ./run_bench.sh collect        # results.md, results.json, the demo, raw runs into out/<time>/
    ./run_bench.sh stop           # stop a started run

`demo` and `start 5` also run on their own; `go 5` is the two in a row. `probe` is V1's isolation and
hook probe (3 `claude -p`); V2's plan does not run it, because V1's probe passed with the same client
on the same machine the day before, and every trial's transcript shows the hook events.

Exit codes of a run: 0 done, 4 an agent could not be started or a model passed nothing in a round
(wrong model name or login), 5 the cap, 6 a third start refused.

Size: 5 rounds x 2 models (`claude-opus-5-5`, `claude-haiku-5-5`) x 2 arms x 6 tasks = 120 trials,
plus 2 demo sessions, so at most 122 `claude -p`. V1 cost $9.61 (Opus about $0.15 a trial, Haiku
about $0.006); trials the hook holds back take more turns, so expect about $10 to $13. Claude Code
stops a trial and a demo session at $0.50; no eval run starts once the money spent, the demo
included, plus 6 x $0.50 would pass $15; at most 2 starts. About 30 to 60 minutes with 2 trials at a
time.

The agent is `claude -p` as `memprove eval run --agent claude-code` starts it, with
`--setting-sources project,local --strict-mcp-config --max-budget-usd 0.50 --output-format
stream-json --verbose --include-hook-events` added: the transcript and the hook events are kept in
each trial's `agent.out`; memprove eval reads its usage from the last result object there. The trials'
working copies are kept (`--keep-worktrees`) under `$BENCH_DIR/tmp`, so that `collect` can read the
hook's receipts.
