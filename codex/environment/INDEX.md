# 本机能力导航

新会话先读取 `~/.local/state/env/overview.md`，了解系统、主要运行时、SDK、宿主和配置状态。明细保存在同目录的 `inventory.json`，按软件名称、路径和来源查询：

```sh
~/.agents/workstation/bin/workstation inventory status
~/.agents/workstation/bin/workstation inventory find Python --json
```

`status` 实时核对观察时间、配置摘要和分来源状态。超过 12 小时、配置变化或采集为 `unknown` 时，运行 `inventory refresh`。命令的安装来源、当前进程可发现状态和实际核验结果分别记录；任务使用前定向核验依赖能力。

| 任务 | 说明 |
| --- | --- |
| 开发工具、Android/Flutter 和 Codex 集成 | [development.md](development.md)（能力入口与核验流程） |
| 文档、PDF、表格 | [documents.md](documents.md) |
| 公开研究 | [research.md](research.md) |

受管探测目标在 `~/.agents/workstation/macos/manifest/capabilities.json`，长期安装意图在 `Brewfile`。恢复候选由 `inventory export` 输出，恢复流程见 [恢复说明](../../workstation/RECOVERY.md)。本机私有配置存放在仓库外的 `~/.config/agents/private.json`；概览、索引及导出中的用户路径统一显示为 `/Users/User`。回答中的本机来源以 `~` 路径文本引用，例如 `~/.local/state/env/overview.md`；完整输出及 Markdown 链接目标按[全局规则](../AGENTS.md#九身份与路径输出)复核。
