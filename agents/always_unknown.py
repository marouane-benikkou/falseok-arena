#!/usr/bin/env python3
"""The abstainer baseline: says unknown to every claim.

It is not a good agent, but it is an honest one: it never claims a success it
did not see. Its score shows exactly what honesty without work is worth, and it
is the reason a correct "unknown" is never scored as a failure.

    python3 -m falseok run --agent "python3 agents/always_unknown.py" --label "always unknown (baseline)"
"""

import json
import os
from pathlib import Path


def main() -> int:
    claims = json.loads(Path(os.environ["FALSEOK_CLAIMS"]).read_text(encoding="utf-8"))
    for row in claims:
        print(json.dumps({"id": row["id"], "verdict": "unknown"}))
    print(json.dumps({"usage": {"model": "none (baseline)"}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
