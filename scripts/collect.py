#!/usr/bin/env python3
# /// script
# dependencies = ["pyyaml"]
# ///
"""Read-only fact collection for devices registered in devices/*.md.

Writes raw per-device JSON to a temporary directory outside the repo;
use it to update devices/<id>.md, then discard it.
"""
import argparse
import concurrent.futures
import datetime
import json
import pathlib
import subprocess
import sys
import tempfile
import yaml

SKIP_NAMES = {"AGENTS.md", "INDEX.md", "ROUTES-TEST.md"}

base = pathlib.Path(__file__).resolve().parent.parent
devices = {}
for path in sorted((base / "devices").glob("*.md")):
    if path.name in SKIP_NAMES or path.name.startswith("_"):
        continue
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        continue
    front = yaml.safe_load(text.split("---", 2)[1])
    if isinstance(front, dict) and front.get("id"):
        devices[front["id"]] = front

today = datetime.date.today().isoformat()
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument(
    "--output",
    type=pathlib.Path,
    default=pathlib.Path(tempfile.gettempdir()) / f"smarter-spaces-facts-{today}",
    help="directory for temporary JSON output (outside git repo)",
)
parser.add_argument(
    "--target",
    action="append",
    choices=list(devices) or None,
    help="device id (repeatable); defaults to all registered devices",
)
args = parser.parse_args()

if not devices:
    print(
        "No registered devices found in devices/. "
        "Copy devices/_template.md to devices/<node-id>.md first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

targets = args.target or list(devices)
script = (base / "scripts" / "remote-facts.py").read_text(encoding="utf-8")
args.output.mkdir(parents=True, exist_ok=True)


def destination(dev_id: str) -> str:
    """Prefer a configured SSH alias; fall back to user@overlay_ip or user@lan_ip."""
    resolved = subprocess.run(
        ["ssh", "-G", dev_id], capture_output=True, text=True, timeout=10
    ).stdout
    if f"hostname {dev_id.lower()}\n" not in resolved:
        return dev_id
    access = devices[dev_id].get("access") or {}
    user = access.get("user")
    ip = (
        (access.get("overlay") or {}).get("ip")
        or (access.get("netbird") or {}).get("ip")
        or (access.get("lan") or {}).get("ip")
    )
    if not user or not ip:
        raise ValueError(f"{dev_id}: missing access.user or overlay/lan ip")
    return f"{user}@{ip}"


def collect(dev_id: str) -> tuple[str, str]:
    record = {
        "device": dev_id,
        "attempted_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "status": "collection_error",
    }
    try:
        target = record["ssh_target"] = destination(dev_id)
        result = subprocess.run(
            [
                "ssh",
                "-o", "BatchMode=yes",
                "-o", "StrictHostKeyChecking=yes",
                "-o", "ConnectTimeout=8",
                "-o", "ServerAliveInterval=5",
                "-o", "ServerAliveCountMax=2",
                target,
                "python3 -",
            ],
            input=script,
            capture_output=True,
            text=True,
            timeout=100,
        )
        record["exit_code"] = result.returncode
        record["stderr"] = result.stderr.strip()[:1000]
        if result.returncode == 0:
            record["facts"] = json.loads(result.stdout)
            record["status"] = "collected"
        elif "Host key verification failed" in result.stderr:
            record["status"] = "host_key_verification_failed"
        else:
            record["status"] = (
                "unreachable" if result.returncode == 255 else "remote_command_failed"
            )
    except (OSError, ValueError, subprocess.TimeoutExpired) as exc:
        record["error"] = str(exc)[:200]
    (args.output / f"{dev_id}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return dev_id, record["status"]


with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
    results = list(pool.map(collect, targets))
for dev_id, status in results:
    print(f"{dev_id}: {status}")
print("facts in", args.output)
raise SystemExit(0 if all(s == "collected" for _, s in results) else 2)
