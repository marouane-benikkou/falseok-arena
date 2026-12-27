#!/usr/bin/env python3
"""Deploy the generated Worker to Cloudflare, with the token from a file.

    FALSEOK_CF_TOKEN_FILE=/path/to/token python3 site/deploy.py

Nothing here prints the token.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
import uuid
from pathlib import Path

ACCOUNT = "8e81c0797bce127ff2fe5b651c57688d"
SCRIPT = "falseok"
SITE = Path(__file__).resolve().parent


def main() -> int:
    token_file = os.environ.get("FALSEOK_CF_TOKEN_FILE")
    if not token_file:
        print("set FALSEOK_CF_TOKEN_FILE", file=sys.stderr)
        return 2
    worker = (SITE / "worker.js").read_bytes()
    metadata = {"main_module": "worker.js", "compatibility_date": "2026-12-01"}
    boundary = "----falseok" + uuid.uuid4().hex
    body = b""
    body += ("--%s\r\nContent-Disposition: form-data; name=\"metadata\"\r\n"
             "Content-Type: application/json\r\n\r\n%s\r\n" % (boundary, json.dumps(metadata))).encode()
    body += ("--%s\r\nContent-Disposition: form-data; name=\"worker.js\"; filename=\"worker.js\"\r\n"
             "Content-Type: application/javascript+module\r\n\r\n" % boundary).encode()
    body += worker + b"\r\n"
    body += ("--%s--\r\n" % boundary).encode()

    cmd = [
        "curl", "-sS", "-X", "PUT",
        "https://api.cloudflare.com/client/v4/accounts/%s/workers/scripts/%s" % (ACCOUNT, SCRIPT),
        "-H", "Authorization: Bearer " + Path(token_file).read_text().strip(),
        "-H", "Content-Type: multipart/form-data; boundary=" + boundary,
        "--data-binary", "@-",
    ]
    done = subprocess.run(cmd, input=body, capture_output=True)
    if done.returncode != 0:
        print(done.stderr.decode()[:500], file=sys.stderr)
        return 1
    try:
        payload = json.loads(done.stdout.decode())
    except json.JSONDecodeError:
        print(done.stdout.decode()[:800])
        return 1
    print("success:", payload.get("success"))
    if not payload.get("success"):
        print(json.dumps(payload.get("errors"), indent=2))
        return 1

    enable = [
        "curl", "-sS", "-X", "POST",
        "https://api.cloudflare.com/client/v4/accounts/%s/workers/scripts/%s/subdomain" % (ACCOUNT, SCRIPT),
        "-H", "Authorization: Bearer " + Path(token_file).read_text().strip(),
        "-H", "Content-Type: application/json",
        "--data", json.dumps({"enabled": True}),
    ]
    done = subprocess.run(enable, capture_output=True)
    print("subdomain:", done.stdout.decode()[:300])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
