---
name: third-party-code-safety-audit
description: 在安装第三方 Agent Skill / 脚本 / CLI 工具之前做安全审计，并验证"可能破坏性"的脚本确实可逆。覆盖：克隆到隔离目录做结构盘点、P0 高危模式 grep 电池（网络外传 / 动态执行 / shell 注入 / 提权 / 凭据读取 / 删除调用点）、"SKILL.md 的承诺 vs 脚本的行为"一致性核对、正向安全信号识别（TOCTOU 指纹校验、拒绝符号链接、确认短语、Trash 优先）、用临时 HOME 做端到端可逆性演练、macOS 上 CLI 工具 + zsh 补全的安装与校验、以及用 codeload tar 通道安装第三方 zsh 插件并处理加载顺序与互斥冲突。适用于"这个 skill/工具能装吗""帮我审计一下再决定""这个脚本会不会删错东西""给我加上 shell 补全""装个 zsh 补全插件"这类需求。
agent_created: true
---

# 第三方代码安全审计 + 破坏性脚本的可逆性验证

## 何时使用

- 用户要求安装/导入/下载第三方 Agent Skill、GitHub 脚本、CLI 工具
- 用户自己写的或 AI 生成的脚本会做 `mv` / `ln -s` / 删除类操作，要在真实目录上跑之前
- 用户问"这个工具安全吗""会不会删错东西"
- 需要给某个 CLI 命令加 zsh/bash 补全

核心原则：**先隔离后运行，先验证后交付。** 审计是只读的；任何"验证可逆性"的演练都必须在隔离环境（临时 HOME）里做，绝不拿用户真实数据试。

---

## Part A — 审计第三方 Agent Skill / 脚本

### A1. 克隆到隔离目录，绝不直接装

```bash
T=/tmp/audit-<name>; rm -rf "$T"
git clone --depth 1 <repo-url> "$T"
find "$T" -not -path "*/.git/*" -type f
du -sh "$T"
find "$T" -not -path "*/.git/*" -type f -exec ls -la {} \; | awk '{print $5, $NF}' | sort -rn | head -20
```

看体积分布：**体积异常大的脚本或任何二进制 = 立即警觉**。文档 / 测试文件大是正常的。

（`raw.githubusercontent.com` 通常可达；`git clone` 一般也可用。若不通，用 WebFetch 逐个拉关键文件。）

### A2. P0 高危模式 grep 电池

逐条跑，**每条都必须为空或可逐条解释**：

```bash
P=<目标脚本>

# ① 网络与数据外传
grep -nE "urllib|requests|socket|http[s]?://|curl |wget |ftp:|paramiko|ssh " "$P"

# ② 动态执行 / 反混淆
grep -nE "\beval\(|\bexec\(|pickle|marshal|base64|codecs\.decode|\bcompile\(|__import__" "$P"

# ③ shell 注入面
grep -nE "shell\s*=\s*True|os\.system|os\.popen|subprocess\.(call|run|Popen|check_output)" "$P"

# ④ 提权与系统完整性
grep -nE "sudo|csrutil|spctl|nvram|launchctl|/etc/|chmod 777|chown" "$P"

# ⑤ 凭据与敏感路径
grep -nE "\.ssh|id_rsa|keychain|security find-|\.env|credentials|token|password" "$P"

# ⑥ 删除调用点（判断可逆性）
grep -nE "rmtree|unlink|os\.remove|shutil\.move|trashItem|NSFileManager|\"rm\"|'rm'" "$P"

# ⑦ 实际调用的全部外部命令
grep -nE 'run\(\s*\[' "$P"
```

### A3. 判定标准

| 级别 | 特征 | 处理 |
|---|---|---|
| **P0** | 有网络外传行为、`eval`/`exec`/反混淆、`shell=True`、`sudo`、读凭据、`rmtree` 且无隔离 | **强烈警告并劝阻安装**，必须用户显式确认 |
| **P1** | 有删除但走 Trash、有网络但仅限官方源（如 Apple 下载站）、行为与文档不符 | 警告 + 要求显式确认 |
| **P2** | 无网络、无动态执行、删除可逆、需确认短语 | 正常安装 |

### A4. 关键动作：核对「承诺」与「行为」

**SKILL.md 写得再安全也不作数——必须读脚本本体。**两者不一致本身就是 P1 信号。

要逐条确认的对应关系：

- SKILL.md 说"删除前需批准" → 脚本里是否真有确认短语校验（`CONFIRMATION_PHRASE` 之类）且不是可绕过的
- SKILL.md 说"默认移到废纸篓" → 脚本里是否真的 `shutil.move` 而非 `rmtree`
- SKILL.md 说"没有 sudo" → grep ④ 是否真的为空
- SKILL.md 说"不可逆操作需二次确认" → 脚本里是否有独立的第二个短语变量

### A5. 识别「正向安全信号」（有这些说明作者认真）

| 信号 | 为什么重要 |
|---|---|
| `subprocess.run([...])` 用**列表**参数 + **绝对路径** | 无 shell 介入，无注入面 |
| TOCTOU 防护：比对 `st_dev` / `st_ino` 指纹 | 防止审计后目标被替换 |
| **明确拒绝符号链接候选** | 防止用 symlink 把删除重定向到别的路径 |
| 检查"是否有进程正在引用该路径" | 防止删掉正在被使用的数据 |
| 目标冲突时自动加时间戳后缀 | 不覆盖废纸篓里的同名项 |
| `report-only` / `preserve` 类别不可执行 | 危险类目有硬闸门 |
| 删完报告 `free_bytes_before/after` | 证据可核 |

### A6. 陷阱：宽松的批准语义

有些 Skill 会在 SKILL.md 里写明：*"审计完成后的类别级请求（如『删掉所有陈旧的 DerivedData』）即视为批准已冻结的候选集合，当轮直接执行，不要再次询问，不需要特殊命令或重复确认。"*

这**不是安全漏洞**（脚本本身仍要求确认短语，且 Agent 被要求不得在无批准时传入），但它是**行为约束的实质放宽**：一旦审计跑过，用户一句自然语言就会当轮触发删除。

→ 必须在审计报告里单独点出这条，让用户判断是否接受。不要把它埋在其他条目里。

### A7. 运行前置检查

```bash
# 版本要求：有 from __future__ import annotations 则 str|None 等注解是惰性的，Python 3.9 也能跑
head -20 "$P"
/usr/bin/python3 "$P" --help                       # 系统 3.9 实测
<managed-python> "$P" --help                       # 受管高版本实测
zsh -i -c 'which -a python3; python3 -V'           # 用户真实环境里的解析结果
```

**判定要点**：不要只看 SKILL.md 声称的要求，直接跑 `--help`。

### A8. 实跑只读子命令，并核对无副作用

```bash
cd /tmp
<python> "$P" audit --output-dir /tmp/audit-out    # 只读子命令
ls ~/.Trash | wc -l                                 # 跑前跑后对比
ls -d <被保护的真实目录>                             # 确认未被触碰
```

产物写进 `/tmp`，不要写进用户家目录。

---

## Part B — 验证破坏性脚本的可逆性（临时 HOME 演练）

对"会移动 / 删除 / 建符号链接"的脚本，上真实目录前先做隔离演练。

### B1. 原理

脚本里的 `$HOME` 若被全面使用，把 `HOME` 指向临时目录即可**完整隔离**。`sw_vers` / `pgrep` / `xcode-select` 等系统命令不受影响，属正常。

### B2. 标准五步

```bash
T=/tmp/xtest
rm -rf "$T"
mkdir -p "$T/Library/Developer/Xcode/DerivedData/proj-A"
head -c 200000 /dev/zero > "$T/Library/Developer/Xcode/DerivedData/proj-A/blob.bin"

# ① 迁移前状态
HOME="$T" ./tool.sh status

# ② 执行（用 herestring 喂确认）
HOME="$T" ./tool.sh migrate --apply <<< "y"

# ③ 校验：链接是否建立 + 内容是否通过链接可达
ls -la "$T/Library/Developer/Xcode/"
cat "$T/Library/Developer/Xcode/DerivedData/proj-A/blob.bin" | wc -c   # 应等于原字节数

# ④ 撤销
HOME="$T" ./tool.sh undo --apply <<< "y"

# ⑤ 校验：恢复为真实目录 + 内容完好 + 目标根目录清空
ls -la "$T/Library/Developer/Xcode/"
cat "$T/Library/Developer/Xcode/DerivedData/proj-A/blob.bin" | wc -c
ls -la "$T/Cache.localized/Xcode/"

rm -rf "$T"   # 只清自己造的临时目录，安全
```

### B3. 必须校验的边界

- 目标已存在同名目录 → 是否被覆盖（数据丢失）
- 中断后重跑 → 是否幂等
- 源不存在但目标存在 → 是否只建链接
- 撤销后目标根目录是否残留空壳

---

## Part C — macOS CLI 工具 + zsh 补全的正确安装

### C1. 先判断补全系统到底有没有启用

```bash
zsh -i -c 'whence -w compdef'
```

- `compdef: none` → **compinit 从未运行**，补全系统整体未启用（`brew`、`docker` 等补全也一直是失效的）
- `compdef: function` → 已启用

这一步经常被跳过，导致装完补全文件却毫无效果。

### C2. 安装落点与顺序

```bash
mkdir -p ~/.local/share/zsh/site-functions
cp tool.sh ~/.local/bin/<工具名>          # 去掉 .sh，命令名更干净
chmod 0755 ~/.local/bin/<工具名>
```

补全文件：`~/.local/share/zsh/site-functions/_<工具名>`，**首行必须是 `#compdef <工具名>`**。

`~/.zshrc` 末尾追加（**fpath 必须在 compinit 之前**）：

```zsh
fpath=("$HOME/.local/share/zsh/site-functions" $fpath)
autoload -Uz compinit && compinit
```

### C3. 校验方式（关键）

```bash
zsh -n <补全文件>                      # 语法检查
zsh -n ~/.zshrc
zsh -i -c 'if (( ${+_comps[<工具名>]} )); then echo 已注册; else echo 未注册; fi'
zsh -i -c 'which <工具名>'             # 新 shell 里能否解析到
```

**踩坑**：不要用 `${(k)_comps[(i)xxx]}` 或 `test -n "${_comps[xxx]}"` 来判断——在 `bash -c → zsh -c` 双层引号里极易被拆错，会得到**假阴性**（明明注册了却报未注册）。只用 `(( ${+_comps[name]} ))`。

### C4. 已知副作用

- compinit 首次运行生成 `~/.zcompdump`（正常，可保留）
- 在**非 TTY** 的 `zsh -i -c` 里反复调用 compinit 会残留 `~/.zcompdump.<host>.<pid>`（每次 49KB 左右）。用完移入废纸篓：

```bash
for f in ~/.zcompdump.*; do mv "$f" "$HOME/.Trash/$(basename "$f").$(date +%s)"; done
```

- compinit 会对 fpath 中 **group/other 可写**的目录报 insecure 并交互询问。先查权限：`ls -ld $fpath`。`drwxr-xr-x` 不会触发。

### C5. 脚本自身要随安装做适配

安装为正式命令名后，帮助文本里不要再写 `./tool.sh`；`sed -n '2,Np'` 这类**固定行号**的 help 会因头部注释增删而失准——改用锚点：

```bash
awk 'NR>1 && /^set -uo pipefail/ {exit} NR>1 {sub(/^# ?/,""); print}' "$0"
```

### C6. 安装第三方 zsh 插件（绕开 brew 的可靠通道）

沙箱内 brew 常无法访问 `formulae.brew.sh`，但 **GitHub 的 codeload 通道通常可用**，且不产生 `.git` 体积、不需要 sudo：

```bash
curl -sL -o /tmp/p.tar.gz \
  "https://codeload.github.com/<owner>/<repo>/tar.gz/refs/heads/<branch>"   # 分支
  "https://codeload.github.com/<owner>/<repo>/tar.gz/refs/tags/<tag>"       # 指定 tag

mkdir -p /tmp/p && tar -xzf /tmp/p.tar.gz -C /tmp/p --strip-components=1
mv /tmp/p ~/.local/share/zsh/plugins/<name>
```

**必须记录精确版本**，否则日后无法复现：

```bash
curl -s "https://api.github.com/repos/<owner>/<repo>/commits/<branch>" \
  | grep -m1 '"sha"' | sed 's/.*: "//; s/".*//'
```
写入 `~/.local/share/zsh/plugins/VERSIONS.txt`。

`api.github.com` 的无认证配额为 60 次/小时，批量查询会中途返回空值——**单条加 2 秒退避重试**，不要一次循环打满。

### C7. zsh 插件的加载顺序（硬性，错一处就失效）

```
fpath 追加 + zstyle 设置        ← 必须在 compinit 之前
compinit
fzf-tab                        ← 必须在其之后
zsh-autosuggestions            ← 需要 compinit
zsh-syntax-highlighting        ← 必须最后（否则高亮被后续插件覆盖）
```

已知冲突：**`marlonrichert/zsh-autocomplete` 与 `zsh-users/zsh-autosuggestions` 互斥**（两者都接管同一批 ZLE 钩子）。前者给的是"边打字边弹下拉列表"，后者给的是"行内灰色虚影"。**必须先问清用户要哪一种再装**，不能两个都上。

配套建议（按需，需用户同意再做）：`setopt SHARE_HISTORY` / 提高 `HISTSIZE`——autosuggestions 的质量直接取决于历史厚度。

### C8. 验证陷阱汇总（本机实测踩过的 4 个假阴性）

这些都会让"明明装好了"被误判为失败：

| 陷阱 | 现象 | 正确做法 |
|---|---|---|
| **macOS 没有 `timeout`** | `timeout 25 git ls-remote …` 报 `command not found`，退出码非 0 → 被误判为"仓库不可达" | 用 `gtimeout`（coreutils）或干脆省略；判断可达性用 `git ls-remote --exit-code <url> HEAD` |
| **`git ls-remote --heads <url> HEAD`** | `--heads` 与 `HEAD` 互斥，命令本身报错 → 误判不可达 | 二选一，不要同时用 |
| **ZLE widget 在非 TTY 下不存在** | `zsh -i -c 'whence autosuggest-accept'` 报未定义 | 必须用伪终端：`script -q /dev/null /bin/zsh -i -c '…'` |
| **补全注册检查写法** | `${(k)_comps[(i)name]}` / `test -n "${_comps[name]}"` 在双层引号下被拆错 → 误判未注册 | 只用 `(( ${+_comps[name]} ))` |

**功能级验证技巧**（比"检查文件存在"强得多）：

```bash
# 喂入历史 + 前缀，从真实终端回显里抓虚影文本
printf 'docker compose up -d --build\n' >> "$HISTFILE"
printf 'docker compose up -d --build\ndocker c' > /tmp/feed.txt
script -q /tmp/cap.txt /bin/zsh -i < /tmp/feed.txt >/dev/null 2>&1 &
sleep 3; kill %1 2>/dev/null
grep -oE "docker c[a-z -]*" /tmp/cap.txt | sort -u
# 输出里同时出现 "docker c" 与完整命令 → 虚影渲染成功
```

注意 `cat -v` 在含非 UTF-8 字节时可能报 `illegal byte sequence`，改用 `tr -d '\r'` + `grep` 更稳。

---

## Part D — 安全边界（不可绕过）

- 改动用户个人配置（`~/.zshrc`、`~/.gitconfig` 等）前**先 `cp -p` 备份**，并把备份路径告诉用户
- 个人配置只**追加**，不重写、不重排既有行
- `~/Library`、`~/Desktop`、`~/Documents`、`~/Downloads` 属高危区：**审计只读，演练只在临时 HOME 里做**
- 删除一律走 `mv` 到 `~/.Trash`（或 `/usr/bin/trash`），不用 `rm`
- 清理测试残留时，只清**自己创建的**临时目录（`/tmp/...`）
- 审计报告要给出**级别 + 证据 + 引用行号**，不要只说"看起来安全"
