# Smarter Spaces

A Git + Markdown + AI Agent template for building, deploying, and maintaining any smart physical space (room, lab, studio, boat, or vehicle), paired with [`solution-cli`](https://www.npmjs.com/package/@seeed-studio/solution-cli).

用 Git、Markdown、只读采集脚本和 AI Agent 管理任意物理空间里的硬件与智能方案。无论你的空间是一间房、工作室、创客空间、一艘船还是一辆车，都可以从这个模板起步，不用把硬件拓扑和方案写死。

实际运行中的参考案例见柴火基地车 0 号：[mcv.chaihuo.org](https://mcv.chaihuo.org)。

## 这个模板管什么，不管什么

物理空间里的设备一多，最容易失控的是三件事：不知道某台机器上到底装了什么、AI 上机排查时把不该动的服务或机械臂触发了、换一个人维护就得从头摸一遍。

本仓把职责切开，各自只管一件事：

- 本仓（空间底座）：记录你这个空间的设备现状（`devices/`）、上机与组网规则（`ops/`）、排障与交接记录（`log/`），并提供只读事实采集和校验脚本（`scripts/`）。
- `solution-cli`（硬件与方案库）：负责查硬件规格、电源与配件清单、搜索和部署现成方案、查询芯片与边缘设备已知坑。本仓不复制方案目录，由 `AGENTS.md` 引导 AI Agent 按需调用 `solution-cli`。

## 快速开始

### 1. 用模板新建自己的空间仓库

点击 GitHub 右上角的 **Use this template**，创建属于你自己的仓库（建议设为 Private，方便记录内网 IP 和维护细节，但仍不要提交任何密码和密钥）。

克隆到本地后，先填写根目录 [`AGENTS.md`](AGENTS.md) 里的「本空间约定」（空间名称、节点 ID 前缀、供电模式、维护人）。

### 2. 为 AI Agent 安装 `solution-cli`

按你使用的 Agent 宿主安装（支持 `claude`、`codex`、`antigravity`、`workbuddy`、`codebuddy`）：

```bash
npx -y --registry=https://registry.npmjs.org/ @seeed-studio/solution-cli@latest install --agent <your-agent-id> -y
```

无 Node.js 环境时可直接用独立安装脚本（Linux / macOS）：

```bash
curl --compressed -fsSL https://sensecraft-statics.seeed.cc/solution-app/engine/install.sh | sh -s -- --with-content
```

### 3. 登记第一台设备并采集现状

复制 `devices/_template.md` 为 `devices/<节点ID>.md`（如 `devices/room-hub.md`、`devices/boat-pi.md`），填入 SSH 用户名和 IP，然后在 `devices/INDEX.md` 补一行索引。

运行只读采集脚本，把设备上的硬件、系统、容器、服务和端口事实拉到本地临时目录，用来核对并补齐设备文档：

```bash
uv run scripts/collect.py
```

没有 `uv` 且本机已装 `pyyaml` 时，可以直接运行 `python3 scripts/collect.py`。脚本默认只读，不读取环境变量、密码和容器 `Config.Env`，采集结果写在系统临时目录，不进 Git。

### 4. 让 AI Agent 按需装方案并写回现状

直接告诉你的 AI Agent 你想在这个空间里加什么能力，它会先查 `solution-cli` 确认硬件和配件，再走部署前检查与安装，最后把结果回写到 `devices/<节点ID>.md` 并校验：

```bash
# 搜索可部署方案
solution-cli hub search "home assistant" --locale zh --limit 5 --json

# 查看硬件规格、接口与包装清单
solution-cli product search "reComputer J4012" --section all --json

# 部署前检查与执行
solution-cli deploy <solution-id> --check
```

提交前运行校验脚本，确认 YAML 格式、必填字段和跨文件引用没有问题：

```bash
uv run scripts/validate.py
```

## 常见能力参考（通过 `solution-cli` 获取）

不预设你的空间必须装哪些服务。你可以按场景直接向 `solution-cli` 查询和组合：

| 想要的能力 | 在 `solution-cli` 里查什么 | 常见载体 |
|---|---|---|
| 传感采集、智能家居、MQTT 联动 | `solution-cli hub search "mqtt"` / `"home assistant"` | 边缘网关、树莓派、IoT 控制器 |
| 本地或在线语音交互 | `solution-cli hub search "voice"` | 边缘计算盒、桌面机器人、麦克风阵列 |
| 边缘视觉识别与安防 | `solution-cli hub search "vision"` / `"camera"` | AI 相机、Jetson、RK3588、Hailo |
| 机械臂与机器人互动 | `solution-cli hub search "robot"` | 机械臂主机、机器人本体（在设备卡标 `motion: true`） |
| 离线大模型推理 | `solution-cli hub search "llm"` | 高算力边缘主机 |

如果你有自己维护的开源应用或脚本（如自定义语音助手、机械臂录制演示等），也可以作为 `compose` 或 `daemon` 登记在对应设备的 `apps` 下，和 `solution-cli` 装的应用统一管理。

## 目录结构

```text
.
├── AGENTS.md               # AI Agent 顶层契约：路由、安全底线、solution-cli 分工、Git 协同
├── devices/
│   ├── AGENTS.md           # 设备卡读取、更新规范，install/kind/expect 字段定义
│   ├── INDEX.md            # 本空间网络概况、设备清单、按用户说法路由表
│   ├── ROUTES-TEST.md      # 改完索引后的 Agent 只读回归测试问法
│   └── _template.md        # 单台设备档案模板（YAML frontmatter + 正文）
├── ops/
│   ├── AGENTS.md           # SSH 上机纪律、只读排查、安全重启、经 solution-cli 安装新应用
│   └── network.md          # 覆层网络与局域网排查手册（NetBird / Tailscale / 跳板机）
├── log/
│   ├── AGENTS.md           # 现场事件、排障结论与交接记录规范
│   └── _template.md        # 单条事件记录模板
└── scripts/
    ├── collect.py          # 并行只读 SSH 采集入口
    ├── remote-facts.py     # 远端只读采集脚本（不触碰凭据与环境变量）
    └── validate.py         # 离线校验 devices/ 与 log/ 的结构与引用完整性
```

## 许可

[MIT](LICENSE)
