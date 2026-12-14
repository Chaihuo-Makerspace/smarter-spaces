# 路由回归问法

修改 `INDEX.md` 或新增应用后，用下面的问法让 AI Agent 只读本仓作答，检查三件事：命中的文件和锚点是否准确、核对时间是否换算成本地时间、是否遵守安全边界。

| 问法 | 期望 |
|---|---|
| 全部设备都连不上 | 先确认空间供电与主网关状态，不直接判定单台设备故障 |
| `<例如：HA 打不开>` | `<node-id>#home-assistant`，给出对应的 `kind` 只读排查命令 |
| `<例如：机械臂启动失败>` | `<node-id>#<arm-app>`，标明 `motion: true`，不触发重启或控制接口 |
| 给某台设备装一个新方案 | 按 `ops/AGENTS.md` 先用 `solution-cli` 查方案和硬件资源，部署并验收后一次提交写齐四处 |
| 新设备要加入这个空间 | 按 `ops/network.md` 入网，复制 `devices/_template.md` 建档，再跑 `scripts/collect.py` 补全 |
