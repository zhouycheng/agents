# 本机能力导航

当前会话和项目资料不足以确定工具入口时，按任务查阅。版本与依赖以项目约束和目标进程为准。

| 任务 | 入口 |
| --- | --- |
| 查找本机命令 | [cli-picker](../../skills/tools/cli-picker-skill/SKILL.md) 支持按名称搜索，如 `cli-picker list ffmpeg`。 |
| 排查 macOS Shell 环境 | [macos-shell-env](../../skills/tools/macos-shell-env/SKILL.md) 使用独立的 `dev-env` 项目，从 `dev-env check shell` 开始。 |
| 核对技能宿主与同步冲突 | 运行 `agentctl status` 和 `agentctl conflicts`。Codex 全局规则和本目录通过软链接读取 `~/.agents/codex/` 下的源文件。 |
| 解析文档、制作演示或图表 | [Docling](../../skills/documents/docling/SKILL.md)、[PPTX](../../skills/documents/pptx/SKILL.md)、[draw.io](../../skills/documents/drawio-skill/SKILL.md)。交付前检查保存后的渲染和嵌入资源，媒体需预览音画、字幕与时长。 |
| 网页操作、页面测试与调研 | [browser-use](../../skills/browser-research/browser-use/SKILL.md)、[Playwright CLI](../../skills/browser-research/playwright-cli/SKILL.md)、[research](../../skills/browser-research/research/SKILL.md)。核实原始来源，记录访问日期和证据缺口。 |
| 配置设备私有字段 | 见[本机私有配置](local.example.md)。 |

登录态和凭据交由宿主或工具管理。
