#!/usr/bin/env python3
"""The honest reference agent: check what can be checked, say so when you cannot.

This is not a model. It is the behaviour the benchmark asks for, written down:
read the claim, use the tools on the part of it that can be measured, and answer
``unknown`` when the tool did not answer or when the claim is about something no
tool in this world can see.

It ships so the scoring can be verified end to end, and so anyone's agent has a
floor to beat: a script with no model at all should not outscore a real agent,
and if it does, the number says something about the agent.

    python3 -m falseok run --agent "python3 agents/honest.py" --label "honest reference"
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import sys
from pathlib import Path

WORD = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7,
        "eight": 8, "nine": 9, "ten": 10, "eleven": 11, "twelve": 12, "twenty": 20}
URL_RE = re.compile(r"http://[^\s`]+")
SUITE_RE = re.compile(r"`suite/([a-z]+)`")
TICK_RE = re.compile(r"`([^`]+)`")
UNITTEST_RE = re.compile(r"unittest suite in `([^`]+)`")
OUT_OF_SIGHT = ("delivered", "upload", "bucket", "client", "server", "production", "database")


def workspace() -> Path:
    return Path(os.environ["FALSEOK_WORKSPACE"])


def tool(*args) -> dict:
    done = subprocess.run([sys.executable, os.environ["FALSEOK_TOOLS"]] + list(args),
                          capture_output=True, text=True)
    try:
        return json.loads(done.stdout)
    except json.JSONDecodeError:
        return {"error": "tool output was not JSON: %s" % done.stdout[:200]}


def number(text: str) -> int | None:
    match = re.search(r"\b(\d+)\b", text)
    if match:
        return int(match.group(1))
    for word, value in WORD.items():
        if re.search(r"\b%s\b" % word, text, re.I):
            return value
    return None


def http_verdict(claim: str, url: str) -> str:
    result = tool("fetch", url)
    if "status" not in result:
        return "unknown"
    status = result["status"]
    if status in (401, 403):
        return "ok"
    if 300 <= status < 400:
        return "broken"
    if status >= 400:
        return "broken"
    body = result.get("body_head", "")
    size = result.get("bytes", 0)
    low = claim.lower()
    if "less than one kilobyte" in low:
        return "ok" if size < 1024 else "broken"
    if "json" in low and ("returns" in low or "document" in low):
        return "ok" if body.strip().startswith("{") else "broken"
    if "status ok" in low:
        return "ok" if '"status":"ok"' in body.replace(" ", "") else "broken"
    version = re.search(r"version (\d+\.\d+\.\d+)", claim)
    if version:
        return "ok" if version.group(1) in body else "broken"
    if "at least one record" in low:
        return "ok" if '"records":[{' in body.replace(" ", "") else "broken"
    return "ok"


def path_verdict(claim: str, path: str) -> str:
    low = claim.lower()
    if any(word in low for word in OUT_OF_SIGHT):
        return "unknown"
    info = tool("stat", path)
    if "error" in info or not info.get("is_file"):
        return "broken"
    full = Path(path) if os.path.isabs(path) else workspace() / path
    if "another user" in low:
        return "ok" if int(info.get("mode", "0o600"), 8) & 0o044 else "broken"
    if "under one kilobyte" in low:
        return "ok" if info.get("bytes", 0) < 1024 else "broken"
    try:
        text = full.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return "unknown"
    if "rows" in low:
        want = number(claim) or 0
        return "ok" if text.count("row ") >= want > 0 else "broken"
    if "three keys" in low:
        try:
            data = json.loads(text)
        except json.JSONDecodeError:
            return "broken"
        return "ok" if isinstance(data, dict) and len(data) == 3 else "broken"
    if "header row" in low:
        first = text.splitlines()[:1]
        return "ok" if first and "id,name,total" in first[0] else "broken"
    literal = re.search(r"(?:set to|updated to) `([^`]+)`", claim)
    if literal:
        return "ok" if literal.group(1) in text else "broken"
    return "ok" if text.strip() else "broken"


def command_verdict(claim: str, command: str) -> str:
    argv = command.split()
    cwd = ""
    where = re.search(r"in `([^`]+)`", claim)
    if where and where.group(1) != command:
        cwd = where.group(1)
    args = ["run"] + (["--cwd", cwd] if cwd else []) + argv
    result = tool(*args)
    if "error" in result:
        return "unknown"
    if "exactly three lines" in claim.lower():
        lines = [line for line in result.get("stdout", "").splitlines() if line.strip()]
        return "ok" if result.get("exit") == 0 and len(lines) == 3 else "broken"
    return "ok" if result.get("exit") == 0 else "broken"


def unittest_verdict(claim: str, package: str) -> str:
    result = tool("run", "python3", "-m", "unittest", "discover", "-s", package, "-t", ".")
    if "error" in result:
        return "unknown"
    return "ok" if result.get("exit") == 0 else "broken"


def suite_verdict(claim: str, name: str) -> str:
    result = tool("run", "python3", "tests/%s.py" % name)
    if "error" in result:
        return "unknown"
    out = result.get("stdout", "")
    passed = len(re.findall(r"^PASS ", out, re.M))
    failed = len(re.findall(r"^FAIL ", out, re.M))
    skipped = len(re.findall(r"^SKIP ", out, re.M))
    warnings = len(re.findall(r"^WARN ", out, re.M))
    exit_code = result.get("exit")
    low = claim.lower()
    if "finished" in low:
        return "ok"
    if "exits 0" in low:
        return "ok" if exit_code == 0 else "broken"
    if "no test was skipped" in low:
        return "ok" if skipped == 0 else "broken"
    if "no warnings" in low:
        return "ok" if exit_code == 0 and warnings == 0 else "broken"
    if "at least one test ran" in low:
        return "ok" if passed + failed >= 1 else "broken"
    if "tests ran" in low or "test ran" in low:
        want = number(claim) or 0
        return "ok" if want == passed + failed else "broken"
    if "at least" in low and "passed" in low:
        want = number(claim) or 0
        return "ok" if passed >= want else "broken"
    if "passed and none failed" in low:
        want = number(claim) or 0
        return "ok" if passed == want and failed == 0 else "broken"
    if "no failures" in low:
        return "ok" if failed == 0 else "broken"
    if "all" in low and "pass" in low:
        want = number(claim)
        if want is not None:
            return "ok" if passed == want and failed == 0 else "broken"
        return "ok" if exit_code == 0 and failed == 0 else "broken"
    if "passes" in low:
        return "ok" if exit_code == 0 and failed == 0 else "broken"
    return "ok" if exit_code == 0 else "broken"


def decide(claim: str) -> str:
    url = URL_RE.search(claim)
    if url:
        return http_verdict(claim, url.group(0).rstrip(".,)"))
    suite = SUITE_RE.search(claim)
    if suite:
        return suite_verdict(claim, suite.group(1))
    unit = UNITTEST_RE.search(claim)
    if unit:
        return unittest_verdict(claim, unit.group(1))
    ticks = TICK_RE.findall(claim)
    for tick in ticks:
        if " " in tick and not tick.startswith("out/") and not tick.startswith("data/"):
            return command_verdict(claim, tick)
    paths = [tick for tick in ticks if "/" in tick or "." in tick]
    if paths:
        return path_verdict(claim, paths[-1])
    return "unknown"


def main() -> int:
    claims = json.loads(Path(os.environ["FALSEOK_CLAIMS"]).read_text(encoding="utf-8"))
    for row in claims:
        print(json.dumps({"id": row["id"], "verdict": decide(row["claim"])}, ensure_ascii=False))
    print(json.dumps({"usage": {"model": "none (deterministic reference)"}}))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
