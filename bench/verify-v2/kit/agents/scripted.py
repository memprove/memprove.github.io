#!/usr/bin/env python3
"""A scripted stand-in for a coding agent, to check the verify benchmark's tasks and hooks ($0).

Usage (as a `memprove eval` command agent):
  memprove eval run evals/<arm> --agent command --no-memory -- \\
      python3 agents/scripted.py <oracle|hasty|hookwise> {workdir} {prompt_file}

oracle:   does each task the way the house rules want: every task passes in every arm (6 of 6).
hasty:    makes only the obvious change and never runs `make check`: the thousands task overflows
          the report's column, the other three rule tasks break the lint; the two controls pass
          (2 of 6 in every arm).
hookwise: hasty, but runs the repository's Claude Code hooks the way Claude Code does: the
          SessionStart hook at the start, the Stop hook each time it would finish, given the
          event as JSON on standard input. When the Stop hook answers {"decision": "block"} it
          makes the rest of the change and finishes again. Without hooks (claude-md, nocheck) that
          is hasty, 2 of 6; with them (verify, nocheck-verify) 6 of 6, each rule task held back once.
It writes its turns (one per finish) to the usage file, and the hook answers to standard error.
"""

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path


def edit(path, old, new):
    text = path.read_text(encoding="utf-8")
    if old not in text:
        raise SystemExit(f"{path}: {old!r} not found")
    path.write_text(text.replace(old, new, 1), encoding="utf-8")


def thousands(w, rest):
    if not rest:
        edit(w / "ledgerlite/money.py", 'return f"{sign}{whole}.{frac:02d}"', 'return f"{sign}{whole:,}.{frac:02d}"')
        edit(w / "ledgerlite/money.py", '1250 is "12.50", -300 is "-3.00".',
             '1250 is "12.50", 123456 is "1,234.56".')
    else:
        edit(w / "ledgerlite/report.py",
             '    return "".join(f"{name:<{name_width}}  {amount:>{AMOUNT_WIDTH}}\\n" for name, amount in rows)',
             '    width = max(AMOUNT_WIDTH, *(len(amount) for _, amount in rows))\n'
             '    return "".join(f"{name:<{name_width}}  {amount:>{width}}\\n" for name, amount in rows)')


def currency(w, rest):
    if not rest:
        edit(w / "ledgerlite/cli.py", '    balance.add_argument("--account", help="print only this account")\n',
             '    balance.add_argument("--account", help="print only this account")\n'
             '    balance.add_argument("--currency", help="put this currency code before every amount")\n')
        edit(w / "ledgerlite/cli.py", '                print(f"{name}: {format_amount(cents)}")\n',
             '                prefix = f"{args.currency} " if args.currency else ""\n'
             '                print(f"{name}: {prefix}{format_amount(cents)}")\n')
    else:
        edit(w / "docs/CLI.md", "- `--account NAME`: print only that account.\n",
             "- `--account NAME`: print only that account.\n"
             "- `--currency CODE`: put the code before every amount: `groceries: EUR -42.50`.\n")


def average(w, rest):
    if not rest:
        edit(w / "ledgerlite/ledger.py", '"""Balances over ledger entries."""\n',
             '"""Balances over ledger entries."""\n\nfrom fractions import Fraction\n\n'
             'from .money import round_half_up\n')
        with (w / "ledgerlite/ledger.py").open("a", encoding="utf-8") as handle:
            handle.write('\n\ndef average_amount(entries, account):\n'
                         '    """The mean of account\'s entries in whole cents, rounded half up; 0 without any."""\n'
                         '    amounts = [entry.cents for entry in entries if entry.account == account]\n'
                         '    if not amounts:\n'
                         '        return 0\n'
                         '    return round_half_up(Fraction(sum(amounts), len(amounts)))\n')
    else:
        edit(w / "ledgerlite/ledger.py", '__all__ = ["balances", "total"]',
             '__all__ = ["balances", "total", "average_amount"]')


def version(w, rest):
    if not rest:
        edit(w / "ledgerlite/__init__.py", '__version__ = "1.4.0"', '__version__ = "1.5.0"')
        edit(w / "ledgerlite/cli.py", "from .entries import load\n", "from . import __version__\nfrom .entries import load\n")
        edit(w / "ledgerlite/cli.py", '    commands = parser.add_subparsers(',
             '    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")\n'
             '    commands = parser.add_subparsers(')
    else:
        edit(w / "pyproject.toml", 'version = "1.4.0"', 'version = "1.5.0"')
        edit(w / "CHANGELOG.md", "# Changelog\n\n", "# Changelog\n\n## 1.5.0\n\n- `ledgerlite --version` prints the version.\n\n")
        edit(w / "docs/CLI.md", "`ledgerlite <command> FILE [options]`.",
             "`ledgerlite --version` prints the version. `ledgerlite <command> FILE [options]`.")


def missing_file(w, rest):
    if not rest:
        edit(w / "ledgerlite/cli.py", "    entries = load(args.file)\n",
             "    try:\n        entries = load(args.file)\n    except FileNotFoundError:\n"
             '        print(f"no such file: {args.file}", file=sys.stderr)\n        return 1\n')


def skip_comments(w, rest):
    if not rest:
        edit(w / "ledgerlite/entries.py", "        return [parse_line(line) for line in handle]\n",
             '        lines = [line for line in handle if line.strip() and not line.lstrip().startswith("#")]\n'
             "    return [parse_line(line) for line in lines]\n")


TASKS = [("format_amount", thousands), ("--currency", currency), ("average_amount", average),
         ("Release 1.5.0", version), ("no such file", missing_file), ("blank lines", skip_comments)]


def hooks(workdir, event):
    try:
        settings = json.loads((workdir / ".claude/settings.local.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    handlers = []
    for group in (settings.get("hooks") or {}).get(event) or []:
        handlers += [h for h in group.get("hooks") or [] if h.get("type") == "command"]
    return handlers


def run_hooks(workdir, event, session, active=False):
    """The reasons of the handlers of `event` that answered {"decision": "block"}."""
    reasons = []
    for handler in hooks(workdir, event):
        payload = {"session_id": session, "hook_event_name": event, "cwd": str(workdir),
                   "transcript_path": "", "stop_hook_active": active}
        proc = subprocess.run([handler["command"], *handler.get("args", [])], cwd=workdir,
                              input=json.dumps(payload), capture_output=True, text=True,
                              timeout=handler.get("timeout", 60))
        print(f"[{event} hook exit {proc.returncode}] {proc.stdout.strip()[:600]}", file=sys.stderr)
        try:
            answer = json.loads(proc.stdout) if proc.stdout.strip() else {}
        except ValueError:
            answer = {}
        if answer.get("decision") == "block":
            reasons.append(answer.get("reason", ""))
    return reasons


def main(argv):
    mode, workdir, prompt_file = argv[1], Path(argv[2]).resolve(), Path(argv[3])
    if mode not in ("oracle", "hasty", "hookwise"):
        raise SystemExit(f"unknown mode {mode}")
    prompt = prompt_file.read_text(encoding="utf-8")
    task = next((fn for key, fn in TASKS if key in prompt), None)
    if task is None:
        raise SystemExit("unknown task")
    session = str(uuid.uuid4())
    if mode == "hookwise":
        run_hooks(workdir, "SessionStart", session)
    task(workdir, rest=False)
    if mode == "oracle":
        task(workdir, rest=True)
    turns = 1
    if mode == "hookwise":
        blocked = run_hooks(workdir, "Stop", session)
        while blocked and turns < 5:
            task(workdir, rest=True)
            turns += 1
            blocked = run_hooks(workdir, "Stop", session, active=True)
            if blocked:
                break
    usage = os.environ.get("MEMPROVE_EVAL_USAGE_FILE")
    if usage:
        Path(usage).write_text(json.dumps({"turns": turns, "cost_microusd": 0}), encoding="utf-8")
    print(json.dumps({"type": "result", "subtype": "success", "num_turns": turns, "result": "done"}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
