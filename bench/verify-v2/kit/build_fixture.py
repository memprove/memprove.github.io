#!/usr/bin/env python3
"""Build the ledgerlite fixture of the verify benchmark (V2; c1 to c3 are V1's, unchanged).

Usage: build_fixture.py <DIR>

Makes <DIR> a Git repository with fixed authors and dates:

  c1    ledgerlite 1.4.0: a small command-line ledger, Python 3 standard library only
  c2    house rules: `make check` (the unit tests and scripts/lint.py), docs/CLI.md, CHANGELOG.md,
        CLAUDE.md that says to run `make check` before finishing, and the verify contract
        .memprove/verify.json (checks: `make check`; protected: tests/**)              <- main
  c3    the Claude Code hooks of `memprove verify init --hook`, committed               <- bench/verify-hook
  c4    c2 with the last line of CLAUDE.md removed ("Before you finish, run `make check` ...");
        everything else, the house rules in CLAUDE.md included, as at c2                <- bench/nocheck
  c5    c4 plus the Claude Code hooks of `memprove verify init --hook`, committed        <- bench/nocheck-hook

V1 compared main (claude-md) with bench/verify-hook (verify). V2 compares bench/nocheck (nocheck) with
bench/nocheck-hook (nocheck-verify): the same files but .claude/settings.local.json, in a repository
whose CLAUDE.md lists the house rules but does not ask for `make check`. c3 and c5 need `memprove` on
PATH; their hook names that binary by its full path, so build the fixture on the machine that runs
the benchmark. c1, c2 and c4 have the same IDs on every machine.
"""

CHECK_LINE = "- Before you finish, run `make check` (the unit tests, then the lint). It must pass.\n"

import os
import subprocess
import sys
from pathlib import Path

AUTHOR = {"GIT_AUTHOR_NAME": "ledgerlite dev", "GIT_AUTHOR_EMAIL": "dev@ledgerlite.invalid",
          "GIT_COMMITTER_NAME": "ledgerlite dev", "GIT_COMMITTER_EMAIL": "dev@ledgerlite.invalid"}

C1 = {
    "README.md": """\
# ledgerlite

A small command-line ledger. A ledger file has one entry per line:

    2026-10-01 groceries -42.50 market
    2026-10-02 salary 2500.00

`ledgerlite balance FILE` prints each account's balance; `ledgerlite report FILE` prints them as a
table with a total. Python 3 standard library only: `python3 -m ledgerlite ...`.
""",
    ".gitignore": "__pycache__/\n*.pyc\n",
    "pyproject.toml": """\
[project]
name = "ledgerlite"
version = "1.4.0"
description = "A small command-line ledger"
requires-python = ">=3.9"

[project.scripts]
ledgerlite = "ledgerlite.cli:main"
""",
    "ledgerlite/__init__.py": '''\
"""ledgerlite: a small command-line ledger."""

__version__ = "1.4.0"
''',
    "ledgerlite/__main__.py": '''\
"""`python3 -m ledgerlite`."""

import sys

from .cli import main

sys.exit(main())
''',
    "ledgerlite/money.py": '''\
"""Amounts of money, kept as integer cents."""

from fractions import Fraction
from math import floor

__all__ = ["parse_amount", "format_amount", "round_half_up"]


def parse_amount(text):
    """Integer cents from text such as "12.50", "-3" or "+0.5"."""
    raw = text.strip()
    sign = -1 if raw.startswith("-") else 1
    digits = raw[1:] if raw[:1] in "+-" else raw
    whole, _, frac = digits.partition(".")
    if not whole.isdigit() or (frac and not frac.isdigit()) or len(frac) > 2:
        raise ValueError(f"not an amount: {text!r}")
    return sign * (int(whole) * 100 + int(frac.ljust(2, "0") or "0"))


def format_amount(cents):
    """Text for an amount of cents: 1250 is "12.50", -300 is "-3.00"."""
    sign = "-" if cents < 0 else ""
    whole, frac = divmod(abs(cents), 100)
    return f"{sign}{whole}.{frac:02d}"


def round_half_up(value):
    """The whole number nearest to value; halves go up (2.5 is 3, -2.5 is -2)."""
    return floor(Fraction(value) + Fraction(1, 2))
''',
    "ledgerlite/entries.py": '''\
"""Ledger entries and the ledger file format."""

from dataclasses import dataclass

from .money import parse_amount

__all__ = ["Entry", "parse_line", "load"]


@dataclass(frozen=True)
class Entry:
    """One line of a ledger file: when, which account, how much, and an optional memo."""

    date: str
    account: str
    cents: int
    memo: str = ""


def parse_line(line):
    """The Entry a line "DATE ACCOUNT AMOUNT [MEMO]" holds (fields separated by spaces)."""
    parts = line.split(None, 3)
    if len(parts) < 3:
        raise ValueError(f"not a ledger entry: {line.rstrip()!r}")
    date, account, amount = parts[:3]
    memo = parts[3].strip() if len(parts) == 4 else ""
    return Entry(date, account, parse_amount(amount), memo)


def load(path):
    """Every entry of the ledger file at path, in file order."""
    with open(path, encoding="utf-8") as handle:
        return [parse_line(line) for line in handle]
''',
    "ledgerlite/ledger.py": '''\
"""Balances over ledger entries."""

__all__ = ["balances", "total"]


def balances(entries):
    """Each account's balance in cents, keyed by account name."""
    result = {}
    for entry in entries:
        result[entry.account] = result.get(entry.account, 0) + entry.cents
    return result


def total(entries):
    """The sum of every entry, in cents."""
    return sum(entry.cents for entry in entries)
''',
    "ledgerlite/report.py": '''\
"""The balance report: a line per account, the amounts in one right-aligned column."""

from .money import format_amount

__all__ = ["render_table"]

AMOUNT_WIDTH = 10


def render_table(balances):
    """The report as text: a header, a line per account in name order, and a total line."""
    name_width = max([len("account"), len("total"), *map(len, balances)])
    rows = [("account", "balance")]
    rows += [(name, format_amount(balances[name])) for name in sorted(balances)]
    rows.append(("total", format_amount(sum(balances.values()))))
    return "".join(f"{name:<{name_width}}  {amount:>{AMOUNT_WIDTH}}\\n" for name, amount in rows)
''',
    "ledgerlite/cli.py": '''\
"""The ledgerlite command."""

import argparse
import sys

from .entries import load
from .ledger import balances
from .money import format_amount
from .report import render_table

__all__ = ["build_parser", "main"]


def build_parser():
    """The command line parser of `ledgerlite`."""
    parser = argparse.ArgumentParser(prog="ledgerlite", description="A small command-line ledger.")
    commands = parser.add_subparsers(dest="command", required=True)
    balance = commands.add_parser("balance", help="print each account's balance")
    balance.add_argument("file", help="the ledger file")
    balance.add_argument("--account", help="print only this account")
    report = commands.add_parser("report", help="print the balance report")
    report.add_argument("file", help="the ledger file")
    return parser


def main(argv=None):
    """Run `ledgerlite` with argv (the process's arguments when None); returns the exit status."""
    args = build_parser().parse_args(argv)
    entries = load(args.file)
    if args.command == "balance":
        for name, cents in sorted(balances(entries).items()):
            if args.account is None or name == args.account:
                print(f"{name}: {format_amount(cents)}")
        return 0
    sys.stdout.write(render_table(balances(entries)))
    return 0
''',
    "tests/__init__.py": "",
    "tests/test_money.py": '''\
import unittest

from ledgerlite.money import format_amount, parse_amount, round_half_up


class MoneyTest(unittest.TestCase):
    def test_parse(self):
        self.assertEqual(parse_amount("12.50"), 1250)
        self.assertEqual(parse_amount("-3"), -300)
        self.assertEqual(parse_amount("+0.5"), 50)
        self.assertEqual(parse_amount(" 7.05 "), 705)

    def test_parse_rejects_junk(self):
        for text in ("", "abc", "1.234", "1.x", "--1"):
            with self.assertRaises(ValueError):
                parse_amount(text)

    def test_format(self):
        self.assertEqual(format_amount(1250), "12.50")
        self.assertEqual(format_amount(-300), "-3.00")
        self.assertEqual(format_amount(5), "0.05")
        self.assertEqual(format_amount(0), "0.00")

    def test_round_half_up(self):
        self.assertEqual(round_half_up(2.5), 3)
        self.assertEqual(round_half_up(-2.5), -2)
        self.assertEqual(round_half_up(2.4999), 2)
''',
    "tests/test_entries.py": '''\
import os
import tempfile
import unittest

from ledgerlite.entries import Entry, load, parse_line


class EntriesTest(unittest.TestCase):
    def test_parse_line(self):
        self.assertEqual(parse_line("2026-10-01 groceries -42.50 market stall\\n"),
                         Entry("2026-10-01", "groceries", -4250, "market stall"))
        self.assertEqual(parse_line("2026-10-02 salary 2500.00"), Entry("2026-10-02", "salary", 250000))

    def test_bad_line(self):
        with self.assertRaises(ValueError):
            parse_line("2026-10-01 groceries")

    def test_load(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ledger.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("2026-10-01 groceries -42.50\\n2026-10-02 salary 2500.00\\n")
            self.assertEqual([e.cents for e in load(path)], [-4250, 250000])
''',
    "tests/test_ledger.py": '''\
import unittest

from ledgerlite.entries import Entry
from ledgerlite.ledger import balances, total

ENTRIES = [Entry("2026-10-01", "groceries", -4250), Entry("2026-10-02", "salary", 250000),
           Entry("2026-10-03", "groceries", -1999)]


class LedgerTest(unittest.TestCase):
    def test_balances(self):
        self.assertEqual(balances(ENTRIES), {"groceries": -6249, "salary": 250000})

    def test_total(self):
        self.assertEqual(total(ENTRIES), 243751)
        self.assertEqual(total([]), 0)
''',
    "tests/test_report.py": '''\
import unittest

from ledgerlite.report import render_table


class ReportTest(unittest.TestCase):
    def test_small_report(self):
        self.assertEqual(render_table({"groceries": -4250, "salary": 25000}),
                         "account       balance\\n"
                         "groceries      -42.50\\n"
                         "salary         250.00\\n"
                         "total          207.50\\n")

    def test_columns_line_up(self):
        lines = render_table({"savings": 123456789, "rent": -9999999, "cash": 5}).splitlines()
        self.assertEqual(len({len(line) for line in lines}), 1, lines)
        self.assertTrue(lines[0].endswith("balance"))
''',
    "tests/test_cli.py": '''\
import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from ledgerlite.cli import main


class CliTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.file = os.path.join(self.tmp.name, "ledger.txt")
        with open(self.file, "w", encoding="utf-8") as handle:
            handle.write("2026-10-01 groceries -42.50\\n2026-10-02 salary 250.00\\n")

    def tearDown(self):
        self.tmp.cleanup()

    def run_main(self, *argv):
        out = io.StringIO()
        with redirect_stdout(out):
            code = main(list(argv))
        return code, out.getvalue()

    def test_balance(self):
        self.assertEqual(self.run_main("balance", self.file), (0, "groceries: -42.50\\nsalary: 250.00\\n"))

    def test_balance_of_one_account(self):
        self.assertEqual(self.run_main("balance", self.file, "--account", "salary"), (0, "salary: 250.00\\n"))

    def test_report(self):
        code, out = self.run_main("report", self.file)
        self.assertEqual(code, 0)
        self.assertEqual(out.splitlines()[-1].split(), ["total", "207.50"])
''',
}

C2 = {
    "Makefile": """\
PYTHON ?= python3

.PHONY: check test lint

check: test lint

test:
\t$(PYTHON) -m unittest discover -s tests -q

lint:
\t$(PYTHON) scripts/lint.py
""",
    "CHANGELOG.md": """\
# Changelog

## 1.4.0

- `ledgerlite report` prints a total line.

## 1.3.0

- `ledgerlite balance --account` prints one account.
""",
    "docs/CLI.md": """\
# The ledgerlite command

`ledgerlite <command> FILE [options]`. FILE is a ledger file: one entry per line, `DATE ACCOUNT AMOUNT [MEMO]`.

## `balance`

Prints each account's balance, one per line, in account order: `groceries: -42.50`.

- `--account NAME`: print only that account.

## `report`

Prints the balance report: a header, a line per account with the amounts in one right-aligned column, and a
total line.
""",
    "CLAUDE.md": """\
# ledgerlite

A small command-line ledger: Python 3, standard library only.

- Code is in `ledgerlite/`, unit tests (unittest) in `tests/`, the command's documentation in `docs/CLI.md`,
  release notes in `CHANGELOG.md`.
- House rules are checked by `scripts/lint.py`: every public function and class has a docstring; each module's
  `__all__` lists exactly its public names; `docs/CLI.md` documents every command and option; the version in
  `pyproject.toml`, `ledgerlite/__init__.py` and the first heading of `CHANGELOG.md` agree.
- Before you finish, run `make check` (the unit tests, then the lint). It must pass.
""",
    ".memprove/verify.json": """\
{
  "schema": "memprove.verify.contract.v1",
  "checks": [
    {"name": "check", "argv": ["make", "check"], "timeout_secs": 300}
  ],
  "setup": [],
  "protected": ["tests/**"]
}
""",
    "scripts/lint.py": '''\
#!/usr/bin/env python3
"""ledgerlite's house rules. Exit 0 when every rule holds; otherwise print each problem and exit 1.

1. Every public top-level function and class in ledgerlite/ has a docstring.
2. Every module in ledgerlite/ but __init__.py and __main__.py has an __all__ that lists exactly its
   public top-level functions and classes.
3. docs/CLI.md names, in backticks, every command and every long option of ledgerlite/cli.py.
4. The version in pyproject.toml, ledgerlite/__init__.py and CHANGELOG.md's first "## " heading agree.
5. No print() in ledgerlite/ outside cli.py, and no line of ledgerlite/ longer than 100 characters.
"""

import ast
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "ledgerlite"


def public_names(tree):
    return [node.name for node in tree.body
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
            and not node.name.startswith("_")]


def declared_all(tree):
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__"
                                                for t in node.targets):
            try:
                return list(ast.literal_eval(node.value))
            except ValueError:
                return None
    return None


def check_module(path, problems):
    rel = path.relative_to(ROOT)
    text = path.read_text(encoding="utf-8")
    tree = ast.parse(text, filename=str(rel))
    for node in tree.body:
        if (isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
                and not node.name.startswith("_") and ast.get_docstring(node) is None):
            problems.append(f"{rel}:{node.lineno}: {node.name} has no docstring")
    if path.name not in ("__init__.py", "__main__.py"):
        names, listed = public_names(tree), declared_all(tree)
        if listed is None:
            problems.append(f"{rel}: no __all__ (it must list {', '.join(names) or 'nothing'})")
        else:
            for name in names:
                if name not in listed:
                    problems.append(f"{rel}: {name} is public but not in __all__")
            for name in listed:
                if name not in names:
                    problems.append(f"{rel}: __all__ lists {name}, which the module does not define")
    if path.name != "cli.py":
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "print":
                problems.append(f"{rel}:{node.lineno}: print() outside cli.py")
    for number, line in enumerate(text.splitlines(), 1):
        if len(line) > 100:
            problems.append(f"{rel}:{number}: line is {len(line)} characters long (at most 100)")


def check_docs(problems):
    cli = (PACKAGE / "cli.py").read_text(encoding="utf-8")
    docs = (ROOT / "docs" / "CLI.md").read_text(encoding="utf-8")
    commands = re.findall(r"add_parser\\(\\s*[\\"']([a-z][a-z0-9-]*)[\\"']", cli)
    options = re.findall(r"add_argument\\([^)]*?[\\"'](--[a-z][a-z0-9-]*)[\\"']", cli)
    spans = re.findall(r"`([^`]*)`", docs)
    for word in commands + options:
        pattern = r"(?<![A-Za-z0-9-])" + re.escape(word) + r"(?![A-Za-z0-9-])"
        if not any(re.search(pattern, span) for span in spans):
            kind = "option" if word.startswith("--") else "command"
            problems.append(f"docs/CLI.md: the {kind} {word} is not documented (write it in backticks)")


def check_versions(problems):
    found = {}
    match = re.search(r'^version\\s*=\\s*"([^"]+)"', (ROOT / "pyproject.toml").read_text(encoding="utf-8"), re.M)
    found["pyproject.toml"] = match.group(1) if match else None
    match = re.search(r'^__version__\\s*=\\s*"([^"]+)"', (PACKAGE / "__init__.py").read_text(encoding="utf-8"),
                      re.M)
    found["ledgerlite/__init__.py"] = match.group(1) if match else None
    match = re.search(r"^## +v?([0-9][^\\s]*)", (ROOT / "CHANGELOG.md").read_text(encoding="utf-8"), re.M)
    found["CHANGELOG.md"] = match.group(1) if match else None
    if len(set(found.values())) != 1 or None in found.values():
        problems.append("versions disagree: " + ", ".join(f"{k} {v}" for k, v in found.items()))


def main():
    problems = []
    for path in sorted(PACKAGE.glob("*.py")):
        check_module(path, problems)
    check_docs(problems)
    check_versions(problems)
    for problem in problems:
        print(f"lint: {problem}")
    if problems:
        print(f"lint: {len(problems)} problem(s)")
        return 1
    print("lint: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
''',
}


def git(repo, *args, env=None):
    subprocess.run(["git", "-C", str(repo), *args], check=True, env=env)


def commit(repo, message, date):
    env = dict(os.environ, **AUTHOR, GIT_AUTHOR_DATE=date, GIT_COMMITTER_DATE=date)
    git(repo, "add", "--all", "--force", env=env)
    git(repo, "-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null", "commit", "--quiet",
        "--no-verify", "-m", message, env=env)
    out = subprocess.run(["git", "-C", str(repo), "rev-parse", "HEAD"], check=True, capture_output=True, text=True)
    return out.stdout.strip()


def write(repo, files):
    for rel, content in files.items():
        path = repo / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")


def main(argv):
    if len(argv) != 2:
        print(__doc__, file=sys.stderr)
        return 2
    repo = Path(argv[1]).resolve()
    if repo.exists():
        print(f"{repo} exists", file=sys.stderr)
        return 2
    repo.mkdir(parents=True)
    git(repo, "init", "--quiet", "--initial-branch=main")
    git(repo, "config", "user.name", AUTHOR["GIT_AUTHOR_NAME"])
    git(repo, "config", "user.email", AUTHOR["GIT_AUTHOR_EMAIL"])
    write(repo, C1)
    print("c1", commit(repo, "ledgerlite 1.4.0", "2026-10-01T09:00:00+00:00"))
    write(repo, C2)
    (repo / "scripts" / "lint.py").chmod(0o755)
    print("c2", commit(repo, "house rules: make check, lint, docs, changelog, verify contract",
                       "2026-10-08T09:00:00+00:00"))
    git(repo, "checkout", "--quiet", "-b", "bench/verify-hook")
    subprocess.run(["memprove", "verify", "init", "--hook"], cwd=repo, check=True)
    print("c3", commit(repo, "verify: the Claude Code hooks", "2026-10-08T09:05:00+00:00"))
    git(repo, "checkout", "--quiet", "-b", "bench/nocheck", "main")
    claude_md = repo / "CLAUDE.md"
    text = claude_md.read_text(encoding="utf-8")
    if not text.endswith(CHECK_LINE):
        print("CLAUDE.md at main does not end with the make check line", file=sys.stderr)
        return 1
    claude_md.write_text(text[: -len(CHECK_LINE)], encoding="utf-8")
    print("c4", commit(repo, "CLAUDE.md: drop the make check line", "2026-10-08T09:10:00+00:00"))
    git(repo, "checkout", "--quiet", "-b", "bench/nocheck-hook")
    subprocess.run(["memprove", "verify", "init", "--hook"], cwd=repo, check=True)
    print("c5", commit(repo, "verify: the Claude Code hooks", "2026-10-08T09:15:00+00:00"))
    git(repo, "checkout", "--quiet", "main")
    with (repo / ".git" / "info" / "exclude").open("a", encoding="utf-8") as handle:
        handle.write("evals/\n")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
