# mf-free-sub

自动更新的免费节点 Clash / mihomo 订阅。每 6 小时由 GitHub Actions 抓取 5 个公开免费源，去重、TCP 健康预筛后生成配置，自动提交回本仓库。

## 订阅地址（手机客户端用）

智能模式（国内直连，国外走代理）：

```
https://raw.githubusercontent.com/290141937/mf-free-sub/main/mf-clash-smart.yaml
```

```
https://fastly.jsdelivr.net/gh/290141937/mf-free-sub@main/mf-clash-smart.yaml
```

全局模式（全部走代理）：

```
https://raw.githubusercontent.com/290141937/mf-free-sub/main/mf-clash-global.yaml
```

```
https://fastly.jsdelivr.net/gh/290141937/mf-free-sub@main/mf-clash-global.yaml
```

两条地址内容相同，`jsdelivr` 在国内一般更易访问；若其中一条失效就换另一条。

## 客户端导入

- **CMFA（ClashMetaForAndroid，推荐）**：配置 → 新建配置 → 从 URL 导入 → 粘贴上面的地址 → 保存并选中。
- **FlClash**：配置 → 添加配置 → 从 URL 导入 → 粘贴地址。
- 导入后在客户端的订阅设置里把“自动更新”设为 6 小时或 12 小时，之后手机无需再手动导入。

## 生成的配置包含

- `AUTO`：`url-test` 组，手机会每 10 分钟自动测延迟、切换最快可用节点。
- `SMART`：智能分流，国内域名直连，Google/YouTube/GitHub/OpenAI/Telegram 等走代理。
- `GLOBAL_SELECT`：全局模式下使用，可选任一节点或 DIRECT。
- DNS 为 fake-ip，未使用 GeoIP 数据库，手机端无需额外 mmdb 文件。

## 说明

- 节点全部来自公开免费订阅源，稳定性和速度无法保证，仅适合临时或轻量使用。
- 仓库内 `meta.json` 记录最近一次生成时间、各源抓取数量和可用节点数。
- 想增加/修改订阅源或规则：改 `scripts/build.py` 的 `SOURCES` 或 `scripts/rules.json`，提交后 Actions 会自动重跑。
