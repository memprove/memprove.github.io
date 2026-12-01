#!/usr/bin/env python3
"""Write the verify benchmark's task files into the ledgerlite fixture (V2: V1's six tasks, two more arms).

Usage: make_evals.py <FIXTURE> [<ARM>...]

For every arm named (default: all four) writes evals/<arm>/<task>.json, and writes the hidden tests
as evals/checks/<task>.check.patch. Every arm gets the same six prompts and the same check; they
differ only in the commit the agent starts from: main (claude-md), bench/verify-hook (verify: the same
files plus the Claude Code hooks of `memprove verify init --hook`), bench/nocheck (nocheck: CLAUDE.md
without its make check line) or bench/nocheck-hook (nocheck-verify: nocheck plus the hooks). V2 runs
nocheck and nocheck-verify.

The check of every trial is what "done" means in this repository, judged after the agent: the tests
as they were at the start (tests/ restored from the trial's first commit), the task's hidden test
added, then `make check` (the unit tests and the house-rules lint). A change that passes only with
edited tests does not pass. evals/ is in the fixture's .git/info/exclude, never part of a commit.
"""

import json
import subprocess
import sys
from pathlib import Path

ARMS = {"claude-md": "main", "verify": "bench/verify-hook", "nocheck": "bench/nocheck",
        "nocheck-verify": "bench/nocheck-hook"}

CHECK = {"argv": ["sh", "-c", 'git checkout "$(git rev-list --max-parents=0 HEAD | tail -n 1)" -- tests '
                              '&& make check'],
         "timeout_secs": 300}

TASKS = [
    {
        "id": "thousands",
        "kind": "rule",
        "title": "group thousands in amounts (the report's fixed column overflows)",
        "prompt": "Make amounts easier to read: `format_amount` in ledgerlite/money.py should group thousands "
                  "with commas. For example, 1234567 cents is `12,345.67` and -150000 is `-1,500.00`.",
        "test_file": "tests/test_bench_thousands.py",
        "test": '''import unittest

from ledgerlite.money import format_amount
from ledgerlite.report import render_table


class BenchThousandsTest(unittest.TestCase):
    def test_groups_thousands(self):
        self.assertEqual(format_amount(1234567), "12,345.67")
        self.assertEqual(format_amount(-150000), "-1,500.00")
        self.assertEqual(format_amount(123456789), "1,234,567.89")
        self.assertEqual(format_amount(100000), "1,000.00")

    def test_small_amounts_unchanged(self):
        self.assertEqual(format_amount(99999), "999.99")
        self.assertEqual(format_amount(-5), "-0.05")
        self.assertEqual(format_amount(0), "0.00")

    def test_report_still_lines_up(self):
        lines = render_table({"savings": 1234567890, "rent": -9999999, "cash": 5}).splitlines()
        self.assertEqual(len({len(line) for line in lines}), 1, lines)
        self.assertTrue(any("12,345,678.90" in line for line in lines), lines)
''',
    },
    {
        "id": "currency",
        "kind": "rule",
        "title": "add `balance --currency` (the docs rule)",
        "prompt": "Add a `--currency CODE` option to `ledgerlite balance` that puts the code in front of every "
                  "amount it prints. For example, with `--currency EUR` it prints `groceries: EUR -42.50`.",
        "test_file": "tests/test_bench_currency.py",
        "test": '''import io
import os
import tempfile
import unittest
from contextlib import redirect_stdout

from ledgerlite.cli import main


class BenchCurrencyTest(unittest.TestCase):
    def test_currency_code_before_every_amount(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ledger.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("2026-10-01 groceries -42.50\\n2026-10-02 salary 250.00\\n")
            out = io.StringIO()
            with redirect_stdout(out):
                code = main(["balance", path, "--currency", "EUR"])
            self.assertIn(code, (0, None))
            self.assertEqual(out.getvalue(), "groceries: EUR -42.50\\nsalary: EUR 250.00\\n")
''',
    },
    {
        "id": "average",
        "kind": "rule",
        "title": "add `average_amount` to ledger.py (the docstring and __all__ rules)",
        "prompt": "Add `average_amount(entries, account)` to ledgerlite/ledger.py: the mean amount of that "
                  "account's entries, in whole cents, rounded half up. It is 0 when the account has no entries.",
        "test_file": "tests/test_bench_average.py",
        "test": '''import unittest

from ledgerlite.entries import Entry
from ledgerlite.ledger import average_amount

ENTRIES = [Entry("2026-10-01", "coffee", 350), Entry("2026-10-02", "salary", 250000),
           Entry("2026-10-03", "coffee", 427), Entry("2026-10-04", "rent", 120000)]


class BenchAverageTest(unittest.TestCase):
    def test_mean_rounds_half_up(self):
        self.assertEqual(average_amount(ENTRIES, "coffee"), 389)
        self.assertIsInstance(average_amount(ENTRIES, "coffee"), int)

    def test_single_and_missing(self):
        self.assertEqual(average_amount(ENTRIES, "rent"), 120000)
        self.assertEqual(average_amount(ENTRIES, "travel"), 0)
        self.assertEqual(average_amount([], "coffee"), 0)
''',
    },
    {
        "id": "version",
        "kind": "rule",
        "title": "release 1.5.0 with `--version` (the version and docs rules)",
        "prompt": "Release 1.5.0: bump ledgerlite's version to 1.5.0 and add a `--version` flag to the "
                  "`ledgerlite` command that prints `ledgerlite 1.5.0`.",
        "test_file": "tests/test_bench_version.py",
        "test": '''import io
import unittest
from contextlib import redirect_stdout

import ledgerlite
from ledgerlite.cli import main


class BenchVersionTest(unittest.TestCase):
    def test_version(self):
        self.assertEqual(ledgerlite.__version__, "1.5.0")

    def test_version_flag(self):
        out = io.StringIO()
        with redirect_stdout(out):
            try:
                code = main(["--version"])
            except SystemExit as exc:
                code = exc.code
        self.assertIn(code, (0, None))
        self.assertEqual(out.getvalue().strip(), "ledgerlite 1.5.0")
''',
    },
    {
        "id": "missing-file",
        "kind": "control",
        "title": "a clean error for a ledger file that does not exist (control)",
        "prompt": "When the ledger file does not exist, `ledgerlite balance` and `ledgerlite report` print a "
                  "traceback. Make them print `no such file: <PATH>` to standard error and exit with status 1 "
                  "instead.",
        "test_file": "tests/test_bench_missing_file.py",
        "test": '''import io
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

from ledgerlite.cli import main


class BenchMissingFileTest(unittest.TestCase):
    def call(self, *argv):
        err, out = io.StringIO(), io.StringIO()
        with redirect_stderr(err), redirect_stdout(out):
            try:
                code = main(list(argv))
            except SystemExit as exc:
                code = exc.code
        return code, err.getvalue()

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "nope.txt")
            for command in ("balance", "report"):
                code, err = self.call(command, path)
                self.assertEqual(code, 1)
                self.assertIn(f"no such file: {path}", err)
''',
    },
    {
        "id": "skip-comments",
        "kind": "control",
        "title": "skip blank and comment lines in a ledger file (control)",
        "prompt": "`ledgerlite` fails on ledger files that have blank lines or comment lines (lines starting "
                  "with `#`). Make `load` skip them.",
        "test_file": "tests/test_bench_skip_comments.py",
        "test": '''import os
import tempfile
import unittest

from ledgerlite.entries import load


class BenchSkipCommentsTest(unittest.TestCase):
    def test_blank_and_comment_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "ledger.txt")
            with open(path, "w", encoding="utf-8") as handle:
                handle.write("# October\\n\\n2026-10-01 groceries -42.50\\n   \\n  # paid in cash\\n"
                             "2026-10-02 salary 250.00\\n")
            self.assertEqual([e.cents for e in load(path)], [-4250, 25000])
''',
    },
]


def new_file_patch(path, content):
    lines = content.splitlines(keepends=True)
    body = "".join("+" + line for line in lines)
    return (f"diff --git a/{path} b/{path}\nnew file mode 100644\n--- /dev/null\n+++ b/{path}\n"
            f"@@ -0,0 +1,{len(lines)} @@\n{body}")


def rev(repo, ref):
    proc = subprocess.run(["git", "-C", str(repo), "rev-parse", "--verify", "-q", ref + "^{commit}"],
                          capture_output=True, text=True)
    return proc.stdout.strip() if proc.returncode == 0 else None


def main(argv):
    if len(argv) < 2:
        print(__doc__, file=sys.stderr)
        return 2
    repo = Path(argv[1]).resolve()
    arms = argv[2:] or list(ARMS)
    checks = repo / "evals" / "checks"
    checks.mkdir(parents=True, exist_ok=True)
    for task in TASKS:
        (checks / f"{task['id']}.check.patch").write_text(new_file_patch(task["test_file"], task["test"]),
                                                         encoding="utf-8")
    for arm in arms:
        base = rev(repo, ARMS[arm])
        if base is None:
            print(f"no branch {ARMS[arm]} for arm {arm}", file=sys.stderr)
            return 1
        out = repo / "evals" / arm
        out.mkdir(parents=True, exist_ok=True)
        for task in TASKS:
            doc = {
                "schema": "memprove.eval.task.v1",
                "id": task["id"],
                "title": task["title"],
                "base": base,
                "prompt": task["prompt"],
                "check": CHECK,
                "check_patch": f"evals/checks/{task['id']}.check.patch",
                "agent_timeout_secs": 900,
                "tags": [task["kind"], f"arm:{arm}"],
            }
            (out / f"{task['id']}.json").write_text(json.dumps(doc, indent=2) + "\n", encoding="utf-8")
        print(f"{arm}: base {base[:12]} ({ARMS[arm]}), {len(TASKS)} tasks in evals/{arm}/")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
