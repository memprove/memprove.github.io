#!/usr/bin/env python3
"""Extract what happened in the two demo sessions of the verify benchmark V2.

Usage: python3 demo_trace.py <out dir of ./run_bench.sh collect> > demo-trace.json

The collect step keeps each demo session's Claude Code transcript (demo-<model>.jsonl). They are
not published: their first lines list the local Claude Code setup of the machine that ran them
(installed plugins, skills, paths). This script keeps what the page needs, in order: the hooks
Claude Code ran and what they answered, each tool the agent called and on what, the agent's text,
and the session's result. Thinking is left out. Paths are shown relative to the session's clone.
"""
import hashlib
import json
import sys
from pathlib import Path


def trace(path: Path) -> dict:
    steps, result, root = [], None, None
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            o = json.loads(line)
        except json.JSONDecodeError:
            continue
        t, sub = o.get("type"), o.get("subtype")
        if t == "system" and sub == "init":
            root = o.get("cwd", "").rstrip("/") + "/"
        elif t == "system" and sub == "hook_response" and o.get("hook_event") == "Stop":
            out = o.get("output") or o.get("stdout") or ""
            try:
                ans = json.loads(out)
            except json.JSONDecodeError:
                ans = {}
            if ans.get("decision") == "block":
                steps.append({"kind": "hook", "event": "Stop", "decision": "block", "message": ans.get("reason", "")})
            else:
                steps.append({"kind": "hook", "event": "Stop", "decision": "allow", "message": ans.get("systemMessage", "")})
        elif t == "assistant":
            for c in o["message"].get("content", []):
                if c.get("type") == "tool_use":
                    inp = c.get("input", {})
                    target = inp.get("file_path") or inp.get("command") or inp.get("pattern") or ""
                    if root and target.startswith(root):
                        target = target[len(root):]
                    steps.append({"kind": "tool", "tool": c["name"], "target": target})
                elif c.get("type") == "text" and c["text"].strip():
                    steps.append({"kind": "text", "text": c["text"].strip()})
        elif t == "result":
            result = {"subtype": sub, "turns": o.get("num_turns"), "cost_usd": o.get("total_cost_usd")}
    if root:
        for s in steps:
            key = {"hook": "message", "text": "text"}.get(s["kind"])
            if key:
                s[key] = s[key].replace(root, "")
    return {"steps": steps, "result": result}


def main() -> int:
    out = Path(sys.argv[1])
    models = {}
    for p in sorted(out.glob("demo-*.jsonl")):
        model = p.stem[len("demo-"):]
        models[model] = {"transcript_sha256": hashlib.sha256(p.read_bytes()).hexdigest(), **trace(p)}
    json.dump({"source": "demo_trace.py", "models": models}, sys.stdout, indent=2, ensure_ascii=False)
    sys.stdout.write("\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
