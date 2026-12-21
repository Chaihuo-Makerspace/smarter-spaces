"""Unit tests for scripts/validate.py, scripts/collect.py, and scripts/remote-facts.py."""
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

    def test_index_missing_device_fails(self):
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(
                pathlib.Path(td),
                devices={
                    "studio-hub.md": VALID_DEVICE,
                    "studio-j40.md": VALID_DEVICE.replace("studio-hub", "studio-j40"),
                },
            )
            errors, _, _ = validate.validate_repo(base)
            self.assertTrue(
                any("missing registration for devices/studio-j40.md" in e for e in errors),
                errors,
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

    def test_placeholders_blocked_in_real_mode(self):
        placeholder_dev = VALID_DEVICE.replace("user: ubuntu", "user: <ssh-user>").replace(
            "solution: home-assistant-local-voice-hub",
            "solution: <solution-id>",
        )
        placeholder_index = VALID_INDEX.replace("192.168.1.0/24", "<例如：192.168.1.0/24>")
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(
                pathlib.Path(td),
                devices={"studio-hub.md": placeholder_dev},
                index=placeholder_index,
            )
            errors, _, _ = validate.validate_repo(base, check_templates=False)
            self.assertTrue(any("<ssh-user>" in e for e in errors), errors)
            self.assertTrue(any("<solution-id>" in e for e in errors), errors)
            self.assertTrue(any("<例如：192.168.1.0/24>" in e for e in errors), errors)

    def test_plaintext_secrets_blocked_and_safe_text_allowed(self):
        # Construct test tokens dynamically so static scanners don't flag test fixtures.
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
            'token: "hardcoded_tok_12345"',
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

        safe_dev = VALID_DEVICE + "\npassword: <from-env>\ntoken: 见本机 ~/.env\nsecret: $MY_SECRET\n"
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(pathlib.Path(td), devices={"studio-hub.md": safe_dev})
            errors, _, _ = validate.validate_repo(base, check_templates=True)
            self.assertFalse(
                any("suspected plaintext secret" in e for e in errors),
                errors,
            )

    def test_date_and_boolean_and_app_section_checks(self):
        bad_dev = (
            VALID_DEVICE
            .replace("verified_at: 2026-03-15T08:00Z", "verified_at: 2026/03/15")
            .replace("sudo_nopass: false", 'sudo_nopass: "false"')
            .replace("accepted: 2026-03-15", "accepted: 2026-03-15T00:00Z")
            .replace("## 应用\n\n### home-assistant", "## 应用\n\n## 坑\n\n### home-assistant")
        )
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(pathlib.Path(td), devices={"studio-hub.md": bad_dev})
            errors, _, _ = validate.validate_repo(base)
            self.assertTrue(any("verified_at" in e for e in errors), errors)
            self.assertTrue(any("sudo_nopass" in e for e in errors), errors)
            self.assertTrue(any("accepted" in e for e in errors), errors)
            self.assertTrue(any("under '## 应用'" in e for e in errors), errors)


class TestCollectAndRemoteFacts(unittest.TestCase):
    def test_load_devices_isolates_yaml_errors(self):
        broken = "---\nid: [broken\n---\n"
        with tempfile.TemporaryDirectory() as td:
            base = write_repo(
                pathlib.Path(td),
                devices={
                    "broken.md": broken,
                    "studio-hub.md": VALID_DEVICE,
                },
            )
            devices, errors = collect.load_devices(base)
            self.assertIn("studio-hub", devices)
            self.assertNotIn("broken", devices)
            self.assertEqual(len(errors), 1)
            self.assertIn("YAML parse error", errors[0])

    def test_destination_detects_custom_ssh_config_fields(self):
        cfg = {
            "access": {
                "user": "ubuntu",
                "overlay": {"ip": "100.64.0.10"},
                "lan": {"ip": "192.168.1.10"},
            }
        }

        def fake_runner_custom_port(cmd, **_kwargs):
            host = cmd[-1]
            if host == "studio-hub":
                out = "hostname studio-hub\nuser ubuntu\nport 2222\nidentityfile ~/.ssh/id_ed25519\nproxyjump none\n"
            else:
                out = f"hostname {host}\nuser harvest\nport 22\nidentityfile ~/.ssh/id_ed25519\nproxyjump none\n"
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

        self.assertEqual(
            collect.destination("studio-hub", cfg, runner=fake_runner_custom_port),
            "studio-hub",
        )

        def fake_runner_default(cmd, **_kwargs):
            host = cmd[-1]
            out = f"hostname {host}\nuser harvest\nport 22\nidentityfile ~/.ssh/id_ed25519\nproxyjump none\n"
            return subprocess.CompletedProcess(cmd, 0, stdout=out, stderr="")

        self.assertEqual(
            collect.destination("studio-hub", cfg, runner=fake_runner_default),
            "ubuntu@100.64.0.10",
        )

    def test_fallback_jump_command_and_auto_retry(self):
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
            "apps": {"ha": {"ports": [8123, 9090]}},
        }
        calls: list[list[str]] = []

        def fake_runner(cmd, **_kwargs):
            calls.append(cmd)
            if cmd[:2] == ["ssh", "-G"]:
                host = cmd[-1]
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=f"hostname {host}\nuser me\nport 22\n", stderr=""
                )
            if "-J" not in cmd:
                return subprocess.CompletedProcess(cmd, 255, stdout="", stderr="Connection timed out")
            return subprocess.CompletedProcess(cmd, 0, stdout='{"hostname":"studio-hub"}', stderr="")

        with tempfile.TemporaryDirectory() as td:
            out_dir = pathlib.Path(td)
            _, status = collect.collect_device(
                "studio-hub", cfg, "print('{}')", out_dir, use_jump=False, runner=fake_runner
            )
            self.assertEqual(status, "collected")
            record = json.loads((out_dir / "studio-hub.json").read_text(encoding="utf-8"))
            self.assertEqual(record["used_jump"], "studio-gw")
            self.assertEqual(record["ssh_target"], "ubuntu@192.168.1.10")
            ssh_exec_calls = [c for c in calls if c[:2] != ["ssh", "-G"]]
            self.assertEqual(len(ssh_exec_calls), 2)
            self.assertIn("--ports 8123,9090", ssh_exec_calls[0][-1])
            self.assertIn("-J", ssh_exec_calls[1])

    def test_posix_sh_fallback_when_python3_missing(self):
        cfg = {
            "access": {
                "user": "root",
                "lan": {"ip": "192.168.1.1"},
            }
        }

        def fake_runner(cmd, **_kwargs):
            if cmd[:2] == ["ssh", "-G"]:
                host = cmd[-1]
                return subprocess.CompletedProcess(
                    cmd, 0, stdout=f"hostname {host}\nuser me\nport 22\n", stderr=""
                )
            if cmd[-1].startswith("python3"):
                return subprocess.CompletedProcess(
                    cmd, 127, stdout="", stderr="ash: python3: not found"
                )
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout="===HOSTNAME===\nrouter-1\n===KERNEL===\n5.15.137\n===CARRIER===\neth0=1\n",
                stderr="",
            )

        with tempfile.TemporaryDirectory() as td:
            out_dir = pathlib.Path(td)
            _, status = collect.collect_device(
                "router-1", cfg, "print('{}')", out_dir, runner=fake_runner
            )
            self.assertEqual(status, "collected_fallback")
            record = json.loads((out_dir / "router-1.json").read_text(encoding="utf-8"))
            self.assertEqual(record["facts"]["probe"], "posix-sh-fallback")
            self.assertEqual(record["facts"]["hostname"], "router-1")
            self.assertEqual(record["facts"]["ethernet_carrier"], {"eth0": "1"})

    def test_remote_facts_ports_and_no_hardcoded_vehicle_ifaces(self):
        self.assertEqual(remote_facts.parse_ports("8123, 9090, bad, 70000"), [8123, 9090])
        src = (REPO_ROOT / "scripts" / "remote-facts.py").read_text(encoding="utf-8")
        self.assertNotIn("phy0-ap0", src)
        self.assertNotIn("phy1-ap0", src)
        self.assertNotIn('["eth0", "eth1"]', src)


if __name__ == "__main__":
    unittest.main()
