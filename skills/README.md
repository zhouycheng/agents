# Agent 技能

自管技能统一在 `~/.agents/skills/` 按职责分类维护。当前有 **157 个可同步技能包**；技能包内的脚本、参考资料、资源和宿主变体随包维护。

[技能分类](#技能分类) · [宿主同步](#宿主同步) · [问题反馈](https://github.com/zhouycheng/agents/issues)

## 技能分类

| 目录 | 数量 | 用途 |
| --- | ---: | --- |
| [dart-flutter/](dart-flutter/) | 24 | Dart 与 Flutter |
| [coding/](coding/) | 7 | 代码与交付 |
| [writing/](writing/) | 2 | 写作与提示词 |
| [design-media/](design-media/) | 11 | 设计与图像 |
| [documents/](documents/) | 3 | 文档与图表 |
| [browser-research/](browser-research/) | 6 | 浏览器与研究 |
| [agent-workflows/](agent-workflows/) | 5 | Agent 工作流 |
| [workstation/](workstation/) | 5 | 工作站 |
| [blender/](blender/) | 94 | Blender 建模与制作 |

### Dart 与 Flutter

| 技能 | 用途 |
| --- | --- |
| [dart-add-unit-test](dart-flutter/dart-add-unit-test/SKILL.md) | 用 `package:test` 编写和组织单元测试 |
| [dart-build-cli-app](dart-flutter/dart-build-cli-app/SKILL.md) | 构建命令行应用，处理入口结构与退出码 |
| [dart-collect-coverage](dart-flutter/dart-collect-coverage/SKILL.md) | 收集测试覆盖率并生成 LCOV 报告 |
| [dart-fix-runtime-errors](dart-flutter/dart-fix-runtime-errors/SKILL.md) | 抓取运行时堆栈，定位并修复报错行 |
| [dart-generate-test-mocks](dart-flutter/dart-generate-test-mocks/SKILL.md) | 用 mockito 生成外部依赖的 mock 对象 |
| [dart-migrate-to-checks-package](dart-flutter/dart-migrate-to-checks-package/SKILL.md) | 把 `expect` 迁移到 `package:checks` 断言 |
| [dart-resolve-package-conflicts](dart-flutter/dart-resolve-package-conflicts/SKILL.md) | 解决 `pub get` 的包版本冲突 |
| [dart-run-static-analysis](dart-flutter/dart-run-static-analysis/SKILL.md) | 运行 `dart analyze` 和 `dart fix` |
| [dart-setup-ffi-assets](dart-flutter/dart-setup-ffi-assets/SKILL.md) | 用 Native Assets 打包 C/C++ 动态库 |
| [dart-use-doc-examples](dart-flutter/dart-use-doc-examples/SKILL.md) | 在 Dartdoc 中注入外部代码示例 |
| [dart-use-ffigen](dart-flutter/dart-use-ffigen/SKILL.md) | 用 ffigen 自动生成 FFI 绑定 |
| [dart-use-pattern-matching](dart-flutter/dart-use-pattern-matching/SKILL.md) | 使用 switch 表达式和模式匹配 |
| [dart-use-primary-constructors](dart-flutter/dart-use-primary-constructors/SKILL.md) | 使用 Dart 3 主构造函数语法 |
| [dart-write-documentation](dart-flutter/dart-write-documentation/SKILL.md) | 撰写 `///` API 文档注释 |
| [flutter-add-integration-test](dart-flutter/flutter-add-integration-test/SKILL.md) | 配置集成测试，把交互流程固化为用例 |
| [flutter-add-widget-preview](dart-flutter/flutter-add-widget-preview/SKILL.md) | 给 UI 组件添加交互式预览 |
| [flutter-add-widget-test](dart-flutter/flutter-add-widget-test/SKILL.md) | 编写 Widget 组件级测试 |
| [flutter-apply-architecture-best-practices](dart-flutter/flutter-apply-architecture-best-practices/SKILL.md) | 按 UI、逻辑、数据三层组织应用 |
| [flutter-build-responsive-layout](dart-flutter/flutter-build-responsive-layout/SKILL.md) | 用 LayoutBuilder 等做响应式布局 |
| [flutter-fix-layout-issues](dart-flutter/flutter-fix-layout-issues/SKILL.md) | 修复溢出、无界约束等布局错误 |
| [flutter-implement-json-serialization](dart-flutter/flutter-implement-json-serialization/SKILL.md) | 编写 `fromJson`/`toJson` 模型类 |
| [flutter-setup-declarative-routing](dart-flutter/flutter-setup-declarative-routing/SKILL.md) | 用 go_router 配置声明式路由 |
| [flutter-setup-localization](dart-flutter/flutter-setup-localization/SKILL.md) | 初始化 `flutter_localizations` 国际化 |
| [flutter-use-http-package](dart-flutter/flutter-use-http-package/SKILL.md) | 用 http 包请求 REST API |

### 代码与交付

| 技能 | 用途 |
| --- | --- |
| [codex-with-chatgpt](coding/codex-with-chatgpt/SKILL.md) | 用 ChatGPT 辅助规划和评审 Codex 编码任务 |
| [composition-patterns](coding/composition-patterns/SKILL.md) | React 组合模式规范，处理布尔 props 膨胀、组件库设计 |
| [github-actions-deploy](coding/github-actions-deploy/SKILL.md) | 添加或提速 GitHub Actions 容器镜像构建、发布与服务器部署流程 |
| [implement-specs](coding/implement-specs/SKILL.md) | 根据已批准的产品与技术规格实现功能并保持规格同步 |
| [mcp-builder](coding/mcp-builder/SKILL.md) | 构建 Python 或 TypeScript 的 MCP 服务器 |
| [react-best-practices](coding/react-best-practices/SKILL.md) | React/Next.js 性能优化规范（Vercel 工程实践） |
| [tailscale-docker-deploy](coding/tailscale-docker-deploy/SKILL.md) | 判断或完成 Docker 容器化，并通过 Tailscale SSH 部署到 Linux Compose 服务器 |

### 写作与提示词

| 技能 | 用途 |
| --- | --- |
| [no-negative-echo](writing/no-negative-echo/SKILL.md) | 按已确认的目标整理正文、标题、文件名和交付说明，保留必要边界事实 |
| [prompt-optimizer-skill](writing/prompt-optimizer-skill/SKILL.md) | 把草稿提示词改写成可验收的标准结构提示词 |

### 设计与图像

| 技能 | 用途 |
| --- | --- |
| [brandkit](design-media/brandkit/SKILL.md) | 生成品牌手册图板、logo 系统与视觉识别方案 |
| [chatgpt-imagegen](design-media/chatgpt-imagegen/SKILL.md) | 用已授权的图像生成后端制作图片与 GIF/WebP 动图 |
| [design-taste-frontend](design-media/design-taste-frontend/SKILL.md) | 解读需求推断设计方向，产出反模板化的前端界面 |
| [frontend-design](design-media/frontend-design/SKILL.md) | 前端视觉设计指引，避免模板化审美 |
| [gpt-taste](design-media/gpt-taste/SKILL.md) | 高端 UX/UI 与 GSAP 滚动动效工程，强化版式与布局变化 |
| [image-to-code](design-media/image-to-code/SKILL.md) | 先生成并分析设计图，再按图实现高还原度网页 |
| [image-to-psb](design-media/image-to-psb/SKILL.md) | 把图片、插画或 PDF 页还原为分层可编辑的 Photoshop PSB |
| [imagegen-frontend-mobile](design-media/imagegen-frontend-mobile/SKILL.md) | 生成 iOS/Android App 界面概念图与多屏流程 |
| [imagegen-frontend-web](design-media/imagegen-frontend-web/SKILL.md) | 为落地页每个版块单独生成设计参考图 |
| [ip-as-logo](design-media/ip-as-logo/SKILL.md) | 提出 IP 吉祥物方向并生成极简候选图 |
| [minimalist-ui](design-media/minimalist-ui/SKILL.md) | 极简编辑风界面，暖色单色系与扁平 bento 网格 |

### 文档与图表

| 技能 | 用途 |
| --- | --- |
| [docling](documents/docling/SKILL.md) | 把 PDF、DOCX、PPTX、XLSX 等文档转换成 Markdown |
| [drawio-skill](documents/drawio-skill/SKILL.md) | 绘制流程图、架构图、UML、网络拓扑等各类图并导出 |
| [pptx](documents/pptx/SKILL.md) | 创建、读取、编辑 PowerPoint 演示文稿 |

### 浏览器与研究

| 技能 | 用途 |
| --- | --- |
| [browser-use](browser-research/browser-use/SKILL.md) | 通过 CDP 直接控制浏览器，做自动化、抓取、测试和截图 |
| [cross-critique](browser-research/cross-critique/SKILL.md) | 让多个独立方案相互评议，深化有争议的技术决策 |
| [firecrawl](browser-research/firecrawl/SKILL.md) | 通过 Firecrawl CLI 检索网页、提取内容、下载站点 |
| [grill-me](browser-research/grill-me/SKILL.md) | 对想法、方案或决策做逐题压力测试，输出决策简报 |
| [playwright-cli](browser-research/playwright-cli/SKILL.md) | 用 Playwright 自动化浏览器操作与页面测试 |
| [research](browser-research/research/SKILL.md) | 委派多 Agent 调查复杂问题，并返回精炼结论与证据 |

`grill-me` 包内另有 [Claude Code 变体](browser-research/grill-me/claude-code/SKILL.md)，随该包保留。

### Agent 工作流

| 技能 | 用途 |
| --- | --- |
| [lark-wiki](agent-workflows/lark-wiki/SKILL.md) | 查询、归档和维护飞书个人知识库中的资料与主题 |
| [project-manager](agent-workflows/project-manager/SKILL.md) | 项目总管：明确计划、分派岗位会话并跟进交付 |
| [skill-doctor](agent-workflows/skill-doctor/SKILL.md) | 根据真实对话评估 Agent Skills，并提出具体改进建议 |
| [update-skill](agent-workflows/update-skill/SKILL.md) | 创建、更新和完善本仓库中的 SKILL.md |
| [work-delivery-log](agent-workflows/work-delivery-log/SKILL.md) | 共享工作成果记录、历史补录与到期目录归档，供 Codex 与 WorkBuddy 共用 |

### 工作站

| 技能 | 用途 |
| --- | --- |
| [android-flutter-env](workstation/android-flutter-env/SKILL.md) | 核验和准备 Android / Flutter、Gradle Wrapper 环境 |
| [macos-shell-env](workstation/macos-shell-env/SKILL.md) | 部署和排查工作站的受管 zsh 环境 |
| [workstation-audit](workstation/workstation-audit/SKILL.md) | 只读核对工作站配置、能力与本机清单 |
| [workstation-lookup](workstation/workstation-lookup/SKILL.md) | 从任何项目快速读取本机环境清单、判断时效并定向核验；配置维护由统一工作站技能负责 |
| [workstation-provision](workstation/workstation-provision/SKILL.md) | 按明确的配置或安装决定部署工作站组件 |

### Blender 建模与制作

94 个技能覆盖建模、人物、风格、材质、动画、渲染和导出，入口与来源见 [Blender 说明](blender/README.md)。

## 安装

本目录是统一 Agent 仓库的技能模块；Git 根目录为 `~/.agents`，工作站配置和 Codex 全局规则分别位于同级 `workstation/`、`codex/`。

```sh
git clone https://github.com/zhouycheng/agents.git ~/.agents
```

## 宿主同步

在交互式终端运行：

```sh
python3 ~/.agents/skills/scripts/sync.py
```

默认源目录是脚本所在仓库的 `skills/`；可用 `--repo /完整/技能目录` 指定其他来源。脚本递归扫描分类目录，发现 `SKILL.md` 后将该目录作为完整技能包，停止向包内递归。隐藏目录和源目录软链接会被跳过。重名技能包会在写入前报告全部冲突路径。

脚本发现已安装的 TRAE CN、Codex、Claude 和 Gemini 根目录，由用户选择同步目标。宿主按技能名逐项建立软链接，指向源目录中的真实位置。正确链接计入 `Unchanged`；本仓库同名技能的位置发生变化时，原子重定向并计入 `Updated`。真实目录、文件和其他来源的链接保留，列入 `Ignored`。

汇总包含 `Created / Updated / Unchanged / Ignored / Failed / Targets`。检查失败和忽略明细，并核对源文件、链接指向及宿主技能清单。WorkBuddy 按已选技能逐项维护链接。

分类用于组织源文件，技能仍按各自的 `name`、`description` 和 `SKILL.md` 被宿主发现。Codex 会检测技能变化；刷新后在技能清单核对入口，必要时重新启动客户端。

## 维护与验证

在 `~/.agents` 执行：

```sh
python3 -m unittest discover -s skills/scripts -p 'test_*.py'
python3 -m unittest discover -s skills/agent-workflows/skill-doctor/scripts -p 'test_*.py'
```

技能与引用文档在本仓库维护，执行入口以当前 `SKILL.md`、实际脚本和宿主工具为准。

## 许可

按各技能目录中的 `LICENSE`、`LICENSE.txt` 或注明的上游许可核对；Blender 包的来源和固定提交见其目录说明。
