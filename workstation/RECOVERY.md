# 开发环境恢复

本机环境概览帮助 Agent 定位能力；恢复清单保存软件来源、观察版本与受管配置入口。`macos/manifest/Brewfile` 记录长期安装意图，`macos/manifest/recovery.json` 保存经过审阅的恢复候选。

## 更新恢复候选

在 `~/.agents/workstation` 执行：

```sh
bin/workstation inventory refresh
bin/workstation inventory export > macos/manifest/recovery.json
bin/workstation inventory export --format markdown
```

核对每项的 `confirmed`、`status`、来源和版本策略。自动刷新更新仓库外的概览与索引；恢复导出由维护者按需执行并审阅。观察到的直接安装包可形成候选，包管理器的依赖随安装解析。安装来源待补充的应用保留软件名称、观察版本和人工恢复状态。

导出中的命令使用参数数组保存；`可自动恢复` 表示具有明确安装入口。实际执行按用户选择的软件和组件进行。

## 基础工具

1. 恢复本仓库到 `~/.agents`。
2. 使用 `xcode-select --install` 安装 Command Line Tools。
3. 按 [Homebrew 官方安装说明](https://brew.sh/) 安装 Homebrew，确认可执行入口。
4. 按恢复清单准备构建工具与包管理器。

## 语言运行时与 SDK

- 按 [uv 官方安装说明](https://docs.astral.sh/uv/getting-started/installation/) 准备 uv，再安装清单中的 Python 版本及选定工具。
- 按 [Rustup 安装入口](https://rustup.rs/) 准备 Rustup，再安装选定工具链；清单中标记 `default` 的版本包含设置默认工具链的后续命令。
- 全局 npm、Cargo 和 Ruby gem 按对应运行时恢复；系统提供的 Python 包保留人工处理状态。
- 安装 Android Studio、Android CLI 与 Flutter；用 `sdkmanager` 恢复选定 SDK 组件。核对当前工具模板和校验值后，按 Android / Flutter 技能完成准备与验证。
- Xcode、商店应用及宿主应用按安装渠道恢复；账号登录和许可在本机完成。

一般 Homebrew 软件按安装渠道恢复，观察版本供复核。运行时与 SDK 条目保留 `version_requirement` 或组件标识；安装后核对要求，固定模板版本以 manifest 为依据。宿主提供的运行时由宿主恢复，其来源在索引中单独记录。

## 受管配置

根据已选择的组件逐项执行：

```sh
bin/workstation apply codex
bin/workstation apply shell
bin/workstation apply android
bin/workstation apply gui
```

模板通过当前账号的 `$HOME` 生成路径。展示路径中的 `/Users/User` 是可移植表达。本机连接参数、凭据和账号资料在仓库外的 `~/.config/agents/private.json` 或组件认可的凭据存储中配置；项目只保存字段定义和用途。

WorkBuddy 记忆及其他宿主私有数据由宿主管理，恢复时沿用对应宿主的机制。

## 宿主、技能与验证

安装相应 Agent 宿主后，在交互式终端选择技能同步目标：

```sh
python3 "$HOME/.agents/skills/scripts/sync.py"
bin/workstation verify
bin/workstation inventory refresh
bin/workstation inventory status
```

先读 `~/.local/state/env/overview.md`，再通过 `inventory find` 定向查询。软件已安装、命令在当前进程可发现，以及组件实际可用分别核验。系统代理的连接方式和开关由用户本人操作。

## 信息检查

```sh
python3 scripts/check_project.py --links
python3 scripts/check_project.py --history
```

检查使用 Gitleaks 与项目路径、地址规则。公开协议常量按 `macos/manifest/privacy-policy.json` 的具体来源和用途核验。报告输出规则标识、文件位置和数量；测试、概览、导出与历史候选均按相同规则复核。

## 历史审阅

从仓库根目录为每次审阅选择一个新的外部目录：

```sh
python3 workstation/scripts/prepare_history.py "$HOME/.local/state/agents-history-review/<审阅标识>"
```

脚本生成独立镜像、审阅检出和提交映射，并将当前公开文件覆盖到审阅检出以运行测试。公开历史的作者、提交者使用 `User <User@example.invalid>`；第三方许可署名和软件来源保留原用途。新提交沿用这一公开身份。

审阅范围包括当前文件、全部受控历史、引用、现有本地提交及测试结果。审阅通过后替换正式历史；远端更新按单独授权执行。其他检出和托管端旧引用需要一并处理，操作依据见 [git-filter-repo 官方说明](https://github.com/newren/git-filter-repo/blob/main/Documentation/git-filter-repo.txt)。
