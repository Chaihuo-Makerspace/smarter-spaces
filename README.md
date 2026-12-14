# Smarter Spaces

A Git + Markdown + AI Agent template for building and running any smart physical space (room, studio, lab, boat, or vehicle), paired with [`solution-cli`](https://www.npmjs.com/package/@seeed-studio/solution-cli).

用 Git、Markdown 和 AI Agent 管理房间、工作室、船或车这类物理空间里的设备与智能方案。这套结构从柴火基地车 0 号（[mcv.chaihuo.org](https://mcv.chaihuo.org)）的实际维护经验里抽出来：设备现状记在本仓，硬件选型与方案部署交给 `solution-cli`，平时直接跟 Agent 对话完成建档、装机、排障和交接。

## 3 步用起来

1. 点右上角 **Use this template** 建你自己的仓库（建议选 Private，方便记内网 IP；密码和密钥依然不要进仓）。
2. 给你的 AI Agent 装上 `solution-cli`（支持 `claude`、`codex`、`antigravity`、`workbuddy`、`codebuddy`）：
   ```bash
   npx -y --registry=https://registry.npmjs.org/ @seeed-studio/solution-cli@latest install --agent <your-agent-id> -y
   ```
   没有 Node.js 时可用独立脚本（Linux / macOS）：
   ```bash
   curl --compressed -fsSL https://sensecraft-statics.seeed.cc/solution-app/engine/install.sh | sh -s -- --with-content
   ```
3. 克隆你的仓库，打开 AI Agent 直接聊：
   - 「我有一间工作室和一台 Orin NX，想加语音和 Home Assistant，帮我查还差什么配件、有哪些现成方案」
   - 「刚把 `studio-j40` 接进局域网，帮我建档并只读采集现状」
   - 「把 Home Assistant 本地语音中枢装到 `studio-j40`，先预检别直接动」
   - 「机械臂从臂连不上了，只读查下日志，别让它动」

## 文档导航

- [日常怎么跟 Agent 配合与脚本用法](docs/workflows.md)
- [参考硬件（reComputer / reCamera / 机器人等）、现成方案与实机案例](docs/hardware-and-solutions.md)
- [AGENTS.md](AGENTS.md)：给 AI Agent 的顶层规则与安全红线

## 目录结构

```text
.
├── AGENTS.md        # AI Agent 分工、solution-cli 路由与安全红线
├── docs/            # 给人看的指南：对话示例、参考硬件与方案案例
├── devices/         # 每台设备一份现状卡（YAML + Markdown）与索引
├── ops/             # solution-cli 命令、SSH 上机规范与网络排障手册
├── log/             # 排障经过、现场结论与交接待办
└── scripts/         # 只读 SSH 采集脚本（collect.py）与离线校验脚本（validate.py）
```

## 许可

[MIT](LICENSE)
