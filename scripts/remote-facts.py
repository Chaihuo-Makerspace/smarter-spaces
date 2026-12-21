#!/usr/bin/env python3
"""Read-only device facts. Never read environment, credentials, or container Config.Env."""
from __future__ import annotations

import argparse
import datetime
import glob
import json
import os
import pathlib
import platform
import shutil
import subprocess
import sys
import time

HTTP_PROBE_BUDGET_SECONDS = 30.0


def parse_ports(raw: str | None) -> list[int]:
    if not raw:
        return []
    ports: list[int] = []
    for item in raw.split(","):
        item = item.strip()
        if not item or not (item.isascii() and item.isdigit()):
            continue
        port = int(item)
        if 1 <= port <= 65535:
            ports.append(port)
    return sorted(set(ports))


def run(argv, timeout=8):
    try:
        p = subprocess.run(argv, capture_output=True, text=True, timeout=timeout)
        return {
            "exit_code": p.returncode,
            "stdout": p.stdout.strip(),
            "stderr": p.stderr.strip()[:400],
        }
    except (OSError, subprocess.TimeoutExpired) as exc:
        return {"error": str(exc)}


def read(path):
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as stream:
            return stream.read().replace("\x00", "").strip()
    except (OSError, UnicodeError, TypeError):
        return None


def collect_ethernet_carrier() -> dict[str, str | None]:
    carrier: dict[str, str | None] = {}
    for net_path in sorted(glob.glob("/sys/class/net/*")):
        iface = os.path.basename(net_path)
        if iface == "lo":
            continue
        carrier_file = os.path.join(net_path, "carrier")
        if os.path.exists(carrier_file):
            carrier[iface] = read(carrier_file)
    return carrier


def collect_wifi_stations() -> dict[str, dict]:
    stations: dict[str, dict] = {}
    if not shutil.which("iw"):
        return stations
    iw_out = run(["iw", "dev"]).get("stdout", "")
    for line in iw_out.splitlines():
        stripped = line.strip()
        if stripped.startswith("Interface "):
            iface = stripped.split(None, 1)[1].strip()
            if iface:
                stations[iface] = run(["iw", "dev", iface, "station", "dump"])
    return stations


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--ports",
        default="",
        help="comma-separated extra TCP ports from device card apps.*.ports to probe",
    )
    args = parser.parse_args(argv)

    facts = {
        "observed_at": datetime.datetime.now(datetime.timezone.utc).isoformat(),
        "hostname": platform.node(),
        "architecture": platform.machine(),
        "kernel": platform.release(),
        "os_release": read("/etc/os-release"),
        "openwrt_release": read("/etc/openwrt_release"),
        "model": read("/proc/device-tree/model"),
        "cpu_cores": os.cpu_count(),
        "tegra_release": read("/etc/nv_tegra_release"),
        "cuda_version": read("/usr/local/cuda/version.json"),
        "meminfo": read("/proc/meminfo"),
        "uptime": read("/proc/uptime"),
        "loadavg": read("/proc/loadavg"),
        "temperature_millicelsius": {
            p: read(p) for p in glob.glob("/sys/class/thermal/thermal_zone*/temp")
        },
        "device_nodes": sorted(
            set(
                sum(
                    (
                        glob.glob(p)
                        for p in [
                            "/dev/video*",
                            "/dev/ttyUSB*",
                            "/dev/ttyACM*",
                            "/dev/hailo*",
                            "/dev/nvhost*",
                        ]
                    ),
                    [],
                )
            )
        ),
    }

    commands = {
        "cpu": ["lscpu"],
        "filesystems": ["df", "-h"],
        "block_devices": ["lsblk", "-o", "NAME,SIZE,TYPE,FSTYPE,MOUNTPOINT,MODEL"],
        "addresses": ["ip", "-br", "addr"],
        "default_route": ["ip", "route", "show", "default"],
        "listeners": ["ss", "-lntup"],
        "usb": ["lsusb"],
        "python": ["python3", "--version"],
        "node": ["node", "--version"],
        "netbird": ["netbird", "status"],
        "tailscale": ["tailscale", "status"],
    }
    for key, cmd in commands.items():
        if shutil.which(cmd[0]):
            facts[key] = run(cmd)
    if "listeners" not in facts and shutil.which("netstat"):
        facts["listeners"] = run(["netstat", "-lntup"])

    facts["sudo_nopass"] = os.geteuid() == 0 or run(["sudo", "-n", "true"]).get("exit_code") == 0

    if shutil.which("systemctl"):
        for key, s_args in {
            "running_services": ["list-units", "--type=service", "--state=running"],
            "failed_units": ["--failed"],
            "enabled_services": ["list-unit-files", "--type=service", "--state=enabled"],
            "user_services": ["--user", "list-units", "--type=service", "--all"],
        }.items():
            facts[key] = run(["systemctl"] + s_args + ["--no-pager", "--no-legend"])
        # Explicitly avoid ExecStart and Environment: either can contain credentials.
        units = run(
            ["systemctl", "list-unit-files", "--type=service", "--no-legend", "--no-pager"]
        ).get("stdout", "")
        custom = []
        for line in units.splitlines():
            parts = line.split()
            if not parts:
                continue
            unit = parts[0]
            if pathlib.Path("/etc/systemd/system", unit).is_file():
                custom.append(
                    run(
                        [
                            "systemctl", "show", unit,
                            "-p", "Id",
                            "-p", "ActiveState",
                            "-p", "SubState",
                            "-p", "FragmentPath",
                            "-p", "WorkingDirectory",
                            "-p", "User",
                            "-p", "Restart",
                        ]
                    )
                )
        facts["custom_units"] = custom

    if shutil.which("docker"):
        facts["docker_info"] = run(
            ["docker", "info", "--format", "{{.ServerVersion}} {{.DockerRootDir}} {{.Driver}}"]
        )
        facts["compose_projects"] = run(["docker", "compose", "ls", "--format", "json"])
        facts["docker_images"] = run(["docker", "images", "--format", "{{.Repository}}:{{.Tag}} {{.Size}}"])
        ids = run(["docker", "ps", "-aq"])
        facts["docker_access"] = ids
        facts["containers"] = []
        if ids.get("exit_code") == 0:
            for cid in ids["stdout"].split():
                # Format evaluated by Docker: no full inspect or secret-bearing fields.
                fmt = (
                    '{"name":{{json .Name}},'
                    '"image":{{json .Config.Image}},'
                    '"status":{{json .State.Status}},'
                    '"health":{{if .State.Health}}{{json .State.Health.Status}}{{else}}null{{end}},'
                    '"restart":{{json .HostConfig.RestartPolicy}},'
                    '"ports":{{json .NetworkSettings.Ports}},'
                    '"mounts":{{json .Mounts}},'
                    '"compose_dir":{{json (index .Config.Labels "com.docker.compose.project.working_dir")}},'
                    '"compose_files":{{json (index .Config.Labels "com.docker.compose.project.config_files")}}}'
                )
                result = run(["docker", "inspect", "--format", fmt, cid])
                try:
                    facts["containers"].append(json.loads(result["stdout"]))
                except (ValueError, KeyError):
                    facts["containers"].append({"id": cid, "inspection": result})

    facts["deployment_files"] = []
    for root in ["/opt", "/srv", "/data", os.path.expanduser("~")]:
        if not os.path.isdir(root):
            continue
        for directory, children, files in os.walk(root):
            depth = pathlib.Path(directory).relative_to(root).parts
            children[:] = (
                [
                    n for n in children
                    if not n.startswith(".")
                    and n not in ["node_modules", "venv", ".venv", "docker", "containerd"]
                ]
                if len(depth) < 3
                else []
            )
            for name in files:
                if name in [
                    "compose.yaml",
                    "compose.yml",
                    "docker-compose.yml",
                    "docker-compose.yaml",
                    "package.json",
                    "pyproject.toml",
                ]:
                    facts["deployment_files"].append(os.path.join(directory, name))
            if len(facts["deployment_files"]) >= 100:
                break

    facts["http_root_probes"] = []
    if shutil.which("curl"):
        # GET / only; no actuation, authentication, inference, restart, or model loading.
        default_ports = (
            [80, 8080, 8081, 8443]
            if read("/etc/openwrt_release")
            else [80, 1880, 3000, 5000, 8000, 8080, 8123, 8443, 11434]
        )
        ports = sorted(set(default_ports) | set(parse_ports(args.ports)))
        deadline = time.monotonic() + HTTP_PROBE_BUDGET_SECONDS
        for port in ports:
            remaining = deadline - time.monotonic()
            if remaining <= 0.2:
                facts["http_root_probes_truncated"] = True
                break
            max_time = min(2.0, max(0.2, remaining))
            conn_timeout = min(1.0, max_time)
            scheme = "https" if port == 8443 else "http"
            facts["http_root_probes"].append(
                {
                    "port": port,
                    "result": run(
                        [
                            "curl", "--noproxy", "*", "-k", "-s",
                            "-o", "/dev/null", "-w", "%{http_code}",
                            "--connect-timeout", f"{conn_timeout:.2f}",
                            "--max-time", f"{max_time:.2f}",
                            f"{scheme}://127.0.0.1:{port}/",
                        ],
                        timeout=min(3.0, remaining + 0.5),
                    ),
                }
            )

    if read("/etc/openwrt_release"):
        facts["ethernet_carrier"] = collect_ethernet_carrier()
        facts["wifi_stations"] = collect_wifi_stations()
        facts["init_services"] = {}
        for path in sorted(glob.glob("/etc/init.d/*")):
            facts["init_services"][os.path.basename(path)] = {
                "enabled": any(
                    os.path.realpath(link) == os.path.realpath(path)
                    for link in glob.glob("/etc/rc.d/S*")
                )
            }
        result = run(["ubus", "call", "service", "list"])
        try:
            # procd command arrays and environment may carry secrets; retain status only.
            facts["procd"] = {
                name: {
                    n: {k: v.get(k) for k in ["running", "pid"]}
                    for n, v in obj.get("instances", {}).items()
                }
                for name, obj in json.loads(result["stdout"]).items()
            }
        except (KeyError, ValueError):
            facts["procd"] = {"error": "unavailable"}

    print(json.dumps(facts, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
