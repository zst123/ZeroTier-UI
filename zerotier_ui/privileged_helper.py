"""Long-lived root helper executed once via pkexec (or directly when already root).

Communicates over stdin/stdout using newline-delimited JSON so the GUI never runs
as root and privileged actions never spawn separate pkexec instances.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys

ALLOWED_TOOLS = (
    "zerotier-cli",
    "zerotier-one",
    "ip",
    "systemctl",
    "usermod",
    "chgrp",
    "chmod",
)


def resolve_tools() -> dict[str, str]:
    resolved: dict[str, str] = {}
    for name in ALLOWED_TOOLS:
        path = shutil.which(name)
        if path:
            resolved[name] = path
    return resolved


def execute_request(req: dict, tools: dict[str, str]) -> dict:
    req_id = req.get("id")
    if req.get("op") == "ping":
        return {"id": req_id, "rc": 0, "stdout": "", "stderr": "", "pong": True}

    argv = req.get("argv")
    if not isinstance(argv, list) or not argv or not all(isinstance(a, str) for a in argv):
        return {"id": req_id, "rc": 2, "stdout": "", "stderr": "Invalid command arguments."}

    tool = argv[0]
    if tool not in tools:
        return {"id": req_id, "rc": 2, "stdout": "", "stderr": f"Command is not allowed: {tool}"}

    timeout = req.get("timeout", 30)
    try:
        timeout = max(1, min(int(timeout), 120))
    except (TypeError, ValueError):
        timeout = 30

    full_argv = [tools[tool], *argv[1:]]
    try:
        proc = subprocess.run(
            full_argv,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return {"id": req_id, "rc": proc.returncode, "stdout": proc.stdout, "stderr": proc.stderr}
    except subprocess.TimeoutExpired:
        return {"id": req_id, "rc": 124, "stdout": "", "stderr": f"Command timed out: {tool}"}
    except Exception as exc:
        return {"id": req_id, "rc": 1, "stdout": "", "stderr": str(exc)}


def main() -> int:
    tools = resolve_tools()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        if not isinstance(req, dict) or req.get("op") == "shutdown":
            break
        resp = execute_request(req, tools)
        sys.stdout.write(json.dumps(resp) + "\n")
        sys.stdout.flush()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
