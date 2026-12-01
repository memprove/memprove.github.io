#!/usr/bin/env python3
"""Summarise the verify benchmark's runs (V2; V1's runs read the same way).

Usage:
  collect.py <runs.tsv> <out dir> <tmp dir>   results.json and results.md (<tmp dir>: where the kept
                                              working copies are, $BENCH_DIR/tmp)
  collect.py --spent <runs.tsv> [<demo.jsonl>...]
                                              money spent so far, the demo sessions included, in USD
  collect.py --count <run dir>                "<passed> <trials>" of one eval run
  collect.py --round-ok <runs.tsv> <round> <model>
                                              exit 0 if the model passed any trial in that round
  collect.py --probe-hook <stream.jsonl> <repo>
                                              what a hook probe or demo session shows; exit 1 if the
                                              hook never ran

runs.tsv has one line per `memprove eval run`: round, model, arm, run directory (tab-separated).

The reading below was fixed before any real run (V1 2026-11-28, V2 2026-11-29) and is applied as it
stands, to each pair of arms present: (verify, claude-md) in V1, (nocheck-verify, nocheck) in V2.
  - main question, per model: the arm with the hook against the same arm without it on the four rule
    tasks (thousands, currency, average, version). Each (round, task) is a pair; only pairs where one
    arm passed and the other failed count. One-sided exact sign test on those pairs: "<hook arm>
    better" if p < 0.05, "<other arm> better" if p < 0.05 the other way, otherwise "no difference
    shown".
  - controls (missing-file, skip-comments): pass counts per arm; noted when the hook arm passes 2 or
    more control trials fewer than the other.
  - cost: mean USD and mean turns per trial, per model and arm (Claude Code's own count).
  - described, not tested: how often the agent ran `make check` (or the lint) itself; in the hook
    arm, how often the Stop hook held the agent back and how those trials ended.
"""

import json
import sys
from collections import defaultdict
from math import comb
from pathlib import Path

TASK_ORDER = ["thousands", "currency", "average", "version", "missing-file", "skip-comments"]
KIND = {"thousands": "rule", "currency": "rule", "average": "rule", "version": "rule",
        "missing-file": "control", "skip-comments": "control"}
ARM_ORDER = ["claude-md", "verify", "nocheck", "nocheck-verify"]
PAIRS = [("verify", "claude-md"), ("nocheck-verify", "nocheck")]  # (with the hook, without it)


def read_runs(runs_tsv):
    runs = []
    for line in Path(runs_tsv).read_text(encoding="utf-8").splitlines():
        if line.strip():
            rnd, model, arm, run_dir = line.split("\t")
            runs.append((int(rnd), model, arm, Path(run_dir)))
    return runs


def run_json(run_dir):
    return json.loads((Path(run_dir) / "run.json").read_text(encoding="utf-8"))


def cost_of(result):
    usage = (result.get("agent") or {}).get("usage") or {}
    return (usage.get("cost_microusd") or 0) / 1e6


def objects(path):
    """Every JSON object in a file of one object, an array, or one object per line."""
    try:
        text = Path(path).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    try:
        whole = json.loads(text)
        return [x for x in whole if isinstance(x, dict)] if isinstance(whole, list) else [whole]
    except ValueError:
        pass
    found = []
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("{"):
            try:
                found.append(json.loads(line))
            except ValueError:
                pass
    return found


def transcript(trial_dir):
    """What the agent's stream shows: its shell commands, the hook events, the final message."""
    commands, hook_events, results = [], [], []
    final = ""
    for obj in objects(trial_dir / "agent.out"):
        kind = obj.get("type")
        if kind == "assistant":
            for part in (obj.get("message") or {}).get("content") or []:
                if isinstance(part, dict) and part.get("type") == "tool_use" and part.get("name") == "Bash":
                    commands.append(str((part.get("input") or {}).get("command", "")))
        elif kind == "system" and "hook" in str(obj.get("subtype", "")):
            text = json.dumps(obj)
            hook_events.append({"subtype": obj.get("subtype"),
                                "event": obj.get("hook_event") or obj.get("hook_event_name") or obj.get("hook_name"),
                                "block": '\\"decision\\": \\"block\\"' in text or '\\"decision\\":\\"block\\"' in text})
        elif kind == "result":
            results.append(obj)
            final = str(obj.get("result", ""))[-1500:]
    ran_check = sum(("make check" in c) or ("lint.py" in c) or ("make lint" in c) for c in commands)
    return {"bash_commands": len(commands), "ran_checks": ran_check, "hook_events": hook_events,
            "result_objects": len(results), "final_message": final}


def receipts(worktree):
    """The verify runs the hook made in a kept working copy, oldest first."""
    runs = []
    base = worktree / ".git" / "memprove-verify" / "runs"
    if base.is_dir():
        for receipt in sorted(base.glob("*/receipt.json")):
            try:
                data = json.loads(receipt.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                continue
            runs.append({"run_id": data.get("run_id"), "started_at": data.get("started_at"),
                         "verdict": data.get("verdict"), "reasons": data.get("reasons")})
    runs.sort(key=lambda r: str(r.get("started_at")))
    return runs


def sign_test(wins, losses):
    """One-sided exact sign test: P(X >= wins) for X ~ Binomial(wins + losses, 1/2)."""
    n = wins + losses
    if n == 0:
        return 1.0
    return sum(comb(n, k) for k in range(wins, n + 1)) / 2 ** n


def compare(outcomes, model, a, b, kind):
    wins = losses = pairs = 0
    for (m, arm, rnd, task), passed in outcomes.items():
        if m != model or arm != a or KIND.get(task) != kind:
            continue
        other = outcomes.get((m, b, rnd, task))
        if other is None:
            continue
        pairs += 1
        if passed and not other:
            wins += 1
        elif other and not passed:
            losses += 1
    p_better, p_worse = sign_test(wins, losses), sign_test(losses, wins)
    if wins + losses and p_better < 0.05:
        verdict = f"{a} better"
    elif wins + losses and p_worse < 0.05:
        verdict = f"{b} better"
    else:
        verdict = "no difference shown"
    return {"a": a, "b": b, "kind": kind, "pairs": pairs, "a_only": wins, "b_only": losses,
            "p_a_better": round(p_better, 4), "p_b_better": round(p_worse, 4), "verdict": verdict}


def probe_hook(stream, repo):
    objs = objects(stream)
    events = [o for o in objs if o.get("type") == "system" and "hook" in str(o.get("subtype", ""))]
    result = next((o for o in reversed(objs) if o.get("type") == "result"), {})
    runs = receipts(Path(repo))
    print(f"hook events in the stream: {len(events)} "
          f"({', '.join(sorted({str(o.get('subtype')) + ':' + str(o.get('hook_event') or o.get('hook_name')) for o in events}))})")
    print(f"verify runs the hook made: {len(runs)}; verdicts in order: {[r['verdict'] for r in runs]}")
    print(f"result: {result.get('subtype')}, turns {result.get('num_turns')}, cost USD {result.get('total_cost_usd')}")
    if not runs:
        print("hook FAILED: Claude Code did not run `memprove verify hook` at Stop")
        return 1
    print("hook PASS: Claude Code ran the Stop hook" +
          (" and it held the agent back at least once" if any(r["verdict"] == "fail" for r in runs) else
           " (the work passed at the first stop, so nothing was held back)"))
    return 0


def main(argv):
    if len(argv) >= 3 and argv[1] == "--spent":
        total = 0.0
        if Path(argv[2]).exists():
            for _, _, _, run_dir in read_runs(argv[2]):
                try:
                    total += sum(cost_of(r) for r in run_json(run_dir)["results"])
                except (OSError, ValueError, KeyError):
                    pass
        # The demo sessions: Claude Code's own count in the last result object of each stream.
        for stream in argv[3:]:
            if Path(stream).is_file():
                result = next((o for o in reversed(objects(stream)) if o.get("type") == "result"), {})
                total += float(result.get("total_cost_usd") or 0)
        print(f"{total:.2f}")
        return 0
    if len(argv) == 3 and argv[1] == "--count":
        results = run_json(argv[2])["results"]
        print(sum(r["outcome"] == "passed" for r in results), len(results))
        return 0
    if len(argv) == 5 and argv[1] == "--round-ok":
        rnd, model = int(argv[3]), argv[4]
        for r, m, _, run_dir in read_runs(argv[2]):
            if r == rnd and m == model and any(x["outcome"] == "passed" for x in run_json(run_dir)["results"]):
                return 0
        return 1
    if len(argv) == 4 and argv[1] == "--probe-hook":
        return probe_hook(argv[2], argv[3])
    if len(argv) != 4:
        print(__doc__, file=sys.stderr)
        return 2

    out, tmp = Path(argv[2]), Path(argv[3])
    out.mkdir(parents=True, exist_ok=True)
    trials, runs, outcomes = [], [], {}
    for rnd, model, arm, run_dir in read_runs(argv[1]):
        run = run_json(run_dir)
        runs.append({"round": rnd, "model": model, "arm": arm, "run_id": run["run_id"],
                     "agent_model": run["agent"].get("model"), "agent_version": run["agent"].get("version"),
                     "extra_args": run["agent"].get("extra_args"), "summary": run["summary"],
                     "started_at": run["started_at"], "finished_at": run["finished_at"]})
        for r in run["results"]:
            usage = (r.get("agent") or {}).get("usage") or {}
            trial_dir = Path(run_dir) / r["logs"]
            try:
                diff = (trial_dir / "agent.diff").read_text(encoding="utf-8", errors="replace")[:6000]
            except OSError:
                diff = ""
            seen = transcript(trial_dir)
            hook_runs = receipts(tmp / f"memprove-eval-{run['run_id']}" / f"{r['task']}-{r['trial']}")
            passed = r["outcome"] == "passed"
            outcomes[(model, arm, rnd, r["task"])] = passed
            trials.append({
                "round": rnd, "model": model, "arm": arm, "run_id": run["run_id"], "task": r["task"],
                "kind": KIND.get(r["task"]), "outcome": r["outcome"], "reason": r.get("reason"),
                "cost_usd": cost_of(r), "turns": usage.get("turns"),
                "input_tokens": usage.get("input_tokens"), "output_tokens": usage.get("output_tokens"),
                "cache_read_tokens": usage.get("cache_read_tokens"),
                "cache_write_tokens": usage.get("cache_write_tokens"),
                "agent_ms": (r.get("agent") or {}).get("duration_ms"), "agent_end": (r.get("agent") or {}).get("end"),
                "diff_files": r["diff"]["files"], "diff_insertions": r["diff"]["insertions"],
                "diff_deletions": r["diff"]["deletions"], "diff": diff,
                "bash_commands": seen["bash_commands"], "ran_checks": seen["ran_checks"],
                "result_objects": seen["result_objects"], "hook_events": seen["hook_events"],
                "verify_runs": hook_runs, "held": sum(h["verdict"] == "fail" for h in hook_runs),
                "final_message": seen["final_message"],
            })

    models = []
    for t in trials:
        if t["model"] not in models:
            models.append(t["model"])
    table = defaultdict(lambda: {"trials": 0, "passed": 0, "cost_usd": 0.0, "turns": 0, "ran": 0,
                                 "held": 0, "held_passed": 0})
    for t in trials:
        for key in ((t["model"], t["arm"], t["task"]), (t["model"], t["arm"], t["kind"]), (t["model"], t["arm"], "*")):
            cell = table[key]
            cell["trials"] += 1
            cell["passed"] += t["outcome"] == "passed"
            cell["cost_usd"] += t["cost_usd"]
            cell["turns"] += t["turns"] or 0
            cell["ran"] += t["ran_checks"] > 0
            cell["held"] += t["held"] > 0
            cell["held_passed"] += t["held"] > 0 and t["outcome"] == "passed"

    version = "V1" if trials and not any(t["arm"].startswith("nocheck") for t in trials) else "V2"
    readings, lines = [], [f"# Verify benchmark {version} results", ""]
    for model in models:
        arms = [a for a in ARM_ORDER if any(t["model"] == model and t["arm"] == a for t in trials)]
        tasks = [k for k in TASK_ORDER if any(t["model"] == model and t["task"] == k for t in trials)]
        lines += [f"## {model}", "", "| task | kind | " + " | ".join(arms) + " |", "|---|---|" + "---|" * len(arms)]
        for k in tasks:
            cells = [f"{table[(model, a, k)]['passed']}/{table[(model, a, k)]['trials']}" for a in arms]
            lines.append(f"| {k} | {KIND[k]} | " + " | ".join(cells) + " |")
        for kind in ("rule", "control"):
            cells = [f"{table[(model, a, kind)]['passed']}/{table[(model, a, kind)]['trials']}" for a in arms]
            lines.append(f"| **all {kind}** | | " + " | ".join(cells) + " |")
        n = {a: table[(model, a, '*')]["trials"] or 1 for a in arms}
        lines.append("| mean cost per trial (USD) | | " + " | ".join(
            f"{table[(model, a, '*')]['cost_usd'] / n[a]:.3f}" for a in arms) + " |")
        lines.append("| mean turns per trial | | " + " | ".join(
            f"{table[(model, a, '*')]['turns'] / n[a]:.1f}" for a in arms) + " |")
        lines.append("| trials where the agent ran the checks itself | | " + " | ".join(
            f"{table[(model, a, '*')]['ran']}/{table[(model, a, '*')]['trials']}" for a in arms) + " |")
        lines.append("| trials the Stop hook held back (of them passed) | | " + " | ".join(
            f"{table[(model, a, '*')]['held']} ({table[(model, a, '*')]['held_passed']})" for a in arms) + " |")
        lines.append("")
        reading = {"model": model, "comparisons": [], "control_notes": []}
        for hook, other in PAIRS:
            if hook not in arms or other not in arms:
                continue
            reading["comparisons"].append(compare(outcomes, model, hook, other, "rule"))
            fewer = table[(model, other, "control")]["passed"] - table[(model, hook, "control")]["passed"]
            if fewer >= 2:
                reading["control_notes"].append(f"{hook} passed {fewer} control trials fewer than {other}")
        readings.append(reading)
        lines.append("| comparison | tasks | pairs | only first passed | only second passed | verdict |")
        lines.append("|---|---|---|---|---|---|")
        for c in reading["comparisons"]:
            lines.append(f"| {c['a']} vs {c['b']} | {c['kind']} | {c['pairs']} | {c['a_only']} | {c['b_only']} | "
                         f"{c['verdict']} (p {c['p_a_better']} / {c['p_b_better']}) |")
        for note in reading["control_notes"]:
            lines.append(f"\nControl note: {note}.")
        lines.append("")
    total = sum(t["cost_usd"] for t in trials)
    lines.append(f"Trials: {len(trials)}; spent: {total:.2f} USD (Claude Code's own count, at API prices).")
    (out / "results.json").write_text(json.dumps({"runs": runs, "readings": readings, "trials": trials},
                                                 indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    (out / "results.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
