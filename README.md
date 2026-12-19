# Agents

本机 Agent 共享资源。通过 `agentctl` 管理已接入的宿主和同步范围。

| 目录 | 用途 |
| --- | --- |
| [skills](skills/README.md) | 用户维护的 Skill 与使用说明 |
| [codex](codex/AGENTS.md) | Codex 规则和[能力导航](codex/environment/INDEX.md) |
| scripts | 链接检查和隐私校验 |

## 使用

```sh
agentctl status
agentctl skills
agentctl conflicts
agentctl mcp
```

凭据、同步历史和宿主授权保存在仓库外。按 [维护规则](AGENTS.md) 核对修改。提交前执行 `python3 scripts/check_project.py --links`。
