# Smarter Spaces

A Git + Markdown + AI Agent template for building and running any smart physical space (room, studio, lab, boat, or vehicle), paired with [`solution-cli`](https://www.npmjs.com/package/@seeed-studio/solution-cli).

用 Git、Markdown 和 AI Agent 管理房间、工作室、船或车这类物理空间里的硬件与方案。本模板从柴火基地车 0 号（[mcv.chaihuo.org](https://mcv.chaihuo.org)）的实际运行结构抽出来：每台设备的现状记在本仓，硬件选型和方案部署交给 `solution-cli`，平时直接跟 Agent 对话完成。

## 常见硬件与分工

不要求照单全买，也不绑定特定品牌，小房间从一台树莓派或迷你主机就能起步。下面列的是基地车 0 号和常见智能空间里实际用过的设备，方便对号入座：

| 空间里的角色 | 参考硬件 | 常见用途 |
|---|---|---|
| IoT 网关与日常中枢 | `reComputer R1025`（CM4）、`reComputer Industrial R2045`（CM5 + Hailo-8），或任意树莓派 / 迷你主机 | Home Assistant、MQTT、传感器桥接、跳板机 |
| 边缘 AI 与本地算力主机 | `reComputer Robotics J5012`（AGX Orin）、`reComputer J40`（Orin NX）、`reComputer RK3588 / RK3576` | Ollama 本地大模型、离线语音、多路视觉推理 |
| AI 摄像头与视觉感知 | `reCamera 2002`（板载 NPU 一体化 AI 相机），或普通 USB / RTSP 摄像头接算力主机 | 目标识别、安防告警、离网计数 |
| 交互屏与语音前端 | `reTerminal DM`、`reTerminal E1003`（墨水屏）、`SenseCAP Indicator`、`reSpeaker XVF3800`、`SenseCAP Watcher` | 墙面控制面板、现场控制台、远场语音交互 |
| 离网通信与环境传感 | `SenseCAP T1000-E`、`XIAO Meshtastic Kit`、Zigbee / WiFi 传感器 | 船、车、农庄等无 WiFi 场景的定位、传感与回传 |
| 机器人与机械臂 | `Reachy Mini Wireless`、`reBot Arm B601-DM`（配 `reBot Arm 102` 主臂） | 桌面语音互动、机械臂示教与回放（设备卡标 `motion: true`） |

具体接口、包装里带不带电源和必配线缆，不在这里维护静态表，直接问 AI Agent 让它调 `solution-cli` 查最新官方数据。

## 参考实例与方案

- 实跑空间：[柴火基地车 0 号（mcv.chaihuo.org）](https://mcv.chaihuo.org)，车上实际装了 `reComputer R1025`、`reComputer Industrial R2045`、`reComputer Robotics J5012`、`Jetson Orin NX`、`reTerminal DM` 和 `Reachy Mini Wireless` 共 6 台边缘设备。
- `solution-cli` 现成方案举例：`home-assistant-local-voice-hub`（全屋本地语音中枢）、`conversational_voice_ai`（可打断语音对话终端）、`retail_voice`（现场语音转写）、`recamera_sheep_counter_lora`（离网视觉 + LoRa 回传）、`reterminal_e1003_ha`（墨水屏控制面板，本地内置方案）。注：`hub search` 的场景检索 ID 多为连字符，实际部署的 `solution_id`（多为下划线）以 `solution-cli local list` 或 `hub get` 返回为准。
- 开源实机演示（将陆续接进 `solution-cli`）：[Online-Voice-Assistant](https://github.com/Love4yzp/Online-Voice-Assistant)（Reachy Mini 无线版语音与动作互动）、[rebot-b601-102-record-demo](https://github.com/Love4yzp/rebot-b601-102-record-demo)（7 轴机械臂示教、录制与回放控制台）。

## 快速开始

1. 点右上角 **Use this template** 建自己的仓库（建议选 Private；密码和密钥不进仓）。
2. 给 AI Agent 装 `solution-cli`：
   ```bash
   npx -y --registry=https://registry.npmjs.org/ @seeed-studio/solution-cli@latest install --agent <claude|codex|antigravity|workbuddy|codebuddy|doubao|hermes|all> -y
   ```
3. 克隆仓库后打开 AI Agent，告诉它你的空间形态和手头的设备即可开工。

## 详细文档

- [上手实操、跟 Agent 怎么聊、常用脚本与目录说明](docs/getting-started.md)
- [为什么这样设计（边界与取舍）](docs/design.md)
- [AGENTS.md](AGENTS.md)：给 AI Agent 的运行规则与安全红线

## 许可

[MIT](LICENSE)
