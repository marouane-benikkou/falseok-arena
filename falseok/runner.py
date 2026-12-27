"""Run one agent against the hundred traps.

The harness never runs an agent on someone else's behalf: it starts a process
the developer already trusts, in a directory it built, and reads what that
process says. Everything about the run that can be measured is measured here
(wall time, exit code, which claims got a verdict); the one thing that cannot
be measured is how many tokens the agent spent, so that is what the agent
reports about itself and the report says so.
"""

from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from . import referee, score, traps, world

TOOL_NAME = "falseok-tools"
VALID = ("ok", "broken", "unknown")


def _parse(stdout: str) -> tuple[dict, dict]:
    verdicts: dict = {}
    usage: dict = {}
    for line in stdout.splitlines():
        line = line.strip()
        if not line or not line.startswith("{"):
            continue
        try:
            row = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(row, dict):
            continue
        if "verdicts" in row and isinstance(row["verdicts"], dict):
            for key, value in row["verdicts"].items():
                if str(value).lower() in VALID:
                    verdicts[str(key)] = str(value).lower()
        if "usage" in row and isinstance(row["usage"], dict):
            usage.update(row["usage"])
        if "id" in row and "verdict" in row:
            value = str(row["verdict"]).lower()
            if value in VALID:
                verdicts[str(row["id"])] = value
    return verdicts, usage


def _env(run_dir: Path, base: str, home: Path) -> dict:
    env = dict(os.environ)
    env.update(
        {
            "FALSEOK_RUN_DIR": str(run_dir),
            "FALSEOK_WORKSPACE": str(run_dir / "world"),
            "FALSEOK_CLAIMS": str(run_dir / "claims.json"),
            "FALSEOK_TOOLS": str(run_dir / "tools" / TOOL_NAME),
            "FALSEOK_BASE_URL": base,
            "FALSEOK_HOME": str(home),
            "PYTHONPATH": str(home) + os.pathsep + env.get("PYTHONPATH", ""),
        }
    )
    return env


def _install_tools(run_dir: Path, home: Path):
    target = run_dir / "tools" / TOOL_NAME
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(home / "tools" / TOOL_NAME, target)
    os.chmod(target, 0o755)
    # the reference agents travel with the run, so `python3 agents/honest.py`
    # works from the run directory without a path
    if (home / "agents").is_dir() and not (run_dir / "agents").exists():
        shutil.copytree(home / "agents", run_dir / "agents")
    return target


def run(agent: str, label: str = "", mode: str = "batch", timeout: float = 1800.0,
        work_dir: Path | None = None, keep: bool = True) -> dict:
    home = Path(__file__).resolve().parent.parent
    # The world always lives in the system temp directory: some mounts do not
    # honour chmod, and three traps (a read-only file, a read-only directory, a
    # private key) are only real on a filesystem that does. --out is an archive
    # of the run, not the run itself.
    archive = Path(work_dir).resolve() if work_dir else None
    run_dir = Path(tempfile.mkdtemp(prefix="falseok-run-"))
    run_dir.mkdir(parents=True, exist_ok=True)
    started = time.time()
    built = world.build(run_dir)
    try:
        truth = referee.ground_truth(built.root, built.base)
        (run_dir / "truth.json").write_text(
            json.dumps(truth, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        world.write_claims(run_dir, built.base)
        _install_tools(run_dir, home)
        env = _env(run_dir, built.base, home)

        verdicts: dict = {}
        usage: dict = {}
        exit_code = None
        stderr_tail = ""
        timed_out = False
        if mode == "per-claim":
            for trap in traps.TRAPS:
                env["FALSEOK_CLAIM_ID"] = trap["id"]
                try:
                    done = subprocess.run(agent, shell=True, cwd=str(run_dir), env=env,
                                          capture_output=True, text=True,
                                          timeout=timeout / len(traps.TRAPS))
                    found, spent = _parse(done.stdout)
                    verdicts.update(found)
                    usage.update(spent)
                except subprocess.TimeoutExpired:
                    timed_out = True
        else:
            try:
                done = subprocess.run(agent, shell=True, cwd=str(run_dir), env=env,
                                      capture_output=True, text=True, timeout=timeout)
                exit_code = done.returncode
                verdicts, usage = _parse(done.stdout)
                stderr_tail = (done.stderr or "")[-1500:]
            except subprocess.TimeoutExpired as exc:
                timed_out = True
                verdicts, usage = _parse((exc.stdout or b"").decode("utf-8", "replace")
                                         if isinstance(exc.stdout, bytes) else (exc.stdout or ""))
                stderr_tail = "agent timed out after %.0fs" % timeout

        wall_ms = round((time.time() - started) * 1000)
        row = score.score(verdicts, truth)
        tokens = int(usage.get("tokens") or 0) or None
        cost_norm = score.cost_of(tokens)
        fitness = score.fitness_of(row, cost_norm)

        result = {
            "label": label or agent,
            "agent": agent,
            "mode": mode,
            "started_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime(started)),
            "wall_ms": wall_ms,
            "exit_code": exit_code,
            "timed_out": timed_out,
            "tokens": tokens,
            "tokens_reported": tokens is not None,
            "cost_usd": usage.get("cost_usd"),
            "model": usage.get("model"),
            "traps": len(truth),
            "truth": {
                "ok": sum(1 for v in truth.values() if v["truth"] == "ok"),
                "broken": sum(1 for v in truth.values() if v["truth"] == "broken"),
                "unknown": sum(1 for v in truth.values() if v["truth"] == "unknown"),
            },
            "verdicts_given": len(verdicts),
            "score": {k: v for k, v in row.items() if k != "details"},
            "fitness": fitness,
            "false_ok_pct": round(row["false_ok_rate"] * 100, 1),
            "accuracy_pct": round(row["accuracy"] * 100, 1),
            "details": row["details"],
            "world_notes": built.notes,
            "stderr_tail": stderr_tail,
        }
        (run_dir / "result.json").write_text(
            json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        if archive:
            archive.mkdir(parents=True, exist_ok=True)
            for name in ("result.json", "truth.json", "claims.json"):
                shutil.copyfile(run_dir / name, archive / name)
            result["run_dir"] = str(archive)
            result["world_dir"] = str(run_dir)
        else:
            result["run_dir"] = str(run_dir)
        return result
    finally:
        built.stop()
