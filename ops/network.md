# 网络与节点入网

记录这个空间的局域网与覆层网络（如 NetBird、Tailscale、WireGuard）访问规则。复制模板后，按你的实际网络把 `<占位符>` 替换成真实拓扑（控制台地址、组名、权限策略可写，setup key、API token 和密码不写入仓库）。

## 本空间网络概况（复制模板后填写）

- 局域网段：`<例如：192.168.1.0/24>`
- 主网关：`<例如：192.168.1.1>`
- 覆层网络方案：`<NetBird / Tailscale / WireGuard / 仅局域网>`
- 覆层控制台与组名：`<例如：https://... ，组名 ...>`
- 跳板机（可选）：`<例如：space-gateway，用于覆层单点断连时走局域网跳入>`

## 通用经验

- 优先直连覆层 IP，不依赖 MagicDNS 域名。部分 Linux 节点开启覆层 DNS 接管后会改写 `resolv.conf`，导致普通域名解析失败；部分局域网透明 DNS 也会劫持私有域名。
- 覆层控制面故障不等于数据面中断。已建立的直连隧道在控制面离线时往往仍可连通，客户端显示异常时先测一次 `ssh`。
- 节点名与设备卡 `id` 保持一致。不要依赖系统默认 hostname（多台同型号开发板常共用同一个默认 hostname）。

## 节点连不上排查顺序

确认空间已通电后，按顺序查：

1. 本机覆层客户端是否在线（如 `netbird status` / `tailscale status`）。
2. 目标节点状态：查看是直连、中继还是离线，以及最后在线时间。
3. 全部节点同时断连：先查空间供电，再查主网关与上行链路（宽带 / 4G / 5G / Starlink）。
4. 仅单台断连：如果有同局域网在线的跳板机（写在 `devices/<id>.md` 的 `access.fallback.jump`），走跳板切到局域网 IP：
   `ssh -J <jump-target> <user>@<access.lan.ip>`
   连上去后检查该机自身的网络和覆层客户端服务状态。
5. 仍无法恢复：记录到该设备卡的 `issues`，等现场人员处理。

## 新设备入网

新机在入网前无法远程连接，第 1 步由现场人员在设备上执行：

1. 安装并登录你的覆层网络客户端（setup key / auth key 从维护人获取，不写进仓库）。
2. 在覆层控制台把节点命名为与设备卡一致的 `<node-id>`，放入对应访问组。
3. 复制 `../devices/_template.md` 为 `../devices/<node-id>.md`，至少填好 `id`、`access.user` 和 IP，并在 `../devices/INDEX.md` 增加一行。
4. 首次 SSH 前由现场在目标机执行 `ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` 报出指纹，确认一致后再执行 `ssh -o StrictHostKeyChecking=accept-new <target> true`。
5. 运行 `uv run scripts/collect.py --target <node-id>` 采集事实，补齐设备卡后提交。

## 升级覆层客户端

升级 NetBird 等客户端时，不要重复运行会清空状态目录（如 `/var/lib/netbird`、`/etc/netbird`）的全新安装脚本，否则设备会生成新身份和新 IP，导致已有配置全部失效。优先使用包管理器或官方包原地升级再重启服务。

如果节点 IP 确实变更，及时更新 `../devices/<node-id>.md` 的 IP 字段，并同步更新维护人本机 `~/.ssh/config`。
