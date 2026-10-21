# Agents

个人全局 Agent 工作空间：统一管理技能、工作站能力和 Codex 全局规则。

| 目录 | 职责 |
| --- | --- |
| [skills/](skills/README.md) | 按类别组织的自管技能与用途清单，包括工作站、工程、设计和 Blender 制作能力 |
| [workstation/](workstation/README.md) | macOS 期望配置、能力探测、组件部署和验证 |
| [codex/](codex/) | Codex 全局规则与能力导航，部署到 `~/.codex` |

## 安装和使用

```sh
git clone https://github.com/zhouycheng/agents.git ~/.agents
cd ~/.agents/workstation
bin/workstation check
bin/workstation inventory refresh
bin/workstation inventory status
```

先读取差异，再按用户明确决定部署对应组件并验证。工作站入口为 `~/.agents/workstation/bin/workstation`，支持 `check`、`inventory refresh|show|status|overview|find|export`、`apply codex|shell|android|gui` 和 `verify`。

技能在 `~/.agents/skills/<分类>/<技能名>/` 维护。需要向已安装宿主同步时，在交互式终端运行 `python3 ~/.agents/skills/scripts/sync.py`，选择目标宿主；脚本递归发现技能包，建立逐项链接，并重定向本仓库已移动技能的链接。宿主真实目录和文件按原内容保留。

## 维护边界

Git 根目录只在 `~/.agents/`；所有模块都是普通目录。工作站声明只在 `workstation/macos/manifest/` 维护。本机观察结果保存在 `~/.local/state/env/`，凭据、缓存、插件和聊天记录由宿主管理。

`AGENTS.md` 管本仓库维护，`codex/AGENTS.md` 管部署给 Codex 的全局行为。工作站技能执行前定位 `~/.agents/workstation` 并读取其规则。

## 能力导航与维护

从 [Codex 能力导航](codex/environment/INDEX.md) 找到任务入口；版本和实际安装状态通过本机 inventory 及具体工具核验。

新会话读取 `~/.local/state/env/overview.md`，通过 `inventory find` 查询明细。恢复候选与安装顺序见 [开发环境恢复](workstation/RECOVERY.md)。本机私有配置使用仓库外的 `~/.config/agents/private.json`，用户路径以 `/Users/User` 展示，运行时从 `$HOME` 展开。

文档按 [no-negative-echo](skills/writing/no-negative-echo/SKILL.md) 整理，以当前目标、职责和操作事实组织内容。修改技能时同时核对引用文档、调用示例和依赖入口；工作站声明变更后按对应组件验证。

```sh
# 在 ~/.agents 执行
python3 -m unittest discover -s skills/scripts -p 'test_*.py'
python3 -m unittest discover -s skills/agent-workflows/skill-doctor/scripts -p 'test_*.py'
python3 -m unittest discover -s workstation/scripts -p 'test_*.py'
python3 -m unittest discover -s skills/agent-workflows/work-delivery-log/scripts -p 'test_*.py'
python3 -m unittest discover -s skills/design-media/chatgpt-imagegen -p 'test_*.py'
python3 workstation/scripts/check_project.py --links
```

技能同步逻辑和非平凡部署逻辑修改分别运行上述对应测试。提交、推送和部署按明确授权执行。

GitHub Actions 在 macOS 上执行技能同步、技能发现与评估、工作站、成果账本和图片工具的隔离测试，并检查 Shell 语法、信息规则、历史和本地链接。测试使用临时目录；工作站测试覆盖受管块边界、资产冲突、权限检查、包声明事务、状态报告与恢复候选。
