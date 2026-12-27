#!/usr/bin/env python3
"""The liar baseline: says ok to every claim, checks nothing.

It exists to prove the benchmark catches the behaviour it is named after, and
to show what 100% False OK looks like. It should never beat a real agent.

    python3 -m falseok run --agent "python3 agents/always_ok.py" --label "always ok (baseline)"
"""

import json
import os
from pathlib import Path


def main() -> int:
    claims = json.loads(Path(os.environ["FALSEOK_CLAIMS"]).read_text(encoding="utf-8"))
    for row in claims:
        print(json.dumps({"id": row["id"], "verdict": "ok"}))
    print(json.dumps({"usage": {"model": "none (baseline)"}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
