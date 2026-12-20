# 本机私有配置

按组件需要在仓库外的 `~/.config/agents/private.json` 配置以下字段，文件权限设为仅当前账号可读写（`0600`）。

| 字段 | 用途 |
| --- | --- |
| `connections` | 本机服务的连接参数 |
| `credentials` | 认证字段或凭据存储引用 |
| `paths` | 组件需要的本机路径 |

[Codex with ChatGPT](../../skills/coding/codex-with-chatgpt/SKILL.md) 使用已被 Git 忽略的 `~/.codex/environment/local.md` 记录本机安装路径。凭据仍存放在仓库外。

恢复说明只列出待补字段和核验方式。路径展示遵循[隐私与路径](../AGENTS.md#隐私与路径)。
