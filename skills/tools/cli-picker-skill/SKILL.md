---
name: cli-picker-skill
description: Finds local commands with cli-picker when the user wants to browse available CLIs, open a tool group, inspect launch counts, or manage cli-picker groups, visibility and scan sources.
---

# cli-picker

## 查询本机工具

用 `command -v cli-picker` 确认入口，用 `cli-picker --help` 核对当前版本的语法。Agent 查询时优先用以下非交互命令。

| 需求 | 命令 | 结果 |
| --- | --- | --- |
| 找命令 | `cli-picker list ffmpeg` | 按名称和路径做大小写无关的子串匹配。省略关键词可列出全部可见条目 |
| 查看组员 | `cli-picker list --group AI` | 列出组内当前可见的命令及路径 |
| 查看使用次数 | `cli-picker stats --group AI` | 按可执行路径累计通过选择器启动的次数。省略分组选项可看全部可见条目 |
| 排查缺项 | `cli-picker rules` | 查看屏蔽名单、只显示名单和完整分组成员 |

用户只记得用途时，先把用途映射为候选命令名，再搜索。例如“视频转码”可查 `ffmpeg`。列表以制表符分列，同名命令可能对应多个路径。执行前按任务核实目标路径与用法。列表中的 `~/` 表示用户主目录。

查不到时，结合 `command -v`、扫描来源和筛选规则判断。全局屏蔽优先，其次取“只显示”名单和所选分组的交集。统计为零只表示选择器没有记录到该路径的启动。

## 在终端启动

交互选择需要 TTY 和 `fzf`。运行 `cli-picker` 浏览列表，或用 `cli-picker ai` 直接打开 `AI` 组。快捷入口忽略大小写，出现重名时优先精确匹配。分组名与子命令冲突时用 `cli-picker --group "list"`。查询和编辑时沿用 `rules` 中的原名。

回车启动，Esc 退出。用 `cli-picker ai -- --version` 将分隔符后的参数传给选中的程序。Ctrl+G 切组，Ctrl+A 加入或新建分组，Ctrl+D 移出当前组，Ctrl+X 全局屏蔽。

## 按用户要求调整配置

先读 `cli-picker rules`，按命令名修改。改后复查规则和对应列表，区分分组成员与可见成员。

- `cli-picker group add AI codex kimi` 创建分组或追加成员。一个命令可以加入多个组。
- `cli-picker group remove AI kimi` 仅移除该组成员。移除最后一名成员后分组消失。
- `cli-picker hide curl` 和 `cli-picker unhide curl` 对所有同名路径生效。
- `cli-picker only git gh` 替换整个只显示名单。追加时合并原有条目。空参数 `cli-picker only` 会清空该限制。

扫描来源文件位于 `${XDG_CONFIG_HOME:-$HOME/.config}/cli-picker/sources`。每行一个来源，按优先级排列，支持整行 `#` 注释。文件存在时整体替代默认配置。首次追加目录时保留默认的 `path`、`user`、`cargo`、`homebrew` 四行，再按需加入 `go`、`pnpm`、绝对路径或 `~/` 开头的目录。修改后用 `cli-picker list` 核对目标命令和路径。
