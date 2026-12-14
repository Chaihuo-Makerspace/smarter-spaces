# Smarter Spaces

A Git + Markdown + AI Agent template for building and running any smart physical space (room, studio, lab, boat, or vehicle), paired with [`solution-cli`](https://www.npmjs.com/package/@seeed-studio/solution-cli).

把房间、工作室、创客空间、船或车改聪明时，硬件和程序装多了一定会遇到几个老问题：过两个月忘了哪台机器跑了什么、怎么装的、哪台接着机械臂不能乱重启；换个人接手又得从头摸一遍。

这个模板仓把我们在柴火基地车 0 号（[mcv.chaihuo.org](https://mcv.chaihuo.org)）上跑顺的做法抽了出来：用 Git 管每台设备的真实状态，把硬件选型和方案部署交给 `solution-cli`，日常建档、装服务、查故障和交接直接跟 AI Agent 对话完成。

## 平时怎么跟 AI Agent 聊

建好你自己的仓库并装好 `solution-cli` 后，不需要背命令行参数，在仓库里直接跟 Agent 说人话就行（Claude Code、Codex、Antigravity、OpenClaw 等支持 `AGENTS.md` 的 Agent 都通用）。

### 1. 刚开始规划，不知道买什么、装什么

> 「我有一间 20 平的工作室，手里有一台 Jetson Orin NX，想加上语音对话和 Home Assistant 灯光控制。帮我查一下还差什么电源和配件，有哪些现成方案能直接装？」

Agent 会调 `solution-cli` 查官方硬件规格、包装里带没带电源、有哪些能直接装的方案，给你列清单和方案对比，不会自己瞎编参数。

### 2. 新机器通电连上网，登记进仓库

> 「刚把 `studio-j40` 接进局域网，IP 是 192.168.1.20，用户名 ubuntu。帮我建档，只读拉一遍系统、磁盘和正在跑的服务写进 `devices/`。」

Agent 会按 `devices/_template.md` 建好 `devices/studio-j40.md`，运行 `scripts/collect.py` 只读拉取硬件、容器和服务信息，写回文件并跑 `scripts/validate.py` 校验格式。

### 3. 装一个新方案

> 「把 Home Assistant 本地语音中枢装到 `studio-j40` 上，先预检一下磁盘和端口有没有冲突，别直接动。」

Agent 会先读设备文件核对资源和已有端口，跑 `solution-cli deploy <id> --check` 给你看预检结果，等你确认再部署。装完测通功能后，再把新服务写回 `devices/studio-j40.md` 和 `devices/INDEX.md`。

### 4. 现场出问题，安全排障

> 「机械臂从臂连不上了，帮我看看日志，先别让它动。」

Agent 会先读 `devices/INDEX.md` 找到对应设备，看到 `motion: true` 标记就只查日志、串口和 `solution-cli` 里的芯片已知坑，不会去碰电机控制接口，也不会擅自重启带机械动作的服务。

### 5. 换人接手或出差交接

> 「下周换同事来管这间工作室，帮我把现在没解决的问题、哪台能远程重启、哪台必须现场确认，整理一份交接。」

Agent 会直接读 `devices/*.md` 和 `log/*.md`，把当前故障、安全注意事项和未完待办一次列出来。

## 常见硬件怎么选（按角色参考）

不要求照单全买，也不绑定特定硬件。一间小房间从一台树莓派或迷你主机起步就够；下面列的是我们在基地车 0 号和常见智能空间里实际用过的设备，方便你按场景对号入座：

| 空间里要干的活 | 参考设备举例 | 常见跑什么 |
|---|---|---|
| IoT 网关与日常中枢 | `reComputer R1025`（CM4）、`reComputer Industrial R2045`（CM5 + Hailo-8），或任意树莓派 / 迷你主机 | Home Assistant、MQTT、传感器桥接、跳板机 |
| 边缘 AI 与本地大模型 | `reComputer Robotics J5012`（Jetson AGX Orin）、`reComputer J40`（Orin NX）、`reComputer RK3588 / RK3576` | Ollama 本地大模型、离线语音、多路视觉推理 |
| AI 摄像头与视觉感知 | `reCamera 2002`（独立一体化 AI 相机，板载 NPU），或普通 USB / RTSP 摄像头接算力主机 | 人员/目标识别、安防告警、离网计数 |
| 交互屏与语音前端 | `reTerminal DM`（工业触控屏）、`reTerminal E1003`（墨水屏）、`SenseCAP Indicator`、`reSpeaker XVF3800`、`SenseCAP Watcher` | 墙面控制面板、现场控制台、远场语音唤醒与对话 |
| 离网通信与环境传感 | `SenseCAP T1000-E`、`XIAO Meshtastic Kit`、各类 Zigbee / WiFi 传感器 | 船、车、农庄等无 WiFi 场景的定位、传感与告警回传 |
| 机器人与机械臂 | `Reachy Mini Wireless`、`reBot Arm B601-DM`（可配 `reBot Arm 102` 示教主臂） | 桌面语音互动、机械臂示教录制与回放（设备卡标 `motion: true`） |

这里只列常见型号帮你定位。具体接口、包装里带不带电源适配器和必配线缆，直接问 AI Agent，让它调 `solution-cli` 查最新官方数据，不在这里维护静态规格表。

## 参考案例与现成方案

具体装什么服务按你自己的空间决定，方案代码留在 `solution-cli` 或各自仓库里，不在本仓复制。

### 实际跑在路上的参考空间

[柴火基地车 0 号（mcv.chaihuo.org）](https://mcv.chaihuo.org) 是一辆移动 AI 实验室，车上实际装了 `reComputer R1025`、`reComputer Industrial R2045`、`reComputer Robotics J5012`、`Jetson Orin NX`、`reTerminal DM` 和 `Reachy Mini Wireless` 共 6 台边缘设备，本仓的结构和脚本就是从这台车上抽出来的。

### `solution-cli` 里的现成方案举例

下面这些方案可以直接让 Agent 通过 `solution-cli` 查询硬件清单、预检并部署：

- `home-assistant-local-voice-hub`：Home Assistant 本地语音中枢，把 Zigbee / HomeKit 设备接进本地管家，语音识别与合成跑在本地主机
- `smart-home-control-panel`：全屋智能交互屏幕（墨水屏或彩屏），直连本地 Home Assistant，断网也能用
- `conversational-voice-ai-rd`：可打断的语音对话终端，本地听和说，对话模型接云端或本地主机
- `retail_voice`：会议与现场语音转写后台，支持麦克风阵列或随身拾音设备
- `recamera-sheep-counter-lora`：离网视觉与 LoRa / Meshtastic 回传方案，适合没 WiFi 的船、车、农庄和野外点位

### 开源实机演示（将陆续接进 `solution-cli`）

- [Online-Voice-Assistant](https://github.com/Love4yzp/Online-Voice-Assistant)：Reachy Mini 无线版语音对话与声音互动，带唤醒词、Web 调试台和动作编排
- [rebot-b601-102-record-demo](https://github.com/Love4yzp/rebot-b601-102-record-demo)：7 轴机械臂主从示教、动作录制、循环回放与急停锁定的 Web 控制台

## 5 分钟用起来

### 1. 复制模板建自己的仓库

点 GitHub 右上角 **Use this template**，建一个属于你自己的仓库。建议选 Private，这样内网 IP 和现场细节可以放心记，但密码、API Key 和 SSH 私钥仍然不要放进仓库。

### 2. 给你的 AI Agent 装上 `solution-cli`

按你用的 Agent 宿主装好技能和命令行工具（支持 `claude`、`codex`、`antigravity`、`workbuddy`、`codebuddy`）：

```bash
npx -y --registry=https://registry.npmjs.org/ @seeed-studio/solution-cli@latest install --agent <your-agent-id> -y
```

本机没有 Node.js 时，可以用独立安装脚本（Linux / macOS）：

```bash
curl --compressed -fsSL https://sensecraft-statics.seeed.cc/solution-app/engine/install.sh | sh -s -- --with-content
```

### 3. 打开仓库，直接让 Agent 帮你初始化

克隆你的新仓库后，让 Agent 读 `AGENTS.md`，直接告诉它你的空间是什么（房间、工作室、船、车）、怎么供电、第一台机器怎么连。

Agent 会帮你填好 `AGENTS.md`、从 `devices/_template.md` 建出第一张设备卡，并运行只读采集和校验脚本：

```bash
# 只读拉取设备上的硬件、系统、容器、服务信息（结果写进系统临时目录，不进 Git）
uv run scripts/collect.py

# 校验 devices/ 和 log/ 里的字段格式和交叉引用
uv run scripts/validate.py
```

本机没装 `uv` 但装了 `pyyaml` 时，把 `uv run` 换成 `python3` 一样能跑。

## 仓库里有什么

```text
.
├── AGENTS.md               # 给 AI Agent 的说明书：怎么配合对话、何时调 solution-cli、安全红线
├── devices/
│   ├── AGENTS.md           # 设备卡怎么读、怎么改，以及 install / kind / expect 字段说明
│   ├── INDEX.md            # 本空间网络概况、设备清单，和大家平时怎么称呼各应用的路由表
│   ├── ROUTES-TEST.md      # 改完索引后测 Agent 能不能找对地方的回归问法
│   └── _template.md        # 单台设备档案模板
├── ops/
│   ├── AGENTS.md           # solution-cli 常用命令、SSH 上机纪律、安全排查与安装流程
│   └── network.md          # 局域网与 NetBird / Tailscale 覆层网络的入网和断连排查手册
├── log/
│   ├── AGENTS.md           # 排障过程、现场结论和交接待办怎么记
│   └── _template.md        # 单条事件记录模板
└── scripts/
    ├── collect.py          # 并行只读 SSH 采集脚本
    ├── remote-facts.py     # 传到远端跑的只读探针（不碰环境变量、密码和容器 Config.Env）
    └── validate.py         # 提交前跑的离线校验脚本
```

## 许可

[MIT](LICENSE)
