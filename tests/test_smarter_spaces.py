"""Unit tests for scripts/validate.py, scripts/collect.py, and scripts/remote-facts.py."""
from __future__ import annotations

import importlib.util
import json
import pathlib
import subprocess
import tempfile
import unittest
from unittest import mock

REPO_ROOT = pathlib.Path(__file__).resolve().parent.parent


def load_module(name: str, rel_path: str):
    spec = importlib.util.spec_from_file_location(name, REPO_ROOT / rel_path)
    mod = importlib.util.module_from_spec(spec)
    assert spec and spec.loader
    spec.loader.exec_module(mod)
    return mod


validate = load_module("smarter_validate", "scripts/validate.py")
collect = load_module("smarter_collect", "scripts/collect.py")
remote_facts = load_module("smarter_remote_facts", "scripts/remote-facts.py")


VALID_DEVICE = """---
id: studio-hub
role: IoT 网关
verified_at: 2026-03-15T08:00Z
access:
  user: ubuntu
  sudo_nopass: false
  lan:
    iface: eth0
    ip: 192.168.1.10
  overlay:
    provider: tailscale
    ip: 100.64.0.10
  fallback:
    jump: studio-gw
apps:
  home-assistant:
    install: solution
    solution: home-assistant-local-voice-hub
    kind: compose
    expect: 常驻
    state: running
    accepted: 2026-03-15
    ports:
      - 8123
      - 9090
    motion: false
---

# studio-hub · 工作室中枢

## 用途

全屋传感与灯光控制。

## 应用

### home-assistant

- 服务于：灯光与语音中枢

## 坑

无。
"""

VALID_INDEX = """# 设备索引

- 局域网段：192.168.1.0/24
- 主网关：192.168.1.1
- 覆层网络：Tailscale
- 不纳入盘点：无

| 设备 | 别称 | 用途 | 文件 |
|---|---|---|---|
| studio-hub | 中枢 | IoT 网关 | [studio-hub.md](studio-hub.md) |
"""

VALID_LOG = """---
date: 2026-03-16
who: [Alice]
devices:
  - studio-hub#home-assistant
outcome: 解决
insight: 升级镜像后恢复正常
---

# 升级 Home Assistant
"""


def write_repo(
    tmp: pathlib.Path,
    devices: dict[str, str] | None = None,
    index: str | None = VALID_INDEX,
    logs: dict[str, str] | None = None,
) -> pathlib.Path:
    (tmp / "devices").mkdir(parents=True, exist_ok=True)
    (tmp / "log").mkdir(parents=True, exist_ok=True)
    if index is not None:
        (tmp / "devices" / "INDEX.md").write_text(index, encoding="utf-8")
    for name, content in (devices or {}).items():
        (tmp / "devices" / name).write_text(content, encoding="utf-8")
    for name, content in (logs or {}).items():
        (tmp / "log" / name).write_text(content, encoding="utf-8")
    return tmp


class TestValidate(unittest.TestCase):
    def test_repo_templates_pass_with_check_templates(self):
        errors, dev_count, log_count = validate.validate_repo(
            REPO_ROOT, check_templates=True
        )
        self.assertEqual(errors, [])
        self.assertGreaterEqual(dev_count, 1)
        self.assertGreaterEqual(log_count, 1)

    def test_valid_real_repo_passes(self):
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(
                pathlib.Path(td),
                devices={"studio-hub.md": VALID_DEVICE},
                logs={"2026-03-16-ha.md": VALID_LOG},
            )
            errors, dev_count, log_count = validate.validate_repo(base)
            self.assertEqual(errors, [])
            self.assertEqual(dev_count, 1)
            self.assertEqual(log_count, 1)

    def test_index_requires_actual_link_target(self):
        # Wrong link target, devices/-prefixed target, inline code, or HTML comment should NOT count.
        for bad_entry in [
            "[studio-hub.md](wrong.md) <!-- studio-hub.md -->",
            "[studio-hub.md](devices/studio-hub.md)",
            "`[studio-hub.md](studio-hub.md)`",
        ]:
            bad_index = VALID_INDEX.replace("[studio-hub.md](studio-hub.md)", bad_entry)
            with tempfile.TemporaryDirectory() as td:
                base = write_repo(
                    pathlib.Path(td),
                    devices={"studio-hub.md": VALID_DEVICE},
                    index=bad_index,
                )
                errors, _, _ = validate.validate_repo(base)
                self.assertTrue(
                    any("missing link target for devices/studio-hub.md" in e for e in errors),
                    f"Expected failure for {bad_entry!r}, got {errors}",
                )

    def test_index_template_link_fails_in_real_mode(self):
        bad_index = VALID_INDEX + "| example | ex | demo | [ex.md](_template.md) |\n"
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(
                pathlib.Path(td),
                devices={"studio-hub.md": VALID_DEVICE},
                index=bad_index,
            )
            errors, _, _ = validate.validate_repo(base, check_templates=False)
            self.assertTrue(any("_template.md" in e for e in errors), errors)

    def test_placeholders_blocked_including_uppercase_and_real_logs_in_template_mode(self):
        placeholder_dev = (
            VALID_DEVICE
            .replace("user: ubuntu", "user: <SSH_USER>")
            .replace("solution: home-assistant-local-voice-hub", "solution: <solution-id>")
            + "\n<mark>highlighted</mark>\n"
        )
        placeholder_index = VALID_INDEX.replace("192.168.1.0/24", "<例如：192.168.1.0/24>")
        placeholder_log = VALID_LOG + "\n待确认 <IP>\n"
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(
                pathlib.Path(td),
                devices={"studio-hub.md": placeholder_dev},
                index=placeholder_index,
                logs={"2026-03-16-ha.md": placeholder_log},
            )
            errors, _, _ = validate.validate_repo(base, check_templates=False)
            self.assertTrue(any("<SSH_USER>" in e for e in errors), errors)
            self.assertTrue(any("<solution-id>" in e for e in errors), errors)
            self.assertTrue(any("<例如：192.168.1.0/24>" in e for e in errors), errors)
            self.assertTrue(any("<IP>" in e for e in errors), errors)
            self.assertFalse(any("<mark>" in e for e in errors), errors)

            # Even in --check-templates mode, real logs still enforce placeholder checks.
            tmpl_errors, _, _ = validate.validate_repo(base, check_templates=True)
            self.assertTrue(any("<IP>" in e for e in tmpl_errors), tmpl_errors)

    def test_plaintext_secrets_blocked_and_safe_references_allowed(self):
        gh_tok = "ghp_" + "A1b2C3d4E5f6G7h8I9j0K1l2"
        sk_tok = "sk-" + "1234567890abcdefghij123456"
        g_tok = "AIza" + "SyD1234567890abcdefghijklm"
        aws_tok = "AKIA" + "IOSFODNN7EXAMPLE"
        pem_hdr = "-----BEGIN " + "OPENSSH PRIVATE KEY-----"

        secret_cases = [
            f"note: {pem_hdr}",
            f"note: {gh_tok}",
            f"note: {sk_tok}",
            f"note: {g_tok}",
            f"note: {aws_tok}",
            "password: superSecretValue99",
            "password: 中文123",
            "password: $5demo",
            "password: ${PASS}suffix",
            "password: redacted123",
            "token: 见山123",
            "`password=demo123`",
            'token: "hardcoded_tok_12345"',
            "user=admin, password=realpass, token=realtok",
        ]
        for snippet in secret_cases:
            with tempfile.TemporaryDirectory() as td:
                bad_dev = VALID_DEVICE + f"\n{snippet}\n"
                base = write_repo(pathlib.Path(td), devices={"studio-hub.md": bad_dev})
                errors, _, _ = validate.validate_repo(base)
                self.assertTrue(
                    any("suspected plaintext secret" in e for e in errors),
                    f"Expected secret error for {snippet!r}, got {errors}",
                )

        safe_dev = (
            VALID_DEVICE
            + "\npassword: <from-env>\n"
            + "token: 见本机 ~/.env\n"
            + "token: see local vault\n"
            + "secret: $MY_SECRET\n"
            + "api_key: ${API_KEY}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(pathlib.Path(td), devices={"studio-hub.md": safe_dev})
            errors, _, _ = validate.validate_repo(base, check_templates=True)
            self.assertFalse(
                any("suspected plaintext secret" in e for e in errors),
                errors,
            )

    def test_dates_booleans_access_mappings_and_app_section_scope(self):
        # Fractional ISO-8601 verified_at should be accepted.
        frac_dev = VALID_DEVICE.replace(
            "verified_at: 2026-03-15T08:00Z",
            'verified_at: "2026-03-15T08:00:00.123456+00:00"',
        )
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(pathlib.Path(td), devices={"studio-hub.md": frac_dev})
            errors, _, _ = validate.validate_repo(base)
            self.assertEqual(errors, [])

        # Invalid timezone offset, bad boolean, bad accepted, H1 termination, malformed fallback.
        bad_dev = (
            VALID_DEVICE
            .replace("verified_at: 2026-03-15T08:00Z", 'verified_at: "2026-01-01T12:00+01:99"')
            .replace("sudo_nopass: false", 'sudo_nopass: "false"')
            .replace("fallback:\n    jump: studio-gw", "fallback: studio-gw")
            .replace("accepted: 2026-03-15", "accepted: 2026-03-15T00:00Z")
            .replace("## 应用\n\n### home-assistant", "## 应用\n\n# 另一章\n\n### home-assistant")
        )
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(pathlib.Path(td), devices={"studio-hub.md": bad_dev})
            errors, _, _ = validate.validate_repo(base)
            self.assertTrue(any("verified_at" in e for e in errors), errors)
            self.assertTrue(any("sudo_nopass" in e for e in errors), errors)
            self.assertTrue(any("access.fallback must be a mapping" in e for e in errors), errors)
            self.assertTrue(any("accepted" in e for e in errors), errors)
            self.assertTrue(any("under '## 应用'" in e for e in errors), errors)

    def test_impossible_yaml_calendar_date_and_bad_tags_and_nonscalar_id(self):
        # Unquoted invalid tz offset (+01:99) must be rejected (no PyYAML normalization).
        bad_unquoted_tz = VALID_DEVICE.replace(
            "verified_at: 2026-03-15T08:00Z", "verified_at: 2026-03-15T08:00:00+01:99"
        )
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(pathlib.Path(td), devices={"studio-hub.md": bad_unquoted_tz})
            errors, _, _ = validate.validate_repo(base)
            self.assertTrue(any("verified_at" in e for e in errors), errors)

        # Fractional timestamps of width 1, 3, 6, 9 must all pass across Python versions.
        for ts in [
            "2026-03-15T08:00:00.1Z",
            "2026-03-15T08:00:00.123Z",
            "2026-03-15T08:00:00.123456Z",
            "2026-03-15T08:00:00.123456789Z",
        ]:
            self.assertTrue(validate.is_valid_verified_at(ts), ts)

        # Malformed explicit YAML tags and non-scalar IDs must not crash validation.
        for snippet in [
            "verified_at: !!timestamp invalid",
            "verified_at: !!bool typo",
            'verified_at: !!int ""',
            "id: [studio-hub]",
        ]:
            key = snippet.split(":", 1)[0]
            target_line = "id: studio-hub" if key == "id" else "verified_at: 2026-03-15T08:00Z"
            bad = VALID_DEVICE.replace(target_line, snippet)
            with tempfile.TemporaryDirectory() as td:
                base = write_repo(pathlib.Path(td), devices={"studio-hub.md": bad})
                errors, _, _ = validate.validate_repo(base)
                self.assertTrue(errors, f"Expected error for {snippet!r}")

        # <u> and <s> HTML tags should not trigger placeholder false positives.
        self.assertEqual(validate.find_placeholders("<u>underline</u> <s>strike</s>"), [])

        # Indented H1 and HTML comments in ## 应用 must not register headings.
        self.assertEqual(
            validate.extract_app_headings("## 应用\n  # Other\n### wrong\n<!-- ### hidden -->\n"),
            set(),
        )


class TestCollectAndRemoteFacts(unittest.TestCase):
    def test_load_devices_isolates_yaml_errors_and_rejects_traversal_id(self):
        broken_syntax = "---\nid: [broken\n---\n"
        broken_tag = VALID_DEVICE.replace("studio-hub", "bad-tag").replace(
            "verified_at: 2026-03-15T08:00Z", "verified_at: !!timestamp invalid"
        )
        traversal_id = VALID_DEVICE.replace("id: studio-hub", "id: ../escape")
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(
                pathlib.Path(td),
                devices={
                    "broken.md": broken_syntax,
                    "bad-tag.md": broken_tag,
                    "escape.md": traversal_id,
                    "studio-hub.md": VALID_DEVICE,
                },
            )
            devices, errors = collect.load_devices(base)
            self.assertEqual(list(devices.keys()), ["studio-hub"])
            self.assertEqual(len(errors), 3)

    def test_destination_detects_custom_ssh_config_including_proxycommand(self):
        cfg = {
            "access": {
                "user": "ubuntu",
                "overlay": {"ip": "100.64.0.10"},
                "lan": {"ip": "192.168.1.10"},
            }
        }

        def fake_runner_proxycommand(cmd, **_kwargs):
            host = cmd[-1]
            if host == "studio-hub":
                out = "hostname studio-hub\nuser harvest\nport 22\nproxycommand nc -X 5 %h %p\n"
            else:
                out = f"hostname {host}\nuser harvest\nport 22\nproxycommand none\n"
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

        self.assertEqual(
            collect.destination("studio-hub", cfg, runner=fake_runner_proxycommand),
            "studio-hub",
        )

        def fake_runner_default(cmd, **_kwargs):
            host = cmd[-1]
            out = f"hostname {host}\nuser harvest\nport 22\nproxycommand none\n"
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

        self.assertEqual(
            collect.destination("studio-hub", cfg, runner=fake_runner_default),
            "ubuntu@100.64.0.10",
        )

    def test_fallback_jump_network_retry_vs_auth_failure_and_explicit_jump(self):
        cmd = collect.build_ssh_cmd("ubuntu@192.168.1.10", "python3 -", jump="studio-gw")
        self.assertIn("-J", cmd)
        self.assertEqual(cmd[cmd.index("-J") + 1], "studio-gw")

        cfg = {
            "access": {
                "user": "ubuntu",
                "overlay": {"ip": "100.64.0.10"},
                "lan": {"ip": "192.168.1.10"},
                "fallback": {"jump": "studio-gw"},
            },
            "apps": {"ha": {"ports": [8123, "9090", True, 80.5]}},
        }

        # 1) Auth failure must NOT auto-retry via jump.
        auth_calls: list[list[str]] = []

        def fake_auth_fail(cmd, **_kwargs):
            auth_calls.append(cmd)
            if cmd[:2] == ["ssh", "-G"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"hostname {cmd[-1]}\n", stderr="")
            return subprocess.CompletedProcess(
                cmd, 255, stdout="", stderr="ubuntu@100.64.0.10: Permission denied (publickey)."
            )

        with tempfile.TemporaryDirectory() as td:
            out_dir = pathlib.Path(td)
            _, status = collect.collect_device(
                "studio-hub", cfg, "print('{}')", out_dir, runner=fake_auth_fail
            )
            self.assertEqual(status, "auth_failed")
            ssh_exec = [c for c in auth_calls if c[:2] != ["ssh", "-G"]]
            self.assertEqual(len(ssh_exec), 1)
            self.assertNotIn("-J", ssh_exec[0])

        # 2) Network timeout DOES auto-retry via jump to LAN IP, and ports filter ignores bool/float.
        net_calls: list[list[str]] = []

        def fake_net_fail_then_ok(cmd, **_kwargs):
            net_calls.append(cmd)
            if cmd[:2] == ["ssh", "-G"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"hostname {cmd[-1]}\n", stderr="")
            if "-J" not in cmd:
                return subprocess.CompletedProcess(cmd, 255, stdout="", stderr="Connection timed out")
            return subprocess.CompletedProcess(cmd, 0, stdout='{"hostname":"studio-hub"}', stderr="")

        with tempfile.TemporaryDirectory() as td:
            out_dir = pathlib.Path(td)
            _, status = collect.collect_device(
                "studio-hub", cfg, "print('{}')", out_dir, runner=fake_net_fail_then_ok
            )
            self.assertEqual(status, "collected")
            record = json.loads((out_dir / "studio-hub.json").read_text(encoding="utf-8"))
            self.assertEqual(record["used_jump"], "studio-gw")
            self.assertEqual(record["ssh_target"], "ubuntu@192.168.1.10")
            ssh_exec = [c for c in net_calls if c[:2] != ["ssh", "-G"]]
            self.assertEqual(len(ssh_exec), 2)
            self.assertIn("--ports 8123,9090", ssh_exec[0][-1])

        # 3) Explicit --use-jump without configured jump or without LAN IP must fail, not silently reroute.
        no_jump_cfg = {"access": {"user": "ubuntu", "overlay": {"ip": "100.64.0.10"}}}
        with tempfile.TemporaryDirectory() as td:
            _, status = collect.collect_device(
                "studio-hub", no_jump_cfg, "print('{}')", pathlib.Path(td), use_jump=True
            )
            self.assertEqual(status, "collection_error")

        # 4) Malformed access.fallback string is isolated as collection_error, not unhandled AttributeError.
        bad_fallback_cfg = {
            "access": {"user": "ubuntu", "lan": {"ip": "192.168.1.10"}, "fallback": "studio-gw"}
        }
        with tempfile.TemporaryDirectory() as td:
            _, status = collect.collect_device(
                "studio-hub", bad_fallback_cfg, "print('{}')", pathlib.Path(td)
            )
            self.assertEqual(status, "collection_error")

    def test_posix_sh_fallback_success_and_empty_stdout_rejection(self):
        cfg = {"access": {"user": "root", "lan": {"ip": "192.168.1.1"}}}

        def fake_ok(cmd, **_kwargs):
            if cmd[:2] == ["ssh", "-G"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"hostname {cmd[-1]}\n", stderr="")
            if cmd[-1].startswith("python3"):
                return subprocess.CompletedProcess(cmd, 127, stdout="", stderr="ash: python3: not found")
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="===HOSTNAME===\nrouter-1\n===KERNEL===\n5.15.137\n===CARRIER===\neth0=1\n",
                stderr="",
            )

        with tempfile.TemporaryDirectory() as td:
            out_dir = pathlib.Path(td)
            _, status = collect.collect_device("router-1", cfg, "print('{}')", out_dir, runner=fake_ok)
            self.assertEqual(status, "collected_fallback")
            record = json.loads((out_dir / "router-1.json").read_text(encoding="utf-8"))
            self.assertEqual(record["facts"]["probe"], "posix-sh-fallback")
            self.assertEqual(record["facts"]["hostname"], "router-1")
            self.assertEqual(record["facts"]["ethernet_carrier"], {"eth0": "1"})

        def fake_empty(cmd, **_kwargs):
            if cmd[:2] == ["ssh", "-G"]:
                return subprocess.CompletedProcess(cmd, 0, stdout=f"hostname {cmd[-1]}\n", stderr="")
            if cmd[-1].startswith("python3"):
                return subprocess.CompletedProcess(cmd, 127, stdout="", stderr="ash: python3: not found")
            return subprocess.CompletedProcess(cmd, 0, stdout="", stderr="")

        with tempfile.TemporaryDirectory() as td:
            _, status = collect.collect_device("router-1", cfg, "print('{}')", pathlib.Path(td), runner=fake_empty)
            self.assertEqual(status, "python3_missing")

    def test_remote_facts_dynamic_interfaces_and_ports(self):
        self.assertEqual(remote_facts.parse_ports("8123, 9090, bad, 70000, ², 8123"), [8123, 9090])
        self.assertEqual(collect.extract_app_ports({"apps": {"a": {"ports": ["²", 8123, True]}}}), [8123])

        with mock.patch.object(
            remote_facts.glob, "glob", return_value=["/sys/class/net/lo", "/sys/class/net/eth0", "/sys/class/net/wan"]
        ), mock.patch.object(
            remote_facts.os.path, "exists", side_effect=lambda p: p.endswith(("eth0/carrier", "wan/carrier"))
        ), mock.patch.object(
            remote_facts, "read", side_effect=lambda p: "1" if "eth0" in p else "0"
        ):
            self.assertEqual(remote_facts.collect_ethernet_carrier(), {"eth0": "1", "wan": "0"})

        iw_dev_out = "phy#0\n\tInterface wlan0\n\t\ttype AP\nphy#1\n\tInterface wlan1\n"
        with mock.patch.object(remote_facts.shutil, "which", return_value="/usr/sbin/iw"), mock.patch.object(
            remote_facts,
            "run",
            side_effect=lambda argv: (
                {"exit_code": 0, "stdout": iw_dev_out, "stderr": ""}
                if argv == ["iw", "dev"]
                else {"exit_code": 0, "stdout": f"dump:{argv[2]}", "stderr": ""}
            ),
        ):
            stations = remote_facts.collect_wifi_stations()
            self.assertEqual(set(stations.keys()), {"wlan0", "wlan1"})
            self.assertEqual(stations["wlan0"]["stdout"], "dump:wlan0")

        with mock.patch.object(remote_facts.shutil, "which", return_value=None):
            self.assertEqual(remote_facts.collect_wifi_stations(), {})


if __name__ == "__main__":
    unittest.main()
