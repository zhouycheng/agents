---
name: migrate-hardcoded-app-config
description: 在 macOS 上把某个应用"硬编码在固定路径"的配置文件，迁移到用户自选的目录（通常是自建缓存目录），同时保证应用功能与外部集成（如 Codex/Claude 的 MCP 连接）不被破坏。适用于用户说"帮我把 XXX 的配置挪到我的缓存目录""这个配置文件能不能不放 Library"这类需求。核心是先做三条重定向探针判定可行性，不能改路径时才用符号链接，并必须做写入穿透验证。
agent_created: true
---

# 迁移硬编码路径的应用配置（macOS）

## 何时使用

用户要求把某个应用的配置文件放到自选目录（缓存目录、项目目录），且该文件的路径由应用代码固定生成。
典型信号：`getUserAppDataDir()`、`~/Library/Application Support/<App>/`、`~/.config/<app>/` 这类由应用推导出来的路径。

**先不要动手复制文件。** 必须按下面的顺序走，否则很容易做出"文件搬走了但应用读不到"的假成功。

## 第一步：查清事实（禁止凭印象）

1. **文件到底存不存在**。用户在截图/描述里看到的文件名，不一定真在磁盘上。
   ```bash
   find "$HOME" -maxdepth 6 -name "<filename>" 2>/dev/null
   ```
   不存在就不能叫"迁移"——只能叫"预先指定落盘位置"。要如实告诉用户。

2. **这份配置被谁读**。这是判断"会不会搞坏外部集成"的唯一依据。
   - 若是**应用内部组件**读写（例如插件运行在宿主进程里），搬它不影响外部连接。
   - 若是**外部客户端**读写，搬它就可能断链。
   - 找到客户端实现后，grep 掉它的配置来源：
     ```bash
     grep -rn -E "os.environ|getenv|<配置文件名字>|localhost|<端口>" <包目录>
     ```
   - 结论要能回答："这个文件变化，外部连接会不会受影响？"通常答案是 **不会**，因为客户端根本读不到它——这种情况要明确讲出来，避免用户白担心。

3. **确认应用真实上报的路径**，不要靠猜。命令行工具大多能 dump 配置：
   ```bash
   <appctl> --dump-config | grep -E "User|Data|Home|Config|Path"
   ```

## 第二步：三条重定向探针（决定能不能"正经改路径"）

按顺序试，**每次都用临时配置隔离，绝不污染用户真实配置**：

| 探针 | 命令形态 | 说明 |
|---|---|---|
| 1. 专用环境变量 | `APP_USER_HOME=/tmp/probe <appctl> -u /tmp/probe1.cfg --dump-config` | 很多应用支持，但名字要试 |
| 2. 官方配置键 | `<appctl> -u /tmp/probe2.cfg --set-config <Key>=/tmp/x --dump-config` | 用 `-u` 指向临时 cfg，避免改到真配置 |
| 3. `HOME` 覆盖 | `HOME=/tmp/probe <appctl> -u /tmp/probe3.cfg --dump-config` | 若路径走 `getpwuid` 则无效 |

探针结束立刻清理 `/tmp` 下的探针文件与目录。

**判定**：
- 任一探针生效 → 用官方机制改路径，最干净。但要检查它是否**顺带搬走了整个用户目录**（那样会连带 user.cfg、宏、插件一起搬家，通常不是用户想要的）——若是，退回符号链接方案。
- 三条全失败 → 进入第三步。

## 第三步：符号链接方案

前提核查（**这一条最关键，先看源码再动手**）：应用写文件的方式必须对 symlink 友好。
- ✅ `open(path, "w")` / `json.dump` → 穿透写入，symlink 保留。可用。
- ❌ `os.replace()` / `os.rename()` / 先 unlink 再写 / 写临时文件再原子替换 → symlink 会被换掉或断链。**不可用**，此时只能改代码。

操作：

```bash
mkdir -p <自选目录>
# 1) 真实文件放自选目录，内容用应用自己的默认值预置，避免悬空链接
# 2) 规范路径建链接（先确认该路径无同名实体）
[ -e "$LINK" ] || ln -s "$TARGET" "$LINK"
```

**预置默认值很重要**：直接建一个指向不存在文件的悬空 symlink，虽然多数应用不会崩（`os.path.exists` 对悬空链接返回 False），但会给后续排查留下噪声。

## 第四步：写入穿透验证（必做，不可省）

只验证"能读到"不够，必须验证"写进去后链接还在"。用 Python 复现应用自己的读写函数，别用 `cat`：

```python
import json, os, sys
link = sys.argv[1]
real = os.path.realpath(link)

def load(p):
    if os.path.exists(p):
        with open(p, "r") as f: return json.load(f)

def save(p, s):                       # 复现应用的写入方式
    with open(p, "w") as f: json.dump(s, f, indent=2)

probe = load(link)
save(link, {"__probe__": True})       # 写入一个临时键
assert os.path.islink(link), "symlink 被写坏了！"
assert load(link) == {"__probe__": True}
assert load(real) == {"__probe__": True}, "真实文件没同步"
save(link, probe)                     # 还原原内容
print("写入穿透通过，链接未断")
```

**还原原内容**这一步不能漏——测试会污染用户的真实配置。

## 清理用户目录时的配套规则

处理用户主目录下的文件（Desktop/Downloads/Documents/Home 及任何非项目目录）时：

1. **先备份再动**，并做完整性校验，而不是只说"已备份"：
   ```bash
   cp -R <src> <backup>/ && diff -r <src> <backup>/<name> && echo 一致
   ```
2. **用废纸篓不用 `rm`**。macOS 本机自带 `/usr/bin/trash -v <paths>`（支持 `-v` 回显落点），比 `osascript` 走 Finder 更省事、不触发自动化授权弹窗。
3. **批量 ≤10 项**，执行后逐项验证已移出。
4. **告知备份路径**，并说明"确认无误后可自行删除备份"。
5. **注意重名冲突**：同名的目录和文件在同一批移入废纸篓时，后者会被自动改名（如 `env-audit 11-03-22-779 PM`）。要在报告里提醒，否则用户恢复时会困惑。
6. 删完后**空壳父目录**（如只剩空目录的 `.trae-html-share-packages/`）要单独指出是否一并清理，不要擅自扩大范围。

## 常见陷阱

- **把"外部集成会不会断"回答错**：先定位客户端实现，用事实回答，不要凭"感觉应该不影响"。
- **应用本来就处于不可用状态**：用户说"别搞断连接"，但事实可能是连接早就断了（组件未安装、服务未启动）。此时要先独立核实并明确说明"不是这次改动造成的"，再给修复路径——不要顺着用户的错误前提往下做。
- **动了 `/Applications` 或系统目录**：默认不要。安装到用户目录（如 `~/Library/Application Support/<App>/<ver>/Mod/`）通常无需 sudo，优先走这条。

## 已知实例：FreeCAD（2026-09 验证，FreeCAD 1.1.3）

- 配置规范路径：`FreeCAD.getUserAppDataDir()/freecad_mcp_settings.json`
  = `/Users/<user>/Library/Application Support/FreeCAD/v1-1/`（用 `freecadcmd --dump-config` 看 `UserAppData`）。
- 三条探针**全部无效**：`FREECAD_USER_HOME` ❌、`--set-config UserAppData=...` ❌、`HOME` 覆盖 ❌（走 `getpwuid`）。
- 插件写入方式为 `open(path,"w")` + `json.dump` → symlink 友好，**符号链接方案已验证可用**。
- 该文件与 MCP 连接无关：Codex 侧 `uvx freecad-mcp` 客户端只连 `localhost:9875`，不读该文件、不读环境变量。MCP 是否可用取决于 FreeCAD 内的 Addon 是否安装且 RPC 是否启动。
- 若客户端与宿主同机，确认 `NO_PROXY` 含 `localhost,127.0.0.1,::1`，否则代理会拦掉回环连接。
- **Addon 与客户端是分开分发的**：PyPI 的 `freecad-mcp` 包**只含 MCP 服务端**，Addon 只存在于上游仓库 `addon/FreeCADMCP/`。判断某个本地 Addon 副本能否删除时，这一点很关键——它可能是机器上唯一的副本，但可从上游重新获取：
  ```bash
  git clone https://github.com/neka-nat/freecad-mcp.git
  cp -r freecad-mcp/addon/FreeCADMCP "$HOME/Library/Application Support/FreeCAD/v1-1/Mod/"
  ```
  装完在 FreeCAD 里选 MCP Addon 工作台 → Start RPC Server；官方文档建议把 Auto-Start Server 打开（即写入 `auto_start_rpc: true`）。
