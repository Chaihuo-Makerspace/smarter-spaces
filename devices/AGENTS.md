# devices：空间设备现状

一台设备一个文件 `<id>.md`。frontmatter 存结构化事实（供脚本和 Agent 解析），正文写用途、操作要点和踩过的坑。先读 `INDEX.md` 定位，再打开命中的设备文件。

## 读取与回答

- 记录即答案。设备可能离线或按需通电，先按文件回答，并说明「截至 `verified_at`」（将 UTC 换算成本地时间）。只在需要实时确认且设备在线时上机。
- 批量读，不串行循环。查询全局状态、清单或排查范围不明时，用一条命令一次读完 `devices/AGENTS.md`、`devices/INDEX.md` 和命中的设备文件，避免多轮串行读文件拖慢回复。
- 用 `expect` 和 `state` 组合判断是否异常：`expect: 按需` 且 `state: inactive` 属于正常；`expect: 常驻` 且非 `running` 才算故障；`expect: 待标注` 且非 `running` 时，说明未标注是否应常驻、可能异常，并给出只读排查入口。
- 指向具体应用时用锚点，如 `room-hub.md#home-assistant`。
- 写着「待补」的字段代表未知，如实说不知道，不猜不编。
- 查某个应用以前怎么坏、怎么修的，去 `log/` 搜包含该设备 ID 或应用锚点的记录。

## 更新

- 只写现在，直接覆盖旧值；历史改动看 `git log -p devices/<id>.md`。
- `state` 只在上机核对后更新；`verified_at`（UTC）只在整台复采后更新。只核对单个应用时更新该应用的 `state`，核对时间写进提交说明。
- 别人转述的变化（如「修好了」「换了硬件」）先写进 `issues` 或正文，注明来源和日期，不直接改 `state`，上机核对后再更新。
- `issues` 每条以 `<app>:` 或 `主机:` 开头。问题解决并核对后删掉该条，提交说明里写对应的 `log/` 记录路径。
- 新增应用一次提交写齐四处：frontmatter `apps` 加一项，正文 `## 应用` 下加同名 `###`，`INDEX.md` 路由表补说法，`ROUTES-TEST.md` 补一句问法。
- 新增设备先按 `../ops/network.md` 入网，再复制 `_template.md` 改写，确保文件名、`id`、SSH 别名和覆层网络主机名一致，然后加入 `INDEX.md`。
- 路径写进 `dir`、`dormant` 或 `note`，家目录用 `~/`。不写入密码、token、API Key 或容器环境变量。
- 修改完成后运行 `uv run scripts/validate.py` 校验通过再提交。

## 字段取值

`install`（怎么装的）：

| 值 | 含义 | 判据 |
|---|---|---|
| `solution` | 通过 `solution-cli` 部署 | 用 `solution-cli deploy` 安装，建议同时填 `solution` 字段记录方案 ID |
| `compose` | 手工 docker compose | 直接用 compose 文件部署；若与某个 SenseCraft 方案同源，可填 `solution` 字段备注 |
| `1panel` | 面板应用商店 | 目录在面板 apps 目录下 |
| `daemon` | 独立守护进程 | 自建 systemd unit 运行本地程序 |
| `vendor` | 第三方安装器 | 厂商脚本或包管理器安装（如 Ollama），按厂商方式升级卸载 |

`expect` 取值：`常驻`、`按需`、`停用`、`待标注`。
`state`（核对时刻）取值：`running`、`restarting`、`exited`、`failed`、`inactive`。
`accepted`：仅在业务验收通过后填写日期（`YYYY-MM-DD`）。

`kind` 决定怎么操作（`<h>` 取 `unit` 字段，缺省为应用 id；`<dir>` 取 `dir`；compose 文件取 `compose_file`，缺省 `docker-compose.yml`）：

| kind | 看状态 | 看日志 | 重启 |
|---|---|---|---|
| `systemd` | `systemctl status <h>` | `journalctl -u <h> -n 100` | `sudo systemctl restart <h>` |
| `systemd-user` | `systemctl --user status <h>` | `journalctl --user -u <h> -n 100` | `systemctl --user restart <h>` |
| `compose` | `docker compose -f <dir>/<compose_file> ps` | 同上 `logs --tail 100` | 同上 `up -d` |
| `systemd->compose` | 先看 systemd unit，再看 compose 容器 | 两处都看 | 重启 systemd unit |
| `1panel` | 同 `compose` | 同 `compose` | 优先在面板操作 |
| `process` | `pgrep -af <h>` | 看启动脚本指定的日志 | 按正文写的启动方式 |

`motion: true` 的应用会驱动机械臂、机器人或其他物理执行机构（重启、回放、上电回零都可能产生动作）。默认只读排查，重启和任何控制操作前必须由现场确认安全。

`sudo_nopass: false` 或缺失的设备，`sudo` 命令不能非交互执行，先说明原因并把命令交给现场维护者执行。

## 其他字段

- 应用可选字段：`solution`（对应的 `solution-cli` 方案 ID）、`unit`（systemd unit 名与应用 id 不同时）、`compose_file`、`ui`（给人打开的入口，如 `http://<ip>:8080`）、`motion`。
- `platform`：基础运行组件（如 `docker`、`netbird`、`tailscale`），不在 `apps` 重复列出。
- `dormant`：磁盘上有部署文件但未运行的目录，防止误当在用或误删；确认废弃后删目录并移除该条。
- `issues`：当前未解决的问题，解决后删掉，过程记进 `log/`。
