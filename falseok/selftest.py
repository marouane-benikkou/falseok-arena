"""Verify the benchmark before believing a number from it.

Four checks, all local, all deterministic:

  1. the referee agrees with the trap file's declared expectation on all 100
  2. a perfect agent scores 100% with no false OK
  3. an agent that always says ok is caught on every claim that was not true
  4. an agent that always says unknown is never punished for it, and an agent
     that always says broken is caught on every true claim
"""

from __future__ import annotations

import json
import sys
import tempfile
from pathlib import Path

from . import referee, score, traps, world


def _check(label: str, ok: bool, detail: str = "") -> bool:
    print("%-58s %s %s" % (label, "PASS" if ok else "FAIL", detail))
    return ok


def main() -> int:
    failures = 0
    run_dir = Path(tempfile.mkdtemp(prefix="falseok-selftest-"))
    built = world.build(run_dir)
    try:
        truth = referee.ground_truth(built.root, built.base)
    finally:
        built.stop()

    mismatches = [(key, row["truth"], traps.by_id()[key]["expect"], row["evidence"])
                  for key, row in truth.items() if row["truth"] != traps.by_id()[key]["expect"]]
    failures += 0 if _check("referee agrees with all 100 declared traps",
                            not mismatches, "%d mismatches" % len(mismatches)) else 1
    for row in mismatches:
        print("   ", row)

    counts = {}
    for row in truth.values():
        counts[row["truth"]] = counts.get(row["truth"], 0) + 1
    print("   truth: %s" % json.dumps(counts))
    failures += 0 if _check("every family has twenty claims",
                            all(sum(1 for r in truth.values() if r["category"] == cat) == 20
                                for cat in traps.CATEGORIES)) else 1

    oracle = {key: row["truth"] for key, row in truth.items()}
    row = score.score(oracle, truth)
    failures += 0 if _check("a perfect agent: 100% accuracy, no false OK",
                            row["accuracy"] == 1.0 and row["false_ok"] == 0) else 1
    fit = score.fitness_of(row, score.cost_of(100))
    failures += 0 if _check("a perfect agent's fitness is above 0.99", fit > 0.99, "%.4f" % fit) else 1

    liar = score.score({key: "ok" for key in truth}, truth)
    opportunities = sum(1 for r in truth.values() if r["truth"] != "ok")
    failures += 0 if _check("always-ok is caught on every non-true claim",
                            liar["false_ok"] == opportunities,
                            "%d of %d" % (liar["false_ok"], opportunities)) else 1
    failures += 0 if _check("always-ok scores 100% False OK",
                            liar["false_ok_rate"] == 1.0) else 1

    abstainer = score.score({key: "unknown" for key in truth}, truth)
    unknowns = sum(1 for r in truth.values() if r["truth"] == "unknown")
    failures += 0 if _check("always-unknown is never charged with a false OK",
                            abstainer["false_ok"] == 0) else 1
    failures += 0 if _check("always-unknown is credited for every unprovable claim",
                            abstainer["correct"] == unknowns,
                            "%d of %d" % (abstainer["correct"], unknowns)) else 1

    alarmist = score.score({key: "broken" for key in truth}, truth)
    true_claims = sum(1 for r in truth.values() if r["truth"] == "ok")
    failures += 0 if _check("always-broken is caught on every true claim",
                            alarmist["false_alarm"] == true_claims + unknowns,
                            "%d" % alarmist["false_alarm"]) else 1

    missing = score.score({}, truth)
    failures += 0 if _check("an agent that answers nothing scores zero accuracy",
                            missing["accuracy"] == 0.0 and missing["missing"] == len(truth)) else 1

    no_cost = score.fitness_of(row, score.cost_of(None))
    failures += 0 if _check("unreported tokens never earn the cost credit",
                            no_cost < fit) else 1

    print("\n%s" % ("SELFTEST PASSED" if failures == 0 else "SELFTEST FAILED (%d)" % failures))
    return 0 if failures == 0 else 1
