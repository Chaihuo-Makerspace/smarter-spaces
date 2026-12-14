---
id: space-node-1
role: 边缘主机 / IoT 网关 / 语音终端
verified_at: 2026-01-01T00:00Z
hostname: ubuntu
hardware:
  product: <产品型号，可用 solution-cli product search 核对>
  cpu: <核数与架构>
  ram_gib: 8.0
  storage: <磁盘类型与容量>
  root_used_pct: 25
  mac: 00:00:00:00:00:00
os:
  distro: Ubuntu 22.04
  kernel: 5.15.0
access:
  user: <ssh-user>
  sudo_nopass: false
  lan:
    iface: eth0
    ip: 192.168.1.10
  overlay:
    provider: netbird        # netbird | tailscale | wireguard | none
    ip: 100.64.0.10          # 没有覆层网络时可删掉整个 overlay 块
  fallback:                  # 可选：覆层断连时经哪台主机跳板访问内网 IP
    jump: space-gateway
runtime:
  docker: 27.0.0
  python: 3.12.0
platform:
  - docker
apps:
  example-app:
    install: solution        # solution | compose | 1panel | daemon | vendor
    solution: <solution-id>  # 通过 solution-cli 安装或同源时填写，否则省略
    kind: compose            # systemd | systemd-user | compose | systemd->compose | 1panel | process
    expect: 常驻             # 常驻 | 按需 | 停用 | 待标注
    state: running           # running | restarting | exited | failed | inactive
    accepted: 2026-01-01     # 仅在业务验收通过后填写，否则省略
    dir: ~/example-app
    ports:
      - 8080
    ui: http://192.168.1.10:8080/
    note: 一句话说明用途与关键绑定设备
    motion: false            # 会驱动机械臂/机器人/执行机构时设为 true
dormant: []
issues: []
---

# space-node-1 · 节点用途简称

## 用途

写清这台设备在这个空间里负责什么、谁在用。

## 应用

### example-app

- 服务于：具体场景或任务
- 怎么用：打开入口、常用只读查看命令
- 坑：现场踩过的注意事项

## 坑

记录这台主机本身的供电、散热、外设或网络注意事项。
