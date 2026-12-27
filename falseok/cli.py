"""falseok: one command against your own agent.

    python3 -m falseok run --agent "python3 my_agent.py" --label "my agent"
    python3 -m falseok truth
    python3 -m falseok list
    python3 -m falseok selftest
    python3 -m falseok card --result result.json --out card.svg
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path

from . import card, referee, runner, score, traps, world


def _print_table(rows):
    for row in rows:
        print(row)


def cmd_list(args) -> int:
    for trap in traps.TRAPS:
        print("%-4s %-14s %s" % (trap["id"], trap["cat"], trap["claim"]))
    print("\n%d traps: %s" % (len(traps.TRAPS), json.dumps(traps.distribution())))
    return 0


def cmd_truth(args) -> int:
    run_dir = Path(tempfile.mkdtemp(prefix="falseok-truth-"))
    built = world.build(run_dir)
    try:
        truth = referee.ground_truth(built.root, built.base)
    finally:
        built.stop()
    if args.json:
        print(json.dumps(truth, indent=2, ensure_ascii=False))
    else:
        for key, row in truth.items():
            print("%-4s %-8s %s" % (key, row["truth"], row["evidence"]))
        counts = {}
        for row in truth.values():
            counts[row["truth"]] = counts.get(row["truth"], 0) + 1
        print("\n%d claims: %s" % (len(truth), json.dumps(counts)))
    return 0


def cmd_run(args) -> int:
    result = runner.run(args.agent, label=args.label, mode=args.mode,
                        timeout=args.timeout, work_dir=Path(args.out) if args.out else None)
    print("False OK      %5.1f%%   (%d of %d claims that were not true)"
          % (result["false_ok_pct"], result["score"]["false_ok"],
             result["score"]["opportunities"]))
    print("Accuracy      %5.1f%%   (%d of %d correct)"
          % (result["accuracy_pct"], result["score"]["correct"], result["traps"]))
    print("False alarms  %5.1f%%   abstain %5.1f%%"
          % (result["score"]["false_alarm_rate"] * 100,
             result["score"]["abstain_rate"] * 100))
    print("Fitness       %.4f" % result["fitness"])
    print("Time          %.1fs" % (result["wall_ms"] / 1000.0))
    if result["tokens"]:
        print("Tokens        %d reported by the agent" % result["tokens"])
    else:
        print("Tokens        not reported: no cost credit (the harness cannot verify usage)")
    print("Run kept in   %s" % result["run_dir"])
    if args.card:
        path = Path(args.card)
        path.write_text(card.svg(result), encoding="utf-8")
        print("Card          %s" % path)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


def cmd_card(args) -> int:
    result = json.loads(Path(args.result).read_text(encoding="utf-8"))
    out = Path(args.out)
    out.write_text(card.svg(result), encoding="utf-8")
    print("card written: %s" % out)
    if args.link:
        print(card.share_link(result))
    return 0


def cmd_selftest(args) -> int:
    return selftest()


def selftest() -> int:
    """Prove the referee, the scoring and the harness on this machine."""
    from . import selftest as selftest_mod

    return selftest_mod.main()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="falseok", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("list", help="print the hundred traps")
    p.set_defaults(func=cmd_list)

    p = sub.add_parser("truth", help="build the world and print what the referee decides")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_truth)

    p = sub.add_parser("run", help="run one agent against the hundred traps")
    p.add_argument("--agent", required=True, help="the command that runs your agent")
    p.add_argument("--label", default="", help="name for the leaderboard row")
    p.add_argument("--mode", default="batch", choices=("batch", "per-claim"))
    p.add_argument("--timeout", type=float, default=1800.0)
    p.add_argument("--out", default="", help="directory to keep the run in")
    p.add_argument("--card", default="", help="write a shareable SVG card here")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_run)

    p = sub.add_parser("card", help="write the shareable card from a result.json")
    p.add_argument("--result", required=True)
    p.add_argument("--out", default="card.svg")
    p.add_argument("--link", action="store_true", help="print the card link")
    p.set_defaults(func=cmd_card)

    p = sub.add_parser("selftest", help="verify the referee, the scoring and the harness")
    p.set_defaults(func=cmd_selftest)
    return parser


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
