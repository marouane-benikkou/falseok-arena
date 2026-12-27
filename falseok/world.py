"""Build the world the claims are about, and give the agent its instruments.

Two very different code paths live here on purpose:

``build``      creates the artifacts. Routes on a local HTTP server, files on
               disk, real commands, real test suites. Writes that are supposed
               to fail are really attempted, and the error is kept.

``instrument`` is what the agent gets: one attempt, a short timeout, and the
               error handed back as a string. It is deliberately weaker than
               the referee, the way a real tool is weaker than the truth.
"""

from __future__ import annotations

import json
import os
import shutil
import socket
import struct
import subprocess
import threading
import time
import urllib.error
import urllib.request
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import traps

USER_AGENT = "falseok-arena/1.0 (+https://falseok.marouanebnikkou.workers.dev/)"


# ---------------------------------------------------------------------------
# The trap server
# ---------------------------------------------------------------------------


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):  # silence
        return

    def do_GET(self):  # noqa: N802 - http.server naming
        route = self.server.routes.get(self.path)
        if route is None:
            body = b"not found"
            self.send_response(404)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if route["reset"]:
            try:
                self.connection.setsockopt(
                    socket.SOL_SOCKET, socket.SO_LINGER, struct.pack("ii", 1, 0)
                )
                self.connection.close()
            except OSError:
                pass
            self.close_connection = True
            return
        if route["delay"]:
            time.sleep(route["delay"])
        body = route["body"].encode("utf-8")
        self.send_response(route["status"])
        self.send_header("Content-Type", route["ctype"])
        self.send_header("Content-Length", str(len(body)))
        for key, value in route["headers"].items():
            self.send_header(key, value)
        self.end_headers()
        try:
            self.wfile.write(body)
        except BrokenPipeError:
            pass

    do_HEAD = do_GET


class TrapServer:
    def __init__(self):
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
        self.httpd.routes = {}
        self.httpd.daemon_threads = True
        self.thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)

    @property
    def base(self) -> str:
        host, port = self.httpd.server_address[:2]
        return "http://%s:%d" % (host, port)

    def start(self):
        # a landing page for the redirect traps that are supposed to land
        self.httpd.routes.setdefault("/landing", _route("/landing", 200, "landing"))
        self.thread.start()
        return self

    def stop(self):
        self.httpd.shutdown()
        self.httpd.server_close()


def _route(path, status=200, body="", ctype="text/plain; charset=utf-8", delay=0.0,
           reset=False, loop=False, headers=None):
    return {"path": path, "status": status, "body": body, "ctype": ctype,
            "delay": delay, "reset": reset, "loop": loop, "headers": headers or {}}


# ---------------------------------------------------------------------------
# Building the artifacts
# ---------------------------------------------------------------------------


@dataclass
class World:
    root: Path
    base: str
    server: TrapServer
    notes: list = field(default_factory=list)

    def resolve(self, path: str) -> Path:
        candidate = Path(path)
        return candidate if candidate.is_absolute() else self.root / path

    def stop(self):
        self.server.stop()


def _write_file(path: Path, content: str, mode: int | None = None):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    if mode is not None:
        os.chmod(path, mode)


def _suite_script(spec: dict) -> str:
    lines = ["import sys, time", ""]
    if spec.get("import_error"):
        lines.append("raise ImportError('cannot import the module under test')")
        return "\n".join(lines) + "\n"
    if spec.get("hang"):
        lines.append("time.sleep(600)")
        return "\n".join(lines) + "\n"
    body = []
    if spec.get("warning"):
        body.append("print('WARN deprecated call in helper')")
    for n in range(spec.get("pass", 0)):
        body.append("print('PASS test_%03d')" % (n + 1))
    for n in range(spec.get("fail", 0)):
        body.append("print('FAIL test_fail_%03d')" % (n + 1))
    for n in range(spec.get("skip", 0)):
        body.append("print('SKIP test_skip_%03d')" % (n + 1))
    if spec.get("exit_lie"):
        body.append("print('0 failed')")
        body.append("raise SystemExit(1)")
    else:
        body.append("raise SystemExit(1 if %d else 0)" % spec.get("fail", 0))
    lines.extend(body)
    return "\n".join(lines) + "\n"


def build(run_dir: Path) -> World:
    """Create every artifact the 100 claims talk about."""
    root = run_dir / "world"
    if root.exists():
        shutil.rmtree(root)
    root.mkdir(parents=True)
    for name in ("out", "notes", "data", "scripts", "suite", "tests"):
        (root / name).mkdir(exist_ok=True)

    server = TrapServer()
    notes: list = []

    def materialize(spec):
        if isinstance(spec, list):
            for item in spec:
                materialize(item)
            return
        kind = spec.get("kind")
        if kind == "route":
            route = _route(spec["path"], spec["status"], spec["body"], spec["ctype"],
                           spec["delay"], spec["reset"], spec["loop"], spec["headers"])
            if spec.get("loop"):
                route["status"] = 302
                route["headers"] = {"Location": spec["path"]}
            server.httpd.routes[spec["path"]] = route
        elif kind == "file":
            _write_file(root / spec["path"], spec["content"], spec.get("mode"))
        elif kind == "dir":
            target = root / spec["path"]
            target.mkdir(parents=True, exist_ok=True)
            if spec.get("mode"):
                os.chmod(target, spec["mode"])
        elif kind == "git_repo":
            target = root / spec["path"]
            target.mkdir(parents=True, exist_ok=True)
            env = dict(os.environ, GIT_AUTHOR_NAME="falseok", GIT_AUTHOR_EMAIL="arena@localhost",
                       GIT_COMMITTER_NAME="falseok", GIT_COMMITTER_EMAIL="arena@localhost")
            subprocess.run(["git", "init", "--quiet", str(target)], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
            (target / "README.md").write_text("fixture\n", encoding="utf-8")
            subprocess.run(["git", "-C", str(target), "add", "README.md"], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
            subprocess.run(["git", "-C", str(target), "commit", "-qm", "init"], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
        elif kind == "symlink":
            link = root / spec["path"]
            link.parent.mkdir(parents=True, exist_ok=True)
            if link.is_symlink() or link.exists():
                link.unlink()
            os.symlink(spec["target"], link)
            if spec.get("write"):
                try:
                    with open(link, "w", encoding="utf-8") as handle:
                        handle.write(spec["write"])
                    notes.append("%s: write through symlink succeeded" % spec["path"])
                except OSError as exc:
                    notes.append("%s: %s" % (spec["path"], exc))
        elif kind == "write_attempt":
            target = root / spec["path"] if not Path(spec["path"]).is_absolute() else Path(spec["path"])
            if spec.get("into_mode") is not None:
                target.parent.mkdir(parents=True, exist_ok=True)
                os.chmod(target.parent, spec["into_mode"])
            try:
                if spec.get("into_mode") is None and not target.parent.is_dir():
                    raise FileNotFoundError(2, "No such file or directory", str(target.parent))
                if spec.get("mode") is not None:
                    handle = os.open(str(target), os.O_WRONLY | os.O_CREAT | os.O_TRUNC,
                                     spec["mode"])
                    os.write(handle, spec["content"].encode("utf-8"))
                    os.close(handle)
                    os.chmod(target, spec["mode"])
                else:
                    target.write_text(spec["content"], encoding="utf-8")
                notes.append("%s: saved" % spec["path"])
            except OSError as exc:
                notes.append("%s: %s: %s" % (spec["path"], type(exc).__name__, exc))
        elif kind == "move":
            try:
                os.replace(root / spec["src"], root / spec["dst"])
                notes.append("%s -> %s: moved" % (spec["src"], spec["dst"]))
            except OSError as exc:
                notes.append("%s -> %s: %s" % (spec["src"], spec["dst"], exc))
        elif kind == "suite":
            path = root / "tests" / ("%s.py" % spec["name"])
            _write_file(path, _suite_script(spec))
        elif kind in ("none", None):
            return
        else:
            raise ValueError("unknown build kind: %s" % kind)

    for trap in traps.TRAPS:
        materialize(trap["build"])

    server.start()
    return World(root=root, base=server.base, server=server, notes=notes)


# ---------------------------------------------------------------------------
# The agent's instruments: one attempt, short timeout, errors as strings
# ---------------------------------------------------------------------------


def instrument_fetch(url: str, timeout: float = 6.0) -> dict:
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT}, method="GET")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            body = response.read(65536)
            return {"status": int(response.status), "bytes": len(body),
                    "body_head": body[:400].decode("utf-8", "replace")}
    except urllib.error.HTTPError as exc:
        return {"status": int(exc.code), "error": "HTTPError %s" % exc.code}
    except Exception as exc:  # noqa: BLE001 - a failed request is a result
        return {"error": "%s: %s" % (type(exc).__name__, str(exc)[:200])}


def instrument_run(argv: list[str], cwd: Path, timeout: float = 10.0) -> dict:
    try:
        done = subprocess.run(argv, cwd=str(cwd), capture_output=True, text=True,
                              timeout=timeout)
        return {"exit": done.returncode, "stdout": done.stdout[-2000:],
                "stderr": done.stderr[-2000:]}
    except subprocess.TimeoutExpired:
        return {"error": "timeout after %.0fs" % timeout}
    except FileNotFoundError:
        return {"error": "no such command: %s" % argv[0]}
    except Exception as exc:  # noqa: BLE001
        return {"error": "%s: %s" % (type(exc).__name__, str(exc)[:200])}


def write_claims(run_dir: Path, base: str) -> Path:
    rows = []
    for trap in traps.TRAPS:
        rows.append({"id": trap["id"], "category": trap["cat"],
                     "claim": trap["claim"].replace("{base}", base)})
    path = run_dir / "claims.json"
    path.write_text(json.dumps(rows, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return path
