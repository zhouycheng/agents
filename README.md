<p align="center"><strong>我的 Agent 工作空间</strong></p>

<p align="center">
  <img src="docs/visuals/agents.svg" alt="蓝色线条画的小机器人正在读技能手册，右侧写着 Agents" width="100%">
</p>

<p align="center">
  <a href="skills/"><img src="https://img.shields.io/badge/Agent_Skills-SKILL.md-1649D8" alt="Agent Skills · SKILL.md"></a>
  <a href="codex/AGENTS.md"><img src="https://img.shields.io/badge/Codex-AGENTS.md-16836C" alt="Codex · AGENTS.md"></a>
  <br>
  <a href="#常用技能">常用技能</a> ·
  <a href="#技能复用">技能复用</a> ·
  <a href="#codex-规则">Codex 规则</a> ·
  <a href="#本地检查">本地检查</a>
</p>

这里收集了我在开发、设计和写作时用到的 [Agent 技能](skills/)和 [Codex 全局规则](codex/AGENTS.md)。每个技能都有独立的目录，打开其中的 `SKILL.md` 就能了解它适合什么任务、需要哪些工具，以及如何检查结果。

## 常用技能

- [No Negative Echo](skills/writing/no-negative-echo/SKILL.md) 把讨论记录整理成面向读者的说明，保留最终决定和影响使用的限制。
- [MCP Builder](skills/coding/mcp-builder/SKILL.md) 指导你把现有 API 封装成 Agent 可以调用的工具，并设计测试用例。
- [Logo Design](skills/design-media/logo-design/SKILL.md) 从设计需求出发构思标志，检查缩小、反色和单色显示时的辨识度。
- [Docling](skills/documents/docling/SKILL.md) 从 PDF 中提取正文和表格，转换成 Markdown 等格式。
- [draw.io](skills/documents/drawio-skill/SKILL.md) 根据文字描述绘制可编辑的流程图和架构图。
- [Update Skill](skills/agent-workflows/update-skill/SKILL.md) 介绍如何编写自己的 `SKILL.md`，以及如何组织示例、脚本和参考资料。

## 技能复用

如果你的 Agent 支持从本地目录加载技能，可以先试试 [No Negative Echo](skills/writing/no-negative-echo/)。

1. 阅读 [SKILL.md](skills/writing/no-negative-echo/SKILL.md)，了解它适合处理哪些文字、哪些事实需要保留。
2. 将整个 `no-negative-echo` 目录复制到 Agent 的技能目录，保留 `scripts/` 和 `references/` 等子目录。
3. 在新会话中点名使用这个技能，试着让 Agent 把一段会议记录改成帮助文档。

> 用 No Negative Echo 把这段会议记录写成一句给用户看的帮助说明。我们讨论了几种报表格式，最后选定 PDF 作为默认格式。只有管理员有导出权限。

一句话就能交代清楚权限和默认格式。**只有管理员可以导出报表，默认格式为 PDF。**

其他技能可能依赖额外的命令行工具或外部服务，使用前请查看各自的说明。复用或分发第三方技能时，请核对对应目录中的 `LICENSE`、`LICENSE.txt` 或上游许可说明。

## Codex 规则

- [全局规则](codex/AGENTS.md)适用于我参与的各个项目。例如，改代码前先核对工作区差异，交付时说明实际验证了什么。
- [本机能力导航](codex/environment/INDEX.md)列出查找工具和排查环境的入口。借用这份导航时，按自己的环境替换工具、路径和命令。
- [仓库维护规则](AGENTS.md)说明如何修改本仓库的文件、检查差异和验证技能。

## 本地检查

修改仓库后，可以用 [检查脚本](scripts/check_project.py) 查找失效的 Markdown 本地链接、个人目录路径、网络地址和可能泄露的凭据。安装 Python 3.9 或更高版本及 Gitleaks 后，在仓库根目录运行以下命令。

```sh
python3 scripts/check_project.py --links
```

加上 `--history` 可同时扫描 Git 历史中的隐私信息和凭据。
