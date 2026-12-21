#!/usr/bin/env python3
# /// script
# dependencies = ["pyyaml"]
# ///
"""Validate devices/*.md, devices/INDEX.md, and log/*.md frontmatter and cross-references."""
from __future__ import annotations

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
    r"^\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}(?::\d{2}(?:\.\d{1,9})?)?"
    r"(?:Z|[+-](?:[01]\d|2[0-3]):?[0-5]\d)?$"
)
CJK_RE = re.compile(r"[\u4e00-\u9fff]")
ANGLE_TOKEN_RE = re.compile(r"<([^<>\n]{1,80})>")
ASCII_PLACEHOLDER_RE = re.compile(r"^[A-Za-z][A-Za-z0-9_-]*(?:\s+[A-Za-z0-9_-]+)*$")

HTML_TAGS = {
    "a", "abbr", "article", "aside", "audio", "b", "bdi", "bdo", "blockquote",
    "br", "button", "canvas", "caption", "cite", "code", "col", "colgroup",
    "data", "dd", "del", "details", "dfn", "dialog", "div", "dl", "dt", "em",
    "figcaption", "figure", "footer", "form",
    "h1", "h2", "h3", "h4", "h5", "h6", "header", "hr", "i", "iframe", "img",
    "input", "ins", "kbd", "label", "li", "main", "mark", "meter", "nav", "ol",
    "option", "output", "p", "path", "picture", "pre", "progress", "q", "rp",
    "rt", "ruby", "s", "samp", "section", "select", "small", "source", "span",
    "strong", "sub", "summary", "sup", "svg", "table", "tbody", "td", "template",
    "textarea", "tfoot", "th", "thead", "time", "tr", "u", "ul", "var", "video",
    "wbr",
}

SECRET_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("private key block", re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----")),
    ("GitHub token", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9_]{20,}|github_pat_[A-Za-z0-9_]{20,})\b")),
    ("API key (sk-)", re.compile(r"\bsk-(?:proj-|ant-)?[A-Za-z0-9_-]{20,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{20,}\b")),
    ("AWS access key", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
]

KV_SECRET_RE = re.compile(
    r"(?i)(?:^|[\s,{;`])['\"]?"
    r"(password|passwd|api[_-]?key|access[_-]?token|auth[_-]?token|setup[_-]?key|auth[_-]?key|secret(?:_key)?|token)"
    r"['\"]?\s*[:=]\s*(\"[^\"]*\"|'[^']*'|`[^`]*`|(?:\$\{[A-Za-z_][A-Za-z0-9_]*\}|[^,;#}\]\r\n`])+)"
)
ENV_REF_RE = re.compile(r"^\$(?:[A-Za-z_][A-Za-z0-9_]*|\{[A-Za-z_][A-Za-z0-9_]*\})$")
SAFE_SECRET_VALUES = {
    "", "null", "~", "none", "true", "false", "redacted",
    "changeme", "placeholder", "example", "xxx", "***", "todo", "tbd", "n/a",
    "无", "待补", "略", "不写进仓库", "不写入仓库",
}
SAFE_SECRET_PREFIX_RE = re.compile(
    r"(?i)^(?:see\s+|stored\s+in\s+|from\s+|in\s+local\s+|not\s+stored\b|omitted\b|redacted(?:\s|$)|"
    r"见本机|见\s+|存放于|保存在|从维护人|由维护人|不写进仓库|不写入仓库|仅存)"
)

MD_LINK_RE = re.compile(r"\]\(([^)\s]+)(?:\s+\"[^\"]*\")?\)")
INLINE_CODE_RE = re.compile(r"`[^`\n]+`")
HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)


class _NoTimestampSafeLoader(yaml.SafeLoader):
    pass


_NoTimestampSafeLoader.yaml_implicit_resolvers = {
    k: [(tag, pat) for tag, pat in v if tag != "tag:yaml.org,2002:timestamp"]
    for k, v in yaml.SafeLoader.yaml_implicit_resolvers.items()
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
            norm = s[:-1] + "+00:00" if s.endswith("Z") else s
            if re.search(r"[+-]\d{4}$", norm):
                norm = norm[:-2] + ":" + norm[-2:]
            # Normalize fractional seconds to 6 digits for Python 3.8/3.9 fromisoformat() compatibility.
            norm = re.sub(
                r"\.(\d{1,9})",
                lambda m: "." + m.group(1)[:6].ljust(6, "0"),
                norm,
                count=1,
            )
            try:
                datetime.datetime.fromisoformat(norm)
                return True
            except ValueError:
                return False
    return False


def _fence_marker(line: str) -> tuple[str, int] | None:
    stripped = line.lstrip()
    if not stripped or stripped[0] not in ("`", "~"):
        return None
    ch = stripped[0]
    count = len(stripped) - len(stripped.lstrip(ch))
    if count < 3:
        return None
    return ch, count


def extract_app_headings(body: str) -> set[str]:
    """Return '### <name>' headings strictly inside the '## 应用' section."""
    headings: set[str] = set()
    fence: tuple[str, int] | None = None
    in_apps = False
    cleaned = HTML_COMMENT_RE.sub("", body)
    for line in cleaned.splitlines():
        marker = _fence_marker(line)
        if marker is not None:
            if fence is None:
                fence = marker
                continue
            if marker[0] == fence[0] and marker[1] >= fence[1] and not line.strip().lstrip(marker[0]):
                fence = None
                continue
        if fence is not None:
            continue
        indent = len(line) - len(line.lstrip(" "))
        candidate = line[indent:] if indent <= 3 else line
        if candidate.startswith("# ") and not candidate.startswith("## "):
            in_apps = False
            continue
        if candidate.startswith("## ") and not candidate.startswith("### "):
            in_apps = candidate[3:].strip() == "应用"
            continue
        if in_apps and candidate.startswith("### ") and not candidate.startswith("#### "):
            headings.add(candidate[4:].strip())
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
            raw_val = match.group(2).strip()
            val = raw_val.strip("'\"`").strip()
            if not val:
                continue
            if val.startswith("<") and val.endswith(">"):
                continue
            if ENV_REF_RE.match(val):
                continue
            if val.lower() in SAFE_SECRET_VALUES or set(val) <= {"*", ".", "-", "_"}:
                continue
            if SAFE_SECRET_PREFIX_RE.match(val):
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
        fm = yaml.load(parts[1], Loader=_NoTimestampSafeLoader)
    except (yaml.YAMLError, ValueError, OverflowError, AttributeError, KeyError, IndexError, TypeError) as exc:
        first_line = str(exc).splitlines()[0] if str(exc) else "invalid YAML"
        errors.append(f"{rel_path}: YAML parse error: {first_line}")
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

    dev_id_raw = fm.get("id")
    dev_id: str | None = None
    if not isinstance(dev_id_raw, str) or not dev_id_raw.strip():
        errors.append(f"{rel_path}: missing non-empty id")
    else:
        dev_id = dev_id_raw
        if check_filename_match and dev_id != path.stem:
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
        sub_maps: dict[str, dict] = {}
        for sub_key in ("overlay", "netbird", "lan", "fallback"):
            sub_val = access.get(sub_key)
            if sub_val is not None and not isinstance(sub_val, dict):
                errors.append(f"{rel_path}: access.{sub_key} must be a mapping")
                sub_maps[sub_key] = {}
            else:
                sub_maps[sub_key] = sub_val or {}
        ip = (
            sub_maps["overlay"].get("ip")
            or sub_maps["netbird"].get("ip")
            or sub_maps["lan"].get("ip")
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


def _extract_index_link_targets(index_text: str) -> set[str]:
    cleaned = HTML_COMMENT_RE.sub("", index_text)
    targets: set[str] = set()
    fence: tuple[str, int] | None = None
    for line in cleaned.splitlines():
        marker = _fence_marker(line)
        if marker is not None:
            if fence is None:
                fence = marker
                continue
            if marker[0] == fence[0] and marker[1] >= fence[1] and not line.strip().lstrip(marker[0]):
                fence = None
                continue
        if fence is not None:
            continue
        without_code = INLINE_CODE_RE.sub("", line)
        for raw_target in MD_LINK_RE.findall(without_code):
            target = raw_target.split("#", 1)[0].split("?", 1)[0].strip()
            if target.startswith("./"):
                target = target[2:]
            if target:
                targets.add(target)
    return targets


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

    linked_targets = _extract_index_link_targets(index_text)
    if not check_templates and any(
        t == "_template.md" or t.endswith("/_template.md") for t in linked_targets
    ):
        errors.append(
            "devices/INDEX.md: still references _template.md; replace with real device entries"
        )

    for dev_path in real_device_files:
        if dev_path.name not in linked_targets:
            rel = dev_path.relative_to(base).as_posix()
            errors.append(f"devices/INDEX.md: missing link target for {rel}")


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
                check_placeholders=not is_template,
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
                check_placeholders=not is_template,
            )
            log_count += 1

    return errors, device_count, log_count


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--check-templates",
        action="store_true",
        help="also validate devices/_template.md and log/_template.md (allows placeholders only in templates and INDEX.md)",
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
