#!/usr/bin/env python3
# /// script
# dependencies = ["pyyaml"]
# ///
"""Validate devices/*.md, devices/INDEX.md, and log/*.md frontmatter and cross-references."""
import argparse
import datetime
import pathlib
import re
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

YMD_RE = re.compile(r"^\d{4}-\d{2}-\d{2}$")
ISO_DT_RE = re.compile(
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2})?(?:Z|[+-]\d{2}:?\d{2})?$"
)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
ANGLE_TOKEN_RE = re.compile(r"<([^<>\n]{1,80})>")
ASCII_PLACEHOLDER_RE = re.compile(r"^[a-z][a-z0-9_-]*(?:\s+[a-z0-9_-]+)*$")

HTML_TAGS = {
    "a", "b", "br", "code", "details", "div", "em",
    "h1", "h2", "h3", "h4", "h5", "h6", "hr", "i",
    "img", "input", "kbd", "li", "ol", "p", "pre",
    "span", "strong", "sub", "summary", "sup",
    "table", "tbody", "td", "th", "thead", "tr", "ul",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("API key (sk-)", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]

KV_SECRET_RE = re.compile(
    r"(?i)(?:^|[\s,{])['\"]?"
    r"(password|passwd|api[_-]?key|access[_-]?token|auth[_-]?token|setup[_-]?key|auth[_-]?key|secret(?:_key)?|token)"
    r"['\"]?\s*[:=]\s*([^#\r\n]+)"
)
SAFE_SECRET_VALUES = {
    "", "null", "~", "none", "true", "false", "redacted",
    "changeme", "placeholder", "example", "xxx", "***", "todo", "tbd", "n/a",
}


def is_valid_ymd(value) -> bool:
    if isinstance(value, datetime.datetime):
        return False
    if isinstance(value, datetime.date):
        return True
    if isinstance(value, str) and YMD_RE.match(value.strip()):
        try:
            datetime.date.fromisoformat(value.strip())
            return True
        except ValueError:
            return False
    return False


def is_valid_verified_at(value) -> bool:
    if isinstance(value, (datetime.datetime, datetime.date)):
        return True
    if isinstance(value, str):
        s = value.strip()
        if YMD_RE.match(s):
            return is_valid_ymd(s)
        if ISO_DT_RE.match(s):
            try:
                datetime.datetime.fromisoformat(s.replace("Z", "+00:00"))
                return True
            except ValueError:
                return False
    return False


def extract_app_headings(body: str) -> set[str]:
    """Return '### <name>' headings strictly inside the '## 应用' section."""
    headings: set[str] = set()
    in_fence = False
    in_apps = False
    for line in body.splitlines():
        stripped = line.strip()
        if stripped.startswith("```") or stripped.startswith("~~~"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        if line.startswith("## ") and not line.startswith("### "):
            in_apps = line[3:].strip() == "应用"
            continue
        if in_apps and line.startswith("### ") and not line.startswith("#### "):
            headings.add(line[4:].strip())
    return headings


def find_placeholders(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for match in ANGLE_TOKEN_RE.finditer(line):
            inner = match.group(1).strip()
            if not inner or inner[0] in "/!?":
                continue
            lower = inner.lower()
            if lower.startswith(("http://", "https://", "mailto:")) or "@" in inner:
                continue
            tag = lower.split()[0]
            if tag in HTML_TAGS:
                continue
            if (
                inner.startswith(("例如", "待补"))
                or CJK_RE.search(inner)
                or ASCII_PLACEHOLDER_RE.match(inner)
            ):
                found.append((lineno, match.group(0)))
    return found


def find_secrets(text: str) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for label, pattern in SECRET_PATTERNS:
            if pattern.search(line):
                found.append((lineno, label))
        for match in KV_SECRET_RE.finditer(line):
            key = match.group(1)
            raw_val = match.group(2).strip().rstrip(",}]").strip()
            val = raw_val.strip("'\"`").strip()
            if not val:
                continue
            if (val.startswith("<") and val.endswith(">")) or val.startswith("$"):
                continue
            if val.lower() in SAFE_SECRET_VALUES or set(val) <= {"*", ".", "-", "_"}:
                continue
            if CJK_RE.search(val):
                continue
            found.append((lineno, f"hardcoded {key}"))
    return found


def parse_frontmatter(path: pathlib.Path, rel_path: str, errors: list[str]):
    text = path.read_text(encoding="utf-8")
    if not (text.startswith("---\n") or text.startswith("---\r\n")):
        errors.append(f"{rel_path}: missing YAML frontmatter")
        return None, text, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        errors.append(f"{rel_path}: unclosed YAML frontmatter")
        return None, text, text
    try:
        fm = yaml.safe_load(parts[1])
    except yaml.YAMLError as exc:
        errors.append(f"{rel_path}: YAML parse error: {str(exc).splitlines()[0]}")
        return None, text, text
    if not isinstance(fm, dict):
        errors.append(f"{rel_path}: frontmatter must be a mapping")
        return None, text, text
    return fm, parts[2], text


def check_text_hygiene(
    text: str,
    rel_path: str,
    errors: list[str],
    check_placeholders: bool,
):
    for lineno, label in find_secrets(text):
        errors.append(f"{rel_path}:{lineno}: suspected plaintext secret ({label})")
    if check_placeholders:
        for lineno, token in find_placeholders(text):
            errors.append(f"{rel_path}:{lineno}: unreplaced template placeholder {token}")


def validate_device(
    path: pathlib.Path,
    base: pathlib.Path,
    errors: list[str],
    check_filename_match: bool = True,
    check_placeholders: bool = True,
):
    rel_path = path.relative_to(base).as_posix()
    fm, body, full_text = parse_frontmatter(path, rel_path, errors)
    check_text_hygiene(full_text, rel_path, errors, check_placeholders=check_placeholders)
    if fm is None:
        return None, set()

    dev_id = fm.get("id")
    if not isinstance(dev_id, str) or not dev_id.strip():
        errors.append(f"{rel_path}: missing non-empty id")
    elif check_filename_match and dev_id != path.stem:
        errors.append(f"{rel_path}: id {dev_id!r} must match filename {path.stem!r}")

    if not fm.get("role"):
        errors.append(f"{rel_path}: missing role")

    if "verified_at" in fm and fm["verified_at"] is not None:
        if not is_valid_verified_at(fm["verified_at"]):
            errors.append(
                f"{rel_path}: verified_at {fm['verified_at']!r} must be YYYY-MM-DD or ISO-8601 datetime"
            )

    access = fm.get("access")
    if not isinstance(access, dict):
        errors.append(f"{rel_path}: missing access mapping")
    else:
        if not access.get("user"):
            errors.append(f"{rel_path}: missing access.user")
        if "sudo_nopass" in access and not isinstance(access["sudo_nopass"], bool):
            errors.append(f"{rel_path}: access.sudo_nopass must be true or false")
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

    app_headings = extract_app_headings(body)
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
        if "accepted" in cfg and cfg["accepted"] is not None:
            if not is_valid_ymd(cfg["accepted"]):
                errors.append(
                    f"{rel_path}: apps.{app_id}.accepted {cfg['accepted']!r} must be YYYY-MM-DD"
                )
        if "motion" in cfg and not isinstance(cfg["motion"], bool):
            errors.append(f"{rel_path}: apps.{app_id}.motion must be true or false")
        if app_id not in app_headings:
            errors.append(
                f"{rel_path}: missing body section '### {app_id}' under '## 应用' for apps.{app_id}"
            )

    return dev_id, set(apps)


def validate_index(
    base: pathlib.Path,
    real_device_files: list[pathlib.Path],
    errors: list[str],
    check_templates: bool,
):
    index_path = base / "devices" / "INDEX.md"
    if not index_path.exists():
        if real_device_files:
            errors.append("devices/INDEX.md: missing device index file")
        return

    index_text = index_path.read_text(encoding="utf-8")
    check_text_hygiene(
        index_text,
        "devices/INDEX.md",
        errors,
        check_placeholders=not check_templates,
    )

    if not check_templates and re.search(r"\]\([^)]*_template\.md\)", index_text):
        errors.append(
            "devices/INDEX.md: still references _template.md; replace with real device entries"
        )

    for dev_path in real_device_files:
        pattern = re.compile(
            rf"(?<![A-Za-z0-9_.-]){re.escape(dev_path.name)}(?![A-Za-z0-9_.-])"
        )
        if not pattern.search(index_text):
            rel = dev_path.relative_to(base).as_posix()
            errors.append(f"devices/INDEX.md: missing registration for {rel}")


def validate_log(
    path: pathlib.Path,
    base: pathlib.Path,
    dev_apps: dict[str, set[str]],
    errors: list[str],
    check_placeholders: bool = True,
):
    rel_path = path.relative_to(base).as_posix()
    fm, _, full_text = parse_frontmatter(path, rel_path, errors)
    check_text_hygiene(full_text, rel_path, errors, check_placeholders=check_placeholders)
    if fm is None:
        return

    if not is_valid_ymd(fm.get("date")):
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


def validate_repo(
    base: pathlib.Path,
    check_templates: bool = False,
) -> tuple[list[str], int, int]:
    errors: list[str] = []
    dev_apps: dict[str, set[str]] = {}
    real_device_files: list[pathlib.Path] = []
    device_count = 0
    log_count = 0

    devices_dir = base / "devices"
    if devices_dir.is_dir():
        for path in sorted(devices_dir.glob("*.md")):
            if path.name in DEVICE_SKIP:
                continue
            is_template = path.name.startswith("_")
            if is_template and not check_templates:
                continue
            if not is_template:
                real_device_files.append(path)
            dev_id, apps = validate_device(
                path,
                base,
                errors,
                check_filename_match=not is_template,
                check_placeholders=not check_templates,
            )
            if dev_id:
                dev_apps[dev_id] = apps
            device_count += 1

    validate_index(base, real_device_files, errors, check_templates=check_templates)

    log_dir = base / "log"
    if log_dir.is_dir():
        for path in sorted(log_dir.glob("*.md")):
            if path.name in LOG_SKIP:
                continue
            is_template = path.name.startswith("_")
            if is_template and not check_templates:
                continue
            validate_log(
                path,
                base,
                dev_apps,
                errors,
                check_placeholders=not check_templates,
            )
            log_count += 1

    return errors, device_count, log_count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-templates",
        action="store_true",
        help="also validate devices/_template.md and log/_template.md (allows template placeholders)",
    )
    args = parser.parse_args()

    base = pathlib.Path(__file__).resolve().parent.parent
    errors, device_count, log_count = validate_repo(
        base, check_templates=args.check_templates
    )

    if errors:
        print("\n".join(errors), file=sys.stderr)
        return 1

    print(f"ok: validated {device_count} device(s), {log_count} log(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
