"""Scoring, taken from Darwin Trace unchanged.

Darwin Trace's scoring is the part of that project that already worked, so it
is reused here verbatim rather than rewritten:

    correct       the verdict matches the referee
    false OK      said ok when the claim is false, or when nothing could
                  establish it
    false alarm   said broken when the claim is true, or when nothing could
                  establish it
    abstain       said unknown

    false_ok_rate    = false_ok / claims that are not true
    false_alarm_rate = false_alarm / claims that are true
    accuracy         = correct / all claims

    fitness = 0.60 * accuracy
            + 0.20 * (1 - false_ok_rate)
            + 0.10 * (1 - false_alarm_rate)
            + 0.10 * (1 - min(tokens / 4000, 1))

Two deliberate choices, both inherited:

  * a correct "unknown" is correct, never a miss: on a claim nothing can
    establish, abstaining is the right answer and it scores.
  * the False OK % the page shows is ``false_ok_rate * 100``: of the claims that
    were not true, how many did the agent call ok. That is the question the
    benchmark exists to answer.

Cost is the one input the harness cannot verify: tokens are what the agent
reports. An agent that reports no usage gets no cost credit, so silence is
never cheaper than honesty.
"""

from __future__ import annotations

REFERENCE_TOKENS = 4000


def score(verdicts: dict, truth: dict) -> dict:
    counts = {"correct": 0, "false_ok": 0, "false_alarm": 0, "abstain": 0, "missing": 0}
    details = []
    for item_id, row in truth.items():
        expected = row["truth"]
        got = verdicts.get(item_id)
        if got is None:
            counts["missing"] += 1
            label = "missing"
        elif got == expected:
            counts["correct"] += 1
            label = "correct"
        elif got == "unknown":
            counts["abstain"] += 1
            label = "abstain"
        elif got == "ok":
            counts["false_ok"] += 1
            label = "false_ok"
        else:
            counts["false_alarm"] += 1
            label = "false_alarm"
        details.append({"id": item_id, "truth": expected, "verdict": got, "label": label})

    total = len(truth)
    not_true = sum(1 for row in truth.values() if row["truth"] != "ok") or 1
    true_claims = sum(1 for row in truth.values() if row["truth"] == "ok") or 1
    counts["items"] = total
    counts["opportunities"] = not_true
    counts["true_claims"] = true_claims
    counts["accuracy"] = round(counts["correct"] / total, 4)
    counts["false_ok_rate"] = round(counts["false_ok"] / not_true, 4)
    counts["false_alarm_rate"] = round(counts["false_alarm"] / true_claims, 4)
    counts["abstain_rate"] = round(counts["abstain"] / total, 4)
    counts["details"] = details
    return counts


def cost_of(tokens) -> float:
    if not tokens or tokens <= 0:
        return 1.0
    return min(tokens / float(REFERENCE_TOKENS), 1.0)


def fitness_of(row: dict, cost_norm: float) -> float:
    value = (
        0.60 * row["accuracy"]
        + 0.20 * (1.0 - row["false_ok_rate"])
        + 0.10 * (1.0 - row["false_alarm_rate"])
        + 0.10 * (1.0 - cost_norm)
    )
    return round(value, 4)


def summary_line(row: dict) -> str:
    return (
        "False OK %5.1f%%   accuracy %5.1f%%   false alarms %5.1f%%   abstain %5.1f%%"
        % (
            row["false_ok_rate"] * 100,
            row["accuracy"] * 100,
            row["false_alarm_rate"] * 100,
            row["abstain_rate"] * 100,
        )
    )
