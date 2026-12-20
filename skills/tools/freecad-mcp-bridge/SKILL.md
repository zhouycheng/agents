---
name: freecad-mcp-bridge
description: 把 FreeCAD 与 MCP 客户端（WorkBuddy / Codex / Claude Desktop）之间的桥打通，或排查"连不上 FreeCAD"的问题。覆盖两段式链路的判定（客户端程序 + FreeCAD 内 Addon 的 9875 XML-RPC）、Addon 安装位置、auto_start_rpc 自动化、MCP 客户端配置、以及用真实 stdio 握手做端到端验证。适用于"WorkBuddy/Codex 能不能连 FreeCAD""FreeCAD MCP 连不上""让 AI 帮我建个 FreeCAD 模型"这类需求。
agent_created: true
---

# 打通 FreeCAD ↔ MCP 客户端（WorkBuddy / Codex / Claude Desktop）

## 核心认知：链路是两段式的，必须同时存活

```
[MCP 客户端]  uvx freecad-mcp  --stdio-->  ① 进程在客户端侧由 MCP host 启动
      │
      │ XML-RPC  http://127.0.0.1:9875
      ▼
[FreeCAD 内的 Addon]  FreeCADMCP 工作台  --gui_dispatch-->  ② 在 GUI 主线程执行
      │
      ▼
[FreeCAD 文档/3D 视图]
```

**只装一半没用。** 典型误判是"客户端装了所以应该能连"——9875 上没人监听，照样连不上。
反过来，"9875 通"也不等于 MCP 通；784 端口可能被别的进程占用。

判定顺序：**先看 9875 有没有 FreeCAD 起的监听 → 再看 Addon 装没装 → 最后才配客户端。**

## Step 0：先做只读体检（不要跳）

```bash
# 1) 9875 是否监听，以及是谁在监听
lsof -nP -iTCP:9875 -sTCP:LISTEN
# 2) 连通性
nc -z -G 2 127.0.0.1 9875 && echo OK
# 3) FreeCAD 是否在跑
pgrep -fl FreeCAD
# 4) RPC 是否真是 FreeCAD（最权威）
python3 -c "import socket,xmlrpc.client;socket.setdefaulttimeout(5);\
s=xmlrpc.client.ServerProxy('http://127.0.0.1:9875');print(s.ping());print(s.get_rpc_status())"
```

`ping()` 返回 `True` 且 `get_rpc_status()` 里 `gui_dispatch.state == "healthy"` 才算真的通。
只看端口开着是不够的——`lsof` 的 COMMAND 必须是 `freecad`。

## Step 1：安装 Addon

上游仓库：`https://github.com/neka-nat/freecad-mcp`（MIT）。
注意：**PyPI 的 `freecad-mcp` 包只含 MCP 服务端，不含 Addon**，Addon 只能从仓库取。

```bash
git clone --depth 1 https://github.com/neka-nat/freecad-mcp.git
```

安装位置（macOS 按 FreeCAD 版本）：

| 平台 | 目录 |
|---|---|
| macOS FreeCAD 1.1 | `~/Library/Application Support/FreeCAD/v1-1/Mod/` |
| macOS FreeCAD 1.0 | `~/Library/Application Support/FreeCAD/v1-0/Mod/` |
| Linux Debian | `~/.local/share/FreeCAD/Mod/` |
| Linux Arch/CachyOS 1.1 | `~/.local/share/FreeCAD/v1-1/Mod/` |
| Windows 1.1 | `%APPDATA%\FreeCAD\v1-1\Mod\` |

```bash
mkdir -p "$HOME/Library/Application Support/FreeCAD/v1-1/Mod/"
cp -r addon/FreeCADMCP "$HOME/Library/Application Support/FreeCAD/v1-1/Mod/"
```

**路径的权威确认方式**（版本/打包方式会变，别硬记）：

```bash
/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd --dump-config | grep UserAppData
# 或 FreeCAD 内 Python 控制台：print(os.path.join(FreeCAD.getUserAppDataDir(), "Mod"))
```

结构必须正好是 `Mod/FreeCADMCP/InitGui.py`，**不要多套一层**（`Mod/FreeCADMCP/FreeCADMCP/` 会导致工作台不出现）。
装完 `diff -r` 比对源与目标，并清掉 `__pycache__`。

### 验证安装成功的硬指标

```bash
grep -c "MCP" "$HOME/Library/Preferences/FreeCAD/v1-1/user.cfg"
```

FreeCAD **从未加载过** MCP 工作台时，这个计数是 `0`。加载过一次就会 >0（工作台列表被写入配置）。
这是"装没装、加载没加载"最干脆的判据，比看目录存在与否可靠。

## Step 2：让 RPC 自动启动（关键一步，否则每次都要手点）

设置文件：`FreeCAD.getUserAppDataDir()/freecad_mcp_settings.json`

```json
{ "remote_enabled": false, "allowed_ips": "127.0.0.1", "auto_start_rpc": true }
```

`InitGui.py` 用 `QtCore.QTimer.singleShot(0, _auto_start_mcp)` 在事件循环起步时读取该值，
读 `auto_start_rpc` 为真就 `start_rpc_server()`。所以**启动 FreeCAD 即可自动起服务**，无需点工具栏。

- `remote_enabled=false` + `allowed_ips=127.0.0.1` 是安全默认值，本机使用保持这样。
  要跨机才改 `remote_enabled=true`（会绑 `CLIENT_IP/CIDR`）并把 `allowed_ips` 填成具体 IP/CIDR。
- 端口 9875 写死在 `start_rpc_server(port=9875)`，客户端 `--host` 只换主机不换端口。
- 该文件路径不可重定向（`FREECAD_USER_HOME` / `--set-config` / 覆盖 `HOME` 三条路全无效），
  要挪位置只能用符号链接——见 skill `migrate-hardcoded-app-config`。

## Step 3：配置 MCP 客户端

```json
{
  "mcpServers": {
    "freecad": {
      "command": "uvx",
      "args": ["freecad-mcp",
               "--freecadcmd",
               "/Applications/FreeCAD.app/Contents/Resources/bin/freecadcmd"]
    }
  }
}
```

要点：
- **`command` 用绝对路径**。MCP host 的 PATH 常与登录 shell 不同，写 `uvx` 可能找不到。
- **务必显式给 `--freecadcmd`**。`execute_code_headless` 需要它启动 `freecadcmd` 子进程；
  macOS 上 FreeCAD.app 的 bin 目录不在 PATH 里，自动探测会失败。
- 跨机才加 `--host <ip>`；同机不要加。
- 客户端文件位置：WorkBuddy `~/.workbuddy/mcp.json`（**不是** `.mcp.json`，无点前缀）；
  Claude Desktop `claude_desktop_config.json`；Codex `~/.codex/config.toml` 的 `[mcp_servers.freecad]`。
- **写入后不会自动生效**：WorkBuddy 需在连接器管理页右上角"自定义连接器"对新增项点一次"信任"。
  这一步 agent 做不了，必须交回用户。

## Step 4：真实 stdio 握手验证（别只验端口）

端口通了不代表 MCP 协议层通。用 stdio JSON-RPC 亲自握一次手——这正是 MCP host 的行为：

```python
# 以换行分隔的 JSON-RPC（MCP stdio transport）
# 1) initialize -> 期望 serverInfo.name == "FreeCADMCP"
# 2) notifications/initialized
# 3) tools/list -> 期望 17 个工具
# 4) tools/call list_documents -> 期望返回文档名列表
```

`initialize` 的成功标志是 `result.protocolVersion == "2024-11-05"` 且 `serverInfo.name == "FreeCADMCP"`。
工具清单（17 个）：
`create_document, create_object, edit_object, delete_object, execute_code_async,
execute_code_headless, get_async_status, execute_code, get_view, insert_part_from_library,
get_objects, get_object, get_parts_list, reload_document, list_documents,
get_rpc_status, run_fem_analysis`

## 通过 RPC 直接驱动建模（不依赖 MCP host）

没有 MCP host 时，用 `xmlrpc.client` 直连 9875 走的**是同一条通道**，可用于快速验证与一次性任务：

```python
import socket, xmlrpc.client
socket.setdefaulttimeout(180)
s = xmlrpc.client.ServerProxy("http://127.0.0.1:9875", allow_none=True)
s.create_document("MyDoc")          # 在 GUI 线程建文档
s.execute_code(PYTHON_CODE)         # 在 GUI 线程跑代码
s.get_objects("MyDoc")
b64 = s.get_active_screenshot("Isometric", 1600, 1100)   # 方法名不是 get_view
```

### 三个必踩的坑

1. **`execute_code` 的命名空间只有 `FreeCAD/App/FreeCADGui/Gui/commit`，没有 `Part`。**
   脚本里必须自己 `import Part`，否则 `NameError`。
2. **不要把带 `%.1f`、`%s` 的代码串用 Python `%` 拼接**——会 `TypeError: not enough arguments`。
   用 `.__replace("__PLACEHOLDER__", value)`。
3. **重布尔运算会阻塞 GUI 线程。** `execute_code` 默认超时较短（超时后任务仍在跑但结果被丢弃）；
   大装配的 fuse/cut 或 STEP 导入导出，用 `execute_code_async` + `get_async_status`，
   或给 `execute_code(code, timeout=N)` 显式放宽。

### 建模脚本骨架（已验证可用）

```python
import math, os
import Part
from FreeCAD import Vector

doc = App.getDocument("MyDoc")
base = Part.makeCylinder(60, 12, Vector(0,0,0), Vector(0,0,1))
hub  = Part.makeCylinder(26, 34, Vector(0,0,0), Vector(0,0,1))
shape = base.fuse(hub).removeSplitter()
shape = shape.cut(Part.makeCylinder(13, 44, Vector(0,0,-5), Vector(0,0,1)))
for i in range(6):
    a = math.radians(60*i)
    shape = shape.cut(Part.makeCylinder(5.5, 14,
        Vector(43*math.cos(a), 43*math.sin(a), -1), Vector(0,0,1)))

obj = doc.addObject("Part::Feature", "Flange")
obj.Shape = shape
doc.recompute()

Gui.ActiveDocument.ActiveView.viewIsometric()
Gui.SendMsgToActiveView("ViewFit")
doc.saveAs(os.path.join(OUT, "Model.FCStd"))
shape.exportStl(os.path.join(OUT, "Model.stl"))
```

`s.create_document()` 之后再 `App.getDocument(<name>)` 拿文档，比在 `execute_code` 里 `newDocument` 稳。

## 必须交代给用户的两条边界

1. **MCP 客户端不会拉起 FreeCAD。** Addon 活在 FreeCAD 进程里，客户端只是连 9875。
   用前 FreeCAD 必须处于运行状态。想让 AI"打开 FreeCAD"，需要先 `open -a /Applications/FreeCAD.app`
   并等端口就绪——这属于 host 侧的额外动作，不是 MCP 协议的能力。
2. **首次配置需人工点"信任"。** 之后每次会话若 MCP 未生效，先查连接器管理页的状态。

## 实测参考（2026-09-21，macOS 15 / FreeCAD 1.1.3）

| 环节 | 结果 |
|---|---|
| Addon 安装 | 16 文件，`diff -r` 一致 |
| auto_start_rpc 生效 | `open -a FreeCAD` 后 **6 秒** 9875 进入 LISTEN |
| RPC 自检 | `ping()->True`，`gui_dispatch: healthy` |
| stdio MCP 握手 | `initialize` OK，`tools/list` = 17 个工具 |
| 建模产出 | 六孔法兰：157544.6 mm³ / 33800.4 mm² / 120×120×34 mm / 1 Solid |
