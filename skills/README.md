# Agent 技能

每个技能使用独立目录和 SKILL.md，按用途分类。通过 `agentctl` 选择参与同步的宿主，通过 `agentctl skills` 查看目录。

## 宿主同步

`agentctl conflicts` 查看待处理项。删除某个宿主的入口只影响该宿主。链接指向共享源，编辑文件会直接修改共享版本。插件自带内容由宿主管理。

## 维护与验证

```sh
python3 -m unittest discover -s scripts -p 'test_*.py'
python3 -m unittest discover -s agent-workflows/skill-doctor/scripts -p 'test_*.py'
```

按各技能目录中的 LICENSE、LICENSE.txt 或注明的上游许可核对。
