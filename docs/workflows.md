# 日常怎么跟 AI Agent 配合

装好 `solution-cli` 并在你的空间仓库里打开 AI Agent（Claude Code、Codex、Antigravity、OpenClaw 等）后，直接说人话就行，不需要手敲命令参数。

## 1. 刚开始规划，不知道买什么、装什么

> 「我有一间 20 平的工作室，手里有一台 Jetson Orin NX，想加上语音对话和 Home Assistant 灯光控制。帮我查一下还差什么电源和配件，有哪些现成方案能直接装？」

Agent 会调 `solution-cli` 查官方硬件规格、包装里带不带电源、有哪些现成方案，给你列清单和组合建议，不靠猜。

## 2. 新机器通电连上网，登记进仓库

> 「刚把 `studio-j40` 接进局域网，IP 是 192.168.1.20，用户名 ubuntu。帮我建档，只读拉一遍系统、磁盘和正在跑的服务写进 `devices/`。」

Agent 会从 `devices/_template.md` 建出 `devices/studio-j40.md`，运行 `scripts/collect.py` 只读拉取系统、磁盘、容器和服务信息，补全文件后再跑 `scripts/validate.py`。

## 3. 装一个新方案

> 「把 Home Assistant 本地语音中枢装到 `studio-j40` 上，先预检一下磁盘和端口有没有冲突，别直接动。」

Agent 会先查设备文件里的磁盘余量和已占端口，再跑 `solution-cli deploy <id> --check` 给你看预检结果。等你确认再部署，测通功能后把新应用写回 `devices/studio-j40.md` 和 `devices/INDEX.md`。

## 4. 现场出问题，安全排障

> 「机械臂从臂连不上了，帮我看看日志，先别让它动。」

Agent 读 `devices/INDEX.md` 定位到对应机器，看到 `motion: true` 就只查日志、串口和 `solution-cli` 里的芯片已知坑，不会碰电机控制接口，也不会擅自重启带机械动作的服务。

## 5. 换人接手或出差交接

> 「下周换同事来管这间工作室，帮我把现在没解决的问题、哪台能远程重启、哪台必须现场确认，整理一份交接。」

Agent 一次读完 `devices/*.md` 和 `log/*.md`，把当前故障、安全边界和未完待办整理出来。

## 常用脚本

平时交给 Agent 跑即可，也可以自己手动执行：

```bash
# 并行只读采集所有已登记设备（结果写进系统临时目录，不进 Git）
uv run scripts/collect.py

# 只采集单台设备
uv run scripts/collect.py --target <node-id>

# 提交前校验 devices/ 与 log/ 的格式和引用
uv run scripts/validate.py
```

本机没有 `uv` 但装了 `pyyaml` 时，把 `uv run` 换成 `python3`。
