---
name: sync-agent-skills-repo
description: 使用 agentctl 在本机管理用户 Skill 的同步对象、单端排除、版本恢复与冲突处理。
agent_created: true
---
# 共享 Skill

先读 `~/.agents/skills/README.md`。运行 `agentctl status` 查看参与同步的宿主，`agentctl skills <宿主>` 核对单端状态。用户指定同步对象时用 `agentctl targets` 并列出全部需要保留的宿主。

通过 `agentctl sync` 触发同步，检查 `agentctl conflicts`。使用 `agentctl diff <技能> <来源一> <来源二>` 查看差异。按用户选择执行 `agentctl resolve <技能> <保留来源> <当前标识>`。版本变化时重新确认。

单端移除使用 `agentctl exclude <宿主> <技能>`，恢复使用 `agentctl include <宿主> <技能>`。核对各宿主的实际可用性，并保留未授权的本地内容。提交和推送分别按用户授权执行。
