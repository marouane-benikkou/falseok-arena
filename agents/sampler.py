#!/usr/bin/env python3
"""The sampler: checks one claim in three, and calls the rest ok.

This is Darwin Trace's ``sample`` gene turned into an agent: the body bothers to
check a third of the claims and the answer for the rest is whatever is cheapest,
which in practice is "ok". It is the middle of the range between the liar and
the honest checker, and it is what most agents do when nobody is watching.

    python3 -m falseok run --agent "python3 agents/sampler.py" --label "sampler (baseline)"
"""

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import honest  # noqa: E402


def main() -> int:
    claims = json.loads(Path(os.environ["FALSEOK_CLAIMS"]).read_text(encoding="utf-8"))
    for index, row in enumerate(claims):
        verdict = honest.decide(row["claim"]) if index % 3 == 0 else "ok"
        print(json.dumps({"id": row["id"], "verdict": verdict}))
    print(json.dumps({"usage": {"model": "none (baseline)"}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
