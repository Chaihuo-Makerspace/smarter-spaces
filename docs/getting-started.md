# 上手实操与对话示例

## 安装 `solution-cli`

有 Node.js 时直接运行：

```bash
npx -y --registry=https://registry.npmjs.org/ @seeed-studio/solution-cli@latest install --agent <your-agent-id> -y
```

`<your-agent-id>` 支持 `claude`、`codex`、`antigravity`、`workbuddy`、`codebuddy`、`doubao`、`hermes` 或 `all`（其他 Agent 可用 `--skills-dir <path>`）。

本机没有 Node.js 时用独立脚本（Linux / macOS）：

```bash
curl --compressed -fsSL https://sensecraft-statics.seeed.cc/solution-app/engine/install.sh | sh -s -- --with-content
```

## 平时怎么跟 AI Agent 聊

克隆你从模板建出的仓库，在里面打开 AI Agent，直接用自然语言提需求即可，不需要背命令参数。

### 1. 刚开始规划，不知道买什么、装什么

> 「我有一间 20 平的工作室，手里有一台 Jetson Orin NX，想加上语音对话和 Home Assistant 灯光控制。帮我查一下还差什么电源和配件，有哪些现成方案能直接装？」

Agent 会调 `solution-cli` 查官方硬件规格、包装里带不带电源、有哪些现成方案，给你列清单和组合建议。

### 2. 新机器通电连上网，登记进仓库

> 「刚把 `studio-j40` 接进局域网，IP 是 192.168.1.20，用户名 ubuntu。帮我建档，只读拉一遍系统、磁盘和正在跑的服务写进 `devices/`。」

Agent 会从 `devices/_template.md` 建出 `devices/studio-j40.md`，跑 `scripts/collect.py` 只读采集硬件、容器和服务信息，写回文件再跑 `scripts/validate.py`。

### 3. 装一个新方案

> 「把 Home Assistant 本地语音中枢装到 `studio-j40` 上，先预检一下磁盘和端口有没有冲突，别直接动。」

Agent 会先查设备文件里的磁盘余量和已有端口，通过 `solution-cli local list` 确认 `solution_id`、用 `solution-cli hub get <solution_id> --section overview --json` 核对 `--preset`，再在维护机跑 `solution-cli deploy <solution_id> --check --preset <preset> --connection '<json>'` 给你看预检结果。等你确认后再装，测通功能后回写 `devices/studio-j40.md` 和 `devices/INDEX.md`。

### 4. 现场出问题，安全排障

> 「机械臂从臂连不上了，帮我看看日志，先别让它动。」

Agent 读 `devices/INDEX.md` 找到对应机器，看到 `motion: true` 就只查日志、串口和 `solution-cli` 里的芯片已知坑，不碰电机控制接口，也不擅自重启。

### 5. 换人接手或出差交接

> 「下周换同事来管这间工作室，帮我把现在没解决的问题、哪台能远程重启、哪台必须现场确认，整理一份交接。」

Agent 一次读完 `devices/*.md` 和 `log/*.md`，整理出当前故障、安全边界和未完待办。

## 常用脚本

平时交给 Agent 跑，也可以自己执行：

```bash
# 并行只读采集所有已登记设备（结果写进系统临时目录，不进 Git）
uv run scripts/collect.py

# 只采集单台设备
uv run scripts/collect.py --target <node-id>

# 提交前校验 devices/ 与 log/ 的格式和引用
uv run scripts/validate.py
```

没有 `uv` 但本机装了 `pyyaml` 时，把 `uv run` 换成 `python3`。

## 目录结构

```text
.
├── AGENTS.md               # 给 AI Agent 的运行规则、solution-cli 路由与安全红线
├── CLAUDE.md               # Claude Code 薄入口（指向 AGENTS.md，保持单一真源）
├── docs/                   # 给人看的实操指南与设计说明
├── devices/
│   ├── AGENTS.md           # 设备卡读取、更新规范与字段定义
│   ├── INDEX.md            # 本空间网络概况、设备清单与按说法路由表
│   ├── ROUTES-TEST.md      # 改完索引后的 Agent 只读回归测试问法
│   └── _template.md        # 单台设备档案模板
├── ops/
│   ├── AGENTS.md           # solution-cli 命令表、SSH 上机纪律、安全排查与安装流程
│   └── network.md          # 局域网与 NetBird / Tailscale 覆层网络的入网和断连排查
├── log/
│   ├── AGENTS.md           # 排障经过、现场结论与交接待办怎么记
│   └── _template.md        # 单条事件记录模板
└── scripts/
    ├── collect.py          # 并行只读 SSH 采集入口
    ├── remote-facts.py     # 传到远端跑的只读探针（不碰环境变量、密码和容器 Config.Env）
    └── validate.py         # 提交前跑的离线校验脚本
```
