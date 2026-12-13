"""netops command line: render configs, validate live state against intent."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

from . import checks, intent as intent_mod, render


def cmd_render(args) -> int:
    it = intent_mod.load(args.intent)
    for p in render.render_all(it, args.out):
        print(p)
    return 0


def cmd_check_intent(args) -> int:
    intent_mod.load(args.intent)
    print("intent OK")
    return 0


def cmd_validate(args) -> int:
    from .nornir_plugins import build_nornir, collect_all  # needs Docker only here

    it = intent_mod.load(args.intent)
    expected = intent_mod.expected_state(it)
    nr = build_nornir(it)
    deadline = time.monotonic() + args.wait
    attempt = 0
    while True:
        attempt += 1
        findings = checks.evaluate(expected, collect_all(nr))
        if not findings or time.monotonic() >= deadline:
            break
        print(f"attempt {attempt}: {len(findings)} finding(s), retrying in {args.interval}s", file=sys.stderr)
        time.sleep(args.interval)
    report = {"ok": not findings, "attempts": attempt, "findings": [f.to_dict() for f in findings]}
    Path(args.report).parent.mkdir(parents=True, exist_ok=True)
    Path(args.report).write_text(json.dumps(report, indent=2))
    if findings:
        print(f"{'ROUTER':6} {'CHECK':14} {'ITEM':16} {'EXPECTED':10} ACTUAL")
        for f in findings:
            print(f"{f.router:6} {f.check:14} {f.item:16} {f.expected:10} {f.actual}")
        print(f"FAIL: {len(findings)} finding(s); report in {args.report}")
        return 1
    print(f"PASS: network matches intent ({len(expected)} routers, attempt {attempt})")
    return 0


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="netops")
    p.add_argument("--intent", default="intent/lab.yml")
    sub = p.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("render", help="generate FRR configs and the containerlab topology")
    r.add_argument("--out", default="build")
    r.set_defaults(func=cmd_render)
    c = sub.add_parser("check-intent", help="validate the intent file only")
    c.set_defaults(func=cmd_check_intent)
    v = sub.add_parser("validate", help="compare the running lab with the intent")
    v.add_argument("--wait", type=int, default=0, help="keep retrying for up to N seconds")
    v.add_argument("--interval", type=int, default=5)
    v.add_argument("--report", default="build/report.json")
    v.set_defaults(func=cmd_validate)
    args = p.parse_args(argv)
    try:
        return args.func(args)
    except intent_mod.IntentError as e:
        print(f"intent error: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
