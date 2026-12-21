# ops：上机维护与方案部署

需要真正连上设备（排查、重启、清理、安装、采集）或通过 `solution-cli` 选型部署时读本文件。只回答设备现状问题，读 `../devices/` 就够。遇到连不上、IP 变化或新设备入网，先读 `network.md`。

## 使用 `solution-cli`

涉及硬件规格、电源配件、可部署方案、已部署容器检查或芯片排障时，优先调用 `solution-cli`（以下以 v0.5.7 实测为准）。每次调用只执行一条纯命令，不拼 `&&`、`||`、管道或重定向。

| 场景 | 命令 |
|---|---|
| 查硬件规格、接口与包装清单 | `solution-cli product search "<型号或SKU>" --section all --json` |
| 查官方电源与必需配件 | `solution-cli product accessories <family_id> --compact --json` |
| 搜索场景与参考设计（Hub 检索） | `solution-cli hub search "<关键词>" --locale zh --limit 5 --json` |
| 查方案架构、硬件需求与预设模式 | `solution-cli hub get <id> --sections description,architecture,products,deployment --json` |
| 查本机已拉取的可部署方案与 `solution_id` | `solution-cli local list --json` |
| 查芯片与边缘硬件已知坑 | `solution-cli gotchas "<现象或关键词>" --chip <rk3588\|jetson\|recamera\|hailo> --json` |
| 查边缘机上运行中的方案容器 | `solution-cli app list --host <ip> --compact --json` |
| 方案部署前预检 | `solution-cli deploy <solution_id> --check --preset <preset> --connection '<json>'` |
| 执行部署与查看状态 | `solution-cli deploy <solution_id> --preset <preset> --connection '<json>' --yes` / `solution-cli deploy status <deployment_id>` |

使用要点：
- **区分检索 ID 与可部署 `solution_id`**：`hub search` 返回的 Scenario 检索 ID 多为连字符（如 `fall-detection`），而 Reference Design 及 `local list` 里真正用于 `deploy` 的 `solution_id` 多为下划线（如 `fall_detection`、`conversational_voice_ai`）。部署前先用 `solution-cli local list` 确认本机已拉取的 `solution_id`，再用 `solution-cli hub get <solution_id> --section overview --json`（或 `solution-cli local explain <solution_id>`）核对可用 `--preset`。
- **区分执行位置**：`solution-cli` 默认在**维护机**执行，通过 `--connection`（`deploy`，JSON 映射 `device_id -> 连接参数`）或 `--host <ip>`（`app list` / `app remove`）指向目标边缘机；若直接 SSH 到边缘机本机执行，可省略 `--host`。

未安装 `solution-cli` 时，按仓库根目录 `README.md` 的安装命令配置后再操作。

## 上机前

1. 按根目录 `AGENTS.md` 的供电模式，先确认空间已通电、主网关在线。
2. 读目标设备的 `../devices/<id>.md`：确认 `access`（用户、覆层 IP、局域网 IP、`fallback`）、`sudo_nopass`，以及目标应用的 `kind` 和 `motion`。
3. 决定连接地址：本机 `~/.ssh/config` 已有 `<id>` 别名就用别名；没有则用 `<user>@<access.overlay.ip>`，无覆层网络时用 `<user>@<access.lan.ip>`。
4. 先测连通性再动手：`ssh -o BatchMode=yes -o ConnectTimeout=8 <target> true`。失败时分清是网络不通（转 `network.md`）、密钥认证失败（找维护人确认），还是远端命令失败。不要自动重跑可能改状态的命令。
5. 主机密钥不匹配时立即停下来找维护人确认，不删 `known_hosts` 硬连。

SSH 连接复用建议在 `~/.ssh/config` 开启 `ControlMaster auto`、`ControlPath ~/.ssh/cm-%C`、`ControlPersist 10m`。一次 `ssh <target> 'cmd1; cmd2; cmd3'` 跑一批只读命令，不逐条反复建连。

## 排查、重启与清理

1. 先只读：按 `../devices/AGENTS.md` 的 `kind` 表查状态和日志；芯片或驱动异常同步查 `solution-cli gotchas`。
2. `sudo_nopass` 不为 `true`（含缺失）时，只做只读排查，需要 `sudo` 的命令写清楚交给现场维护人执行。
3. 动手改状态前说清影响范围（会中断哪个服务或现场功能）。`motion: true` 的应用必须先由现场确认物理安全，再执行重启或任何控制操作。
4. 做最小改动，复查同一个观测点，再验证用户最初报的现象。
5. 删除目录、镜像、容器或清盘前，列出完整清单由人确认。`dormant` 是防误删登记，不是可删清单。
6. 回写 `../devices/<id>.md`：按 `../devices/AGENTS.md` 更新 `state` 或 `verified_at`，删掉已解决的 `issues`，把新发现的坑写进对应应用正文。有价值的排障经过或未完事项记进 `../log/`。只重启、无文档变化时不必提交。

## 安装新应用

1. 明确目标：服务于什么场景、谁使用、常驻还是按需（对应 `expect`）。
2. 检查目标机资源：核对磁盘余量、内存余量，以及端口是否和 `../devices/<id>.md` 里已有 `ports` 冲突。
3. 选择安装方式（对应 `install` 字段）：
   - `solution-cli hub search` / `local list` 有匹配方案时，先确认 `solution_id` 和 `--preset`，在维护机跑 `solution-cli deploy <solution_id> --check --preset <preset> --connection '<json>'` 预检，再安装（`install: solution`，记录 `solution: <solution_id>`）。
   - 自维护容器应用用 docker compose（`install: compose`）。
   - 自维护本地程序写成 systemd unit（`install: daemon`）。
   - 第三方安装器按厂商方式装（`install: vendor`）。
4. 做业务验收：进程在跑后再做一次真实功能验证（running 不等于可用），通过后才填 `accepted`。
5. 一次提交写齐：设备文件 `apps` 加一项、正文 `## 应用` 加同名 `###`、`../devices/INDEX.md` 补路由、`../devices/ROUTES-TEST.md` 补问法，运行 `uv run scripts/validate.py` 通过后提交。

## 只读采集

在仓库根目录执行：

```bash
uv run scripts/collect.py [--target <node-id>]
```

没有 `uv` 且本机已装 `pyyaml` 时改用 `python3 scripts/collect.py`。脚本纯只读，结果写进系统临时目录，用来核对并更新 `../devices/*.md`，采集 JSON 本身不提交。
