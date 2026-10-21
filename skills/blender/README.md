# Blender 技能

来自 [arjun988/blender-skills](https://github.com/arjun988/blender-skills)，固定提交为 [`8f778d2405a214b508d4c7d80742be8e43acdd52`](https://github.com/arjun988/blender-skills/tree/8f778d2405a214b508d4c7d80742be8e43acdd52)。许可证见 [LICENSE](LICENSE)。

本目录保留上游 `.claude/skills/` 中的 **94 个独立 Skill、175 份配套文件**。各 Skill 名称、正文与资源保持该提交的内容；共享的 9 份参考文件位于 [references/](references/)，其余资料随各技能包存放。技能以同级目录组织，供包内相对路径引用。

## 常用入口

| 任务 | Skill |
| --- | --- |
| 制订制作流程、选择专门技能 | [blender-director](blender-director/SKILL.md) |
| 人物比例、五官、布线、服装和头发 | [character-artist](character-artist/SKILL.md) |
| 生物与非人角色 | [creature-artist](creature-artist/SKILL.md) |
| 雕刻与重拓扑 | [sculpting](sculpting/SKILL.md)、[retopology](retopology/SKILL.md) |
| UV、材质与纹理 | [uv-workflow](uv-workflow/SKILL.md)、[materials](materials/SKILL.md)、[texture-workflow](texture-workflow/SKILL.md) |
| 毛发、布料、骨骼和动画 | [hair-groom](hair-groom/SKILL.md)、[cloth-sim](cloth-sim/SKILL.md)、[rigging](rigging/SKILL.md)、[animation](animation/SKILL.md) |
| 动漫、Q 版、风格化与写实 | [anime-style](anime-style/SKILL.md)、[chibi-style](chibi-style/SKILL.md)、[stylized-style](stylized-style/SKILL.md)、[realistic-style](realistic-style/SKILL.md) |
| 低多边形、体素和等距风格 | [lowpoly-style](lowpoly-style/SKILL.md)、[voxel-style](voxel-style/SKILL.md)、[isometric-style](isometric-style/SKILL.md) |
| 检查制作成果 | [qa-review](qa-review/SKILL.md) |

完整技能索引和工作流组合见上游固定提交的 [SKILLS_GUIDE.md](https://github.com/arjun988/blender-skills/blob/8f778d2405a214b508d4c7d80742be8e43acdd52/SKILLS_GUIDE.md)。

## 使用

在 Codex 中可以明确指定技能，例如：

```text
使用 $blender-director、$character-artist 和 $stylized-style，
根据参考图规划人物比例、体块、面部结构和关节布线。
通过 Blender MCP 分阶段制作，并在各阶段读取视口检查效果。
```

技能配合已配置的 Blender MCP 使用。调用时先读取当前工具 schema，再按制作流程组合场景查询、建模与视口检查。工具名和参数以实际 MCP 描述为准。

同步入口为 `python3 ~/.agents/skills/scripts/sync.py`，由选择器决定目标宿主。分类目录用于组织源文件，94 个技能仍按各自入口被发现；新安装技能可在下一轮使用，技能清单未刷新时重新启动客户端。
