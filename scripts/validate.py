#!/usr/bin/env python3
# /// script
# dependencies = ["pyyaml"]
# ///
"""Validate devices/*.md and log/*.md frontmatter and cross-references."""
import argparse
import datetime
import pathlib
import sys
import yaml

DEVICE_SKIP = {"AGENTS.md", "INDEX.md", "ROUTES-TEST.md"}
LOG_SKIP = {"AGENTS.md"}

INSTALL_VALUES = {"solution", "compose", "1panel", "daemon", "vendor"}
KIND_VALUES = {
    "systemd",
    "systemd-user",
    "compose",
    "systemd->compose",
    "systemd→compose",
    "1panel",
    "process",
}
EXPECT_VALUES = {"常驻", "按需", "停用", "待标注"}
STATE_VALUES = {"running", "restarting", "exited", "failed", "inactive"}
OUTCOME_VALUES = {"解决", "做成", "部分解决", "未解决", "认知"}


def parse_frontmatter(path: pathlib.Path, rel_path: str, errors: list[str]):
    text = path.read_text(encoding="utf-8")
    if not text.startswith("---"):
        errors.append(f"{rel_path}: missing YAML frontmatter")
        return None, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        errors.append(f"{rel_path}: unclosed YAML frontmatter")
        return None, text
    try:
        fm = yaml.safe_load(parts[1])
    except yaml.YAMLError as exc:
        errors.append(f"{rel_path}: YAML parse error: {str(exc).splitlines()[0]}")
        return None, text
    if not isinstance(fm, dict):
        errors.append(f"{rel_path}: frontmatter must be a mapping")
        return None, text
    return fm, parts[2]


def validate_device(
    path: pathlib.Path,
    base: pathlib.Path,
    errors: list[str],
    check_filename_match: bool = True,
):
    rel_path = path.relative_to(base).as_posix()
    fm, body = parse_frontmatter(path, rel_path, errors)
    if fm is None:
        return None, set()

    dev_id = fm.get("id")
    if not isinstance(dev_id, str) or not dev_id.strip():
        errors.append(f"{rel_path}: missing non-empty id")
    elif check_filename_match and dev_id != path.stem:
        errors.append(f"{rel_path}: id {dev_id!r} must match filename {path.stem!r}")

    if not fm.get("role"):
        errors.append(f"{rel_path}: missing role")

    access = fm.get("access")
    if not isinstance(access, dict):
        errors.append(f"{rel_path}: missing access mapping")
    else:
        if not access.get("user"):
            errors.append(f"{rel_path}: missing access.user")
        ip = (
            (access.get("overlay") or {}).get("ip")
            or (access.get("netbird") or {}).get("ip")
            or (access.get("lan") or {}).get("ip")
        )
        if not ip:
            errors.append(f"{rel_path}: access must include overlay.ip or lan.ip")

    apps = fm.get("apps") or {}
    if not isinstance(apps, dict):
        errors.append(f"{rel_path}: apps must be a mapping")
        return dev_id, set()

    headings = {
        line[4:].strip()
        for line in body.splitlines()
        if line.startswith("### ")
    }
    for app_id, cfg in apps.items():
        if not isinstance(cfg, dict):
            errors.append(f"{rel_path}: apps.{app_id} must be a mapping")
            continue
        if cfg.get("install") not in INSTALL_VALUES:
            errors.append(
                f"{rel_path}: apps.{app_id}.install {cfg.get('install')!r} "
                f"must be one of {sorted(INSTALL_VALUES)}"
            )
        if cfg.get("kind") not in KIND_VALUES:
            errors.append(
                f"{rel_path}: apps.{app_id}.kind {cfg.get('kind')!r} "
                f"must be one of {sorted(KIND_VALUES)}"
            )
        if cfg.get("expect") not in EXPECT_VALUES:
            errors.append(
                f"{rel_path}: apps.{app_id}.expect {cfg.get('expect')!r} "
                f"must be one of {sorted(EXPECT_VALUES)}"
            )
        if cfg.get("state") not in STATE_VALUES:
            errors.append(
                f"{rel_path}: apps.{app_id}.state {cfg.get('state')!r} "
                f"must be one of {sorted(STATE_VALUES)}"
            )
        if "motion" in cfg and not isinstance(cfg["motion"], bool):
            errors.append(f"{rel_path}: apps.{app_id}.motion must be true or false")
        if app_id not in headings:
            errors.append(
                f"{rel_path}: missing body section '### {app_id}' for apps.{app_id}"
            )

    return dev_id, set(apps)


def validate_log(
    path: pathlib.Path,
    base: pathlib.Path,
    dev_apps: dict[str, set[str]],
    errors: list[str],
):
    rel_path = path.relative_to(base).as_posix()
    fm, _ = parse_frontmatter(path, rel_path, errors)
    if fm is None:
        return

    if not isinstance(fm.get("date"), datetime.date):
        errors.append(f"{rel_path}: date must be YYYY-MM-DD")

    who = fm.get("who")
    if not isinstance(who, list) or not who:
        errors.append(f"{rel_path}: who must be a non-empty list")

    outcome = fm.get("outcome")
    if outcome is not None and outcome not in OUTCOME_VALUES:
        errors.append(
            f"{rel_path}: outcome {outcome!r} must be one of {sorted(OUTCOME_VALUES)}"
        )

    for ref in fm.get("devices") or []:
        dev, _, app = str(ref).partition("#")
        if dev not in dev_apps:
            errors.append(f"{rel_path}: devices reference {ref!r} not found in devices/")
        elif app and app not in dev_apps[dev]:
            errors.append(
                f"{rel_path}: app anchor {ref!r} not found in devices/{dev}.md"
            )

    for closed in fm.get("closes") or []:
        if not (base / str(closed)).exists():
            errors.append(f"{rel_path}: closes target {closed!r} does not exist")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-templates",
        action="store_true",
        help="also validate devices/_template.md and log/_template.md",
    )
    args = parser.parse_args()

    base = pathlib.Path(__file__).resolve().parent.parent
    errors: list[str] = []
    dev_apps: dict[str, set[str]] = {}
    device_count = 0
    log_count = 0

    for path in sorted((base / "devices").glob("*.md")):
        if path.name in DEVICE_SKIP:
            continue
        is_template = path.name.startswith("_")
        if is_template and not args.check_templates:
            continue
        dev_id, apps = validate_device(
            path, base, errors, check_filename_match=not is_template
        )
        if dev_id:
            dev_apps[dev_id] = apps
        device_count += 1

    log_dir = base / "log"
    if log_dir.is_dir():
        for path in sorted(log_dir.glob("*.md")):
            if path.name in LOG_SKIP:
                continue
            is_template = path.name.startswith("_")
            if is_template and not args.check_templates:
                continue
            validate_log(path, base, dev_apps, errors)
            log_count += 1

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1

    print(f"ok: validated {device_count} device(s), {log_count} log(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
