# 参考硬件、现成方案与实例

不要求照单全买，也不绑定特定硬件。一间小房间从一台树莓派或迷你主机起步就够；下面列的是我们在柴火基地车 0 号和常见智能空间里实际用过的设备与方案，方便你对号入座。

## 按角色选硬件

| 空间里要干的活 | 参考设备举例 | 常见跑什么 |
|---|---|---|
| IoT 网关与日常中枢 | `reComputer R1025`（CM4）、`reComputer Industrial R2045`（CM5 + Hailo-8），或任意树莓派 / 迷你主机 | Home Assistant、MQTT、传感器桥接、跳板机 |
| 边缘 AI 与本地大模型 | `reComputer Robotics J5012`（Jetson AGX Orin）、`reComputer J40`（Orin NX）、`reComputer RK3588 / RK3576` | Ollama 本地大模型、离线语音、多路视觉推理 |
| AI 摄像头与视觉感知 | `reCamera 2002`（板载 NPU 一体化 AI 相机），或普通 USB / RTSP 摄像头接算力主机 | 目标识别、安防告警、离网计数 |
| 交互屏与语音前端 | `reTerminal DM`、`reTerminal E1003`（墨水屏）、`SenseCAP Indicator`、`reSpeaker XVF3800`、`SenseCAP Watcher` | 墙面控制面板、现场控制台、远场语音唤醒与对话 |
| 离网通信与环境传感 | `SenseCAP T1000-E`、`XIAO Meshtastic Kit`、Zigbee / WiFi 传感器 | 船、车、农庄等无 WiFi 场景的定位、传感与告警回传 |
| 机器人与机械臂 | `Reachy Mini Wireless`、`reBot Arm B601-DM`（配 `reBot Arm 102` 示教主臂） | 桌面语音互动、机械臂示教录制与回放（设备卡标 `motion: true`） |

这里只列参考型号。具体接口、包装里带不带电源适配器和必配线缆，直接问 AI Agent，由它调 `solution-cli` 查最新官方数据，不在这里维护静态规格表。

## `solution-cli` 里的现成方案举例

下面这些方案可以直接让 Agent 通过 `solution-cli` 查询、预检并部署：

- `home-assistant-local-voice-hub`：Home Assistant 本地语音中枢，把 Zigbee / HomeKit 设备接进本地管家，语音识别与合成跑在本地主机
- `smart-home-control-panel`：全屋智能交互屏幕（墨水屏或彩屏），直连本地 Home Assistant，断网也能用
- `conversational-voice-ai-rd`：可打断的语音对话终端，本地听和说，对话模型接云端或本地主机
- `retail_voice`：会议与现场语音转写后台，支持麦克风阵列或随身拾音设备
- `recamera-sheep-counter-lora`：离网视觉与 LoRa / Meshtastic 回传方案，适合没 WiFi 的船、车、农庄和野外点位

## 参考空间与开源实机演示

### 柴火基地车 0 号

[mcv.chaihuo.org](https://mcv.chaihuo.org) 是一辆移动 AI 实验室，实际装了 `reComputer R1025`、`reComputer Industrial R2045`、`reComputer Robotics J5012`、`Jetson Orin NX`、`reTerminal DM` 和 `Reachy Mini Wireless` 共 6 台边缘设备。本仓的目录结构和脚本就是从这台车上抽出来的。

### 配套开源演示（将陆续接进 `solution-cli`）

- [Online-Voice-Assistant](https://github.com/Love4yzp/Online-Voice-Assistant)：Reachy Mini 无线版语音对话与声音互动，带唤醒词、Web 调试台和动作编排
- [rebot-b601-102-record-demo](https://github.com/Love4yzp/rebot-b601-102-record-demo)：7 轴机械臂主从示教、动作录制、循环回放与急停锁定的 Web 控制台
