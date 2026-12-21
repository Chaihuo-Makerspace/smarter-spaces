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
SSH_PROBE_SENTINEL = "__smarter_spaces_probe_nonexistent__"
SSH_COMPARE_KEYS = ("user", "port", "identityfile", "proxyjump")

POSIX_SH_FALLBACK = r"""
echo "===HOSTNAME==="; uname -n 2>/dev/null || hostname 2>/dev/null
echo "===KERNEL==="; uname -r 2>/dev/null
echo "===ARCH==="; uname -m 2>/dev/null
echo "===UPTIME==="; cat /proc/uptime 2>/dev/null
echo "===LOADAVG==="; cat /proc/loadavg 2>/dev/null
echo "===OS_RELEASE==="; cat /etc/os-release 2>/dev/null
echo "===OPENWRT_RELEASE==="; cat /etc/openwrt_release 2>/dev/null
echo "===FILESYSTEMS==="; df -h 2>/dev/null
echo "===ADDRESSES==="; ip -br addr 2>/dev/null || ifconfig 2>/dev/null
echo "===CARRIER==="
for p in /sys/class/net/*; do
  n=$(basename "$p")
  [ "$n" = "lo" ] && continue
  [ -f "$p/carrier" ] && echo "$n=$(cat "$p/carrier" 2>/dev/null)"
done
"""


def load_devices(base: pathlib.Path) -> tuple[dict[str, dict], list[str]]:
    """Load devices/*.md frontmatter, isolating YAML syntax errors per file."""
    devices: dict[str, dict] = {}
    errors: list[str] = []
    devices_dir = base / "devices"
    if not devices_dir.is_dir():
        return devices, errors

    for path in sorted(devices_dir.glob("*.md")):
        if path.name in SKIP_NAMES or path.name.startswith("_"):
            continue
        rel = path.relative_to(base).as_posix()
        text = path.read_text(encoding="utf-8")
        if not (text.startswith("---\n") or text.startswith("---\r\n")):
            errors.append(f"{rel}: missing YAML frontmatter")
            continue
        parts = text.split("---", 2)
        if len(parts) < 3:
            errors.append(f"{rel}: unclosed YAML frontmatter")
            continue
        try:
            front = yaml.safe_load(parts[1])
        except yaml.YAMLError as exc:
            first_line = str(exc).splitlines()[0] if str(exc) else "invalid YAML"
            errors.append(f"{rel}: YAML parse error: {first_line}")
            continue
        if not isinstance(front, dict) or not front.get("id"):
            errors.append(f"{rel}: frontmatter must be a mapping with non-empty id")
            continue
        devices[str(front["id"])] = front
    return devices, errors


def parse_ssh_g(output: str) -> dict[str, list[str]]:
    parsed: dict[str, list[str]] = {}
    for line in output.splitlines():
        parts = line.strip().split(None, 1)
        if len(parts) == 2:
            parsed.setdefault(parts[0].lower(), []).append(parts[1])
    return parsed


def has_custom_ssh_config(dev_id: str, runner=subprocess.run) -> bool:
    """Return True if ~/.ssh/config customizes dev_id beyond global Host * defaults."""
    try:
        res_target = runner(
            ["ssh", "-G", dev_id], capture_output=True, text=True, timeout=10
        )
        res_base = runner(
            ["ssh", "-G", SSH_PROBE_SENTINEL], capture_output=True, text=True, timeout=10
        )
    except (OSError, subprocess.TimeoutExpired):
        return False
    if res_target.returncode != 0 or not res_target.stdout:
        return False

    target_cfg = parse_ssh_g(res_target.stdout)
    hostnames = target_cfg.get("hostname") or []
    if hostnames and hostnames[0].lower() != dev_id.lower():
        return True

    if res_base.returncode != 0 or not res_base.stdout:
        return False
    base_cfg = parse_ssh_g(res_base.stdout)
    return any(target_cfg.get(key) != base_cfg.get(key) for key in SSH_COMPARE_KEYS)


def destination(
    dev_id: str,
    device_cfg: dict,
    use_lan: bool = False,
    runner=subprocess.run,
) -> str:
    """Prefer a configured SSH alias; fall back to user@overlay_ip or user@lan_ip."""
    if not use_lan and has_custom_ssh_config(dev_id, runner=runner):
        return dev_id
    access = device_cfg.get("access") or {}
    user = access.get("user")
    if use_lan:
        ip = (access.get("lan") or {}).get("ip")
    else:
        ip = (
            (access.get("overlay") or {}).get("ip")
            or (access.get("netbird") or {}).get("ip")
            or (access.get("lan") or {}).get("ip")
        )
    if not user or not ip:
        raise ValueError(f"{dev_id}: missing access.user or {'lan' if use_lan else 'overlay/lan'} ip")
    return f"{user}@{ip}"


def extract_app_ports(device_cfg: dict) -> list[int]:
    ports: set[int] = set()
    apps = device_cfg.get("apps") or {}
    if not isinstance(apps, dict):
        return []
    for cfg in apps.values():
        if not isinstance(cfg, dict):
            continue
        raw_ports = cfg.get("ports") or []
        if not isinstance(raw_ports, list):
            continue
        for item in raw_ports:
            try:
                port = int(item)
            except (TypeError, ValueError):
                continue
            if 1 <= port <= 65535:
                ports.add(port)
    return sorted(ports)


def build_ssh_cmd(target: str, remote_cmd: str, jump: str | None = None) -> list[str]:
    cmd = [
        "ssh",
        "-o", "BatchMode=yes",
        "-o", "StrictHostKeyChecking=yes",
        "-o", "ConnectTimeout=8",
        "-o", "ServerAliveInterval=5",
        "-o", "ServerAliveCountMax=2",
    ]
    if jump:
        cmd.extend(["-J", jump])
    cmd.extend([target, remote_cmd])
    return cmd


def parse_sh_fallback(stdout: str) -> dict:
    sections: dict[str, list[str]] = {}
    current = None
    for line in stdout.splitlines():
        if line.startswith("===") and line.endswith("==="):
            current = line.strip("=")
            sections[current] = []
        elif current is not None:
            sections[current].append(line)

    def text_of(key: str) -> str | None:
        val = "\n".join(sections.get(key, [])).strip()
        return val or None

    carrier: dict[str, str] = {}
    for line in sections.get("CARRIER", []):
        if "=" in line:
            iface, val = line.split("=", 1)
            carrier[iface.strip()] = val.strip()

    return {
        "observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "probe": "posix-sh-fallback",
        "note": "python3 unavailable on remote; collected minimal POSIX sh facts",
        "hostname": text_of("HOSTNAME"),
        "kernel": text_of("KERNEL"),
        "architecture": text_of("ARCH"),
        "uptime": text_of("UPTIME"),
        "loadavg": text_of("LOADAVG"),
        "os_release": text_of("OS_RELEASE"),
        "openwrt_release": text_of("OPENWRT_RELEASE"),
        "filesystems": text_of("FILESYSTEMS"),
        "addresses": text_of("ADDRESSES"),
        "ethernet_carrier": carrier,
    }


def _is_python3_missing(result: subprocess.CompletedProcess) -> bool:
    stderr_lower = (result.stderr or "").lower()
    return result.returncode == 127 or (
        "python3" in stderr_lower and ("not found" in stderr_lower or "no such file" in stderr_lower)
    )


def collect_device(
    dev_id: str,
    device_cfg: dict,
    script: str,
    output_dir: pathlib.Path,
    use_jump: bool = False,
    runner=subprocess.run,
) -> tuple[str, str]:
    record: dict = {
        "device": dev_id,
        "attempted_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "status": "collection_error",
    }
    access = device_cfg.get("access") or {}
    jump = str(((access.get("fallback") or {}).get("jump")) or "").strip() or None
    ports = extract_app_ports(device_cfg)
    remote_py_cmd = (
        f"python3 - --ports {','.join(str(p) for p in ports)}" if ports else "python3 -"
    )

    def run_probe(target: str, jump_host: str | None) -> tuple[str, str | None, subprocess.CompletedProcess]:
        cmd = build_ssh_cmd(target, remote_py_cmd, jump=jump_host)
        res = runner(cmd, input=script, capture_output=True, text=True, timeout=100)
        return target, jump_host, res

    try:
        if use_jump and jump:
            try:
                target = destination(dev_id, device_cfg, use_lan=True, runner=runner)
            except ValueError:
                target = destination(dev_id, device_cfg, use_lan=False, runner=runner)
            active_jump = jump
            record["ssh_target"] = target
            record["used_jump"] = active_jump
            _, _, result = run_probe(target, active_jump)
        else:
            target = destination(dev_id, device_cfg, use_lan=False, runner=runner)
            active_jump = None
            record["ssh_target"] = target
            try:
                _, _, result = run_probe(target, None)
            except subprocess.TimeoutExpired as exc:
                if not jump:
                    raise
                record["primary_error"] = str(exc)[:200]
                try:
                    target = destination(dev_id, device_cfg, use_lan=True, runner=runner)
                except ValueError:
                    pass
                active_jump = jump
                record["ssh_target"] = target
                record["used_jump"] = active_jump
                _, _, result = run_probe(target, active_jump)
            else:
                if (
                    result.returncode == 255
                    and "Host key verification failed" not in result.stderr
                    and jump
                ):
                    record["primary_stderr"] = result.stderr.strip()[:400]
                    try:
                        target = destination(dev_id, device_cfg, use_lan=True, runner=runner)
                    except ValueError:
                        pass
                    active_jump = jump
                    record["ssh_target"] = target
                    record["used_jump"] = active_jump
                    _, _, result = run_probe(target, active_jump)

        record["exit_code"] = result.returncode
        record["stderr"] = result.stderr.strip()[:1000]
        if result.returncode == 0:
            record["facts"] = json.loads(result.stdout)
            record["status"] = "collected"
        elif "Host key verification failed" in result.stderr:
            record["status"] = "host_key_verification_failed"
        elif _is_python3_missing(result):
            sh_cmd = build_ssh_cmd(target, "sh -s", jump=active_jump)
            sh_res = runner(
                sh_cmd, input=POSIX_SH_FALLBACK, capture_output=True, text=True, timeout=60
            )
            if sh_res.returncode == 0:
                record["facts"] = parse_sh_fallback(sh_res.stdout)
                record["status"] = "collected_fallback"
            else:
                record["status"] = "python3_missing"
                record["fallback_stderr"] = sh_res.stderr.strip()[:400]
        else:
            record["status"] = (
                "unreachable" if result.returncode == 255 else "remote_command_failed"
            )
    except (OSError, ValueError, json.JSONDecodeError, subprocess.TimeoutExpired) as exc:
        record["error"] = str(exc)[:200]

    (output_dir / f"{dev_id}.json").write_text(
        json.dumps(record, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    return dev_id, record["status"]


def main(argv: list[str] | None = None, base: pathlib.Path | None = None) -> int:
    repo_base = base or pathlib.Path(__file__).resolve().parent.parent
    devices, load_errors = load_devices(repo_base)
    for err in load_errors:
        print(err, file=sys.stderr)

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
    parser.add_argument(
        "--use-jump",
        action="store_true",
        help="connect via access.fallback.jump (-J) directly instead of trying primary first",
    )
    args = parser.parse_args(argv)

    if not devices:
        print(
            "No registered devices found in devices/. "
            "Copy devices/_template.md to devices/<node-id>.md first.",
            file=sys.stderr,
        )
        return 1

    targets = args.target or list(devices)
    script = (repo_base / "scripts" / "remote-facts.py").read_text(encoding="utf-8")
    args.output.mkdir(parents=True, exist_ok=True)

    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        results = list(
            pool.map(
                lambda dev_id: collect_device(
                    dev_id,
                    devices[dev_id],
                    script,
                    args.output,
                    use_jump=args.use_jump,
                ),
                targets,
            )
        )

    for dev_id, status in results:
        print(f"{dev_id}: {status}")
    print("facts in", args.output)
    all_ok = not load_errors and all(
        status in {"collected", "collected_fallback"} for _, status in results
    )
    return 0 if all_ok else 2


if __name__ == "__main__":
    raise SystemExit(main())
