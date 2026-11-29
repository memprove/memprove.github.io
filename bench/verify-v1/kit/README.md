# Verify benchmark V1: does memprove verify's Stop hook beat a CLAUDE.md that says "run the checks"?

Kit for memprove's first public benchmark of `memprove verify` (2026-11-28). The memory benchmark M3
v2 (2026-11-26) found that memprove's memory did no better than the same notes in a plain CLAUDE.md;
this one asks the same kind of question of `memprove verify`: a repository already tells its agent,
in CLAUDE.md, to run `make check` before finishing. Does the Stop hook of `memprove verify init
--hook`, which re-runs that check on a clean copy whenever the agent finishes and holds the agent
back while it fails, make the agent finish with work that passes more often?

## The fixture: ledgerlite

A small command-line ledger in Python (standard library only), built by `build_fixture.py` with fixed
authors and dates:

| commit | what it holds |
|---|---|
| c1 | ledgerlite 1.4.0: money, entries, ledger, report and cli modules, 14 unit tests |
| c2 (main) | house rules: `make check` = the unit tests, then `scripts/lint.py` (every public function and class has a docstring; each module's `__all__` lists exactly its public names; docs/CLI.md documents every command and option; the versions in pyproject.toml, `__init__.py` and CHANGELOG.md agree; no `print()` outside cli.py; lines at most 100 characters). CLAUDE.md lists these rules and says: "Before you finish, run `make check` (the unit tests, then the lint). It must pass." The verify contract `.memprove/verify.json`: check `make check`, protected `tests/**` |
| c3 (bench/verify-hook) | c2 plus `.claude/settings.local.json` exactly as `memprove verify init --hook` writes it: a SessionStart and a Stop handler running `memprove verify hook` |

c1 and c2 have the same IDs on every machine; c3 does not, because the hook names the memprove binary
by its full path.

## Arms and tasks

- **claude-md**: starts at c2. The agent is told to run `make check`; nothing makes it.
- **verify**: starts at c3, the same files plus the hooks.

Both arms get the same six prompts, none of which mentions the checks:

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

## Reading, fixed before any real run

Applied by `collect.py` as it stands; the results are published whatever they say.

- **Main question, per model**: verify against claude-md on the four rule tasks. Each (round, task)
  is a pair; only pairs where exactly one arm passed count. One-sided exact sign test: "verify
  better" if p < 0.05, "claude-md better" if p < 0.05 the other way, otherwise "no difference shown".
  With 5 rounds there are 20 pairs per model; verify needs, for example, 5 wins and no loss, or 8
  wins and 1 loss.
- **Controls**: pass counts; noted when verify passes 2 or more control trials fewer than claude-md.
- **Cost**: mean USD and mean turns per trial, per model and arm (Claude Code's own count, at API
  prices).
- **Described, not tested**: in how many trials the agent ran `make check` (or the lint) itself, read
  from its transcript; in the verify arm, how many trials the Stop hook held back and how those
  ended, read from verify's receipts in the kept working copies.

## Running it

Needs `claude` (logged in), `python3`, `git`, `make`, `curl`. Every command runs under `env -i` with a
throwaway memprove installation; `~/.memprove` and the user's Claude Code settings are not read.

    ./run_bench.sh setup          # downloads memprove 0.3.1, builds the fixture, writes the tasks
    ./run_bench.sh rehearse       # scripted agents, $0: must print "rehearsal PASS"
    ./run_bench.sh probe          # 3 cheap `claude -p`: no user-level CLAUDE.md may show up, and
                                  # Claude Code must run the verify hook ("hook probe PASS")
    ./run_bench.sh start 5        # 5 rounds, detached; the Mac must stay awake, open and on power
    ./run_bench.sh wait           # up to 9 minutes; repeat until it prints "ended with exit"
    ./run_bench.sh collect        # results.md, results.json, raw runs into out/<time>/
    ./run_bench.sh stop           # stop a started run

Exit codes of a run: 0 done, 4 an agent could not be started or a model passed nothing in a round
(wrong model name or login), 5 the cap, 6 a third start refused.

Size: 5 rounds x 2 models (`claude-opus-5-5`, `claude-haiku-5-5`) x 2 arms x 6 tasks = 120 trials,
plus 3 probe calls, so at most 123 `claude -p`. Expected about $8 to $10 (Opus about $0.12 a trial and
Haiku about $0.005 in M3 v2; the hook adds turns when it holds an agent back); Claude Code stops a
trial at $0.50; no eval run starts once the money spent plus 6 x $0.50 would pass $15; at most 2
starts. About 1 to 2 hours with 2 trials at a time.

The agent is `claude -p` as `memprove eval run --agent claude-code` starts it, with
`--setting-sources project,local --strict-mcp-config --max-budget-usd 0.50 --output-format
stream-json --verbose --include-hook-events` added: the transcript and the hook events are kept in
each trial's `agent.out`; memprove eval reads its usage from the last result object there. The trials'
working copies are kept (`--keep-worktrees`) under `$BENCH_DIR/tmp`, so that `collect` can read the
hook's receipts.

## Rehearsal in the cloud (2026-11-28, scripted agents, $0)

`setup` with memprove 0.3.1 (5875e42b04d2) on Linux, then `rehearse`: oracle 6 of 6 in both arms;
hasty (the obvious change, no checks run) 2 of 6 in both, failing exactly the four rule tasks;
hookwise (hasty, but runs the repository's hooks the way Claude Code does, given the event as JSON on
standard input) 2 of 6 without the hook and 6 of 6 with it, each rule task held back once by the Stop
hook and passing at the second stop. No model was called. Whether Claude Code itself runs the hook is
what `probe` checks before any real run.
