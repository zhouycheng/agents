---
name: macos-app-uninstall-residue-cleanup
description: 在 macOS 上用 Mole（`mo`）卸载应用并彻底清理残留文件。覆盖 mo 的非交互调用方式、mo 删不掉的路径（~/Library/Caches/<bid>）、mo 完全不覆盖的沙盒缓存（/private/var/folders/.../C/<bid>）、按 bundle id 的系统性残留枚举清单、用 mdfind/find 做终检、以及用系统原生 trash 做可恢复删除。适用于"用 mo 卸载 XXX 并清理残留""删了应用但磁盘没释放""某个 app 卸载不干净"这类需求。
agent_created: true
---

# macOS 应用卸载 + 残留清理（Mole / mo + trash）

## 0. 先摸清目标

```bash
ls -d /Applications/*<名字>*.app                    # 定位
defaults read /Applications/<名字>.app/Contents/Info.plist | head -40   # 拿 CFBundleIdentifier
du -sh /Applications/<名字>.app
pgrep -fl -i <名字>                                  # 必须确认进程没在跑
```

关键产出是 **bundle id**（本例 `com.lab421.forel`）——后续所有残留枚举都基于它。
`LSUIElement = 1` 表示是后台型应用，不会有常规窗口。

## 1. 用 mo 卸载

Mole 是纯交互式 CLI，**没有 `-y` 之类的静默参数**，必须在 stdin 喂回车：

```bash
mo uninstall --dry-run <名字>          # 预览（同样会卡在 [y/N]，要喂 y 才出明细）
printf 'y\n\n' | mo uninstall <名字>   # 真实执行；第一个 y 应答 [y/N]，第二个空行应答 "Enter confirm"
```

要点：
- **不要加 `--permanent`**。默认行为就是把文件丢进 macOS 废纸篓（可恢复），这是我们要的。
- 传参用**应用显示名**（小写即可），不是 bundle id。`mo uninstall --list` 可查 mo 接受的名字。
- 输出里逐条带 `✓` 的是成功，出现 `◎ Could not remove: <path>` 就是失败，**失败项必须手动补刀**（见第 3 步）。

## 2. mo 的能力边界（重要）

实测 mo 会处理：`/Applications/*.app`、`~/Library/Application Support/<bid>`、`~/Library/Caches/<bid>`、`~/Library/HTTPStorages/<bid>`、`~/Library/Preferences/<bid>.plist`。

实测 mo **会失败或覆盖不到**：
- `~/Library/Caches/<bid>` —— 会报 `Could not remove`（即使无进程占用、无特殊 flags）。
- `/private/var/folders/<xx>/<yy>/C/<bid>` —— 沙盒容器内的缓存（Metal 着色器、metalfe），**mo 的扫描范围完全不包含**。

结论：**永远不要只依赖 mo**，卸载后必须自己扫一遍。

## 3. 系统性残留枚举（按 bundle id）

```bash
setopt nonomatch 2>/dev/null   # 关键：zsh 里裸通配符无匹配会中断整个脚本
BID=com.example.app
HOME_LIB="$HOME/Library"
cands=(
  "/Applications/<名字>.app"
  "$HOME_LIB/Application Support/$BID"
  "$HOME_LIB/Application Support/<名字>"
  "$HOME_LIB/Caches/$BID"
  "$HOME_LIB/Caches/<名字>"
  "$HOME_LIB/HTTPStorages/$BID"
  "$HOME_LIB/Preferences/$BID.plist"
  "$HOME_LIB/Saved Application State/$BID.savedState"
  "$HOME_LIB/WebKit/$BID"
  "$HOME_LIB/Containers/$BID"
  "$HOME_LIB/Group Containers/$BID"
  "$HOME_LIB/Application Scripts/$BID"
  "$HOME_LIB/Logs/$BID" "$HOME_LIB/Logs/<名字>"
  "$HOME_LIB/LaunchAgents/$BID.plist"
  "$HOME_LIB/Cookies/$BID.binarycookies"
  "/Library/LaunchAgents/$BID.plist"
  "/Library/LaunchDaemons/$BID.plist"
  "/Library/Application Support/$BID"
  "/Library/Preferences/$BID.plist"
)
for f in "${cands[@]}"; do
  [ -e "$f" ] && printf 'PRESENT %-8s %s\n' "$(du -sh "$f" 2>/dev/null | cut -f1)" "$f"
done
```

补充扫描（前两条最容易漏）：

```bash
find /private/var/folders -maxdepth 5 -iname '*<bid 尾段>*' 2>/dev/null   # 沙盒缓存
ls -la "$HOME/Library/Preferences/ByHost" | grep -i '<bid 尾段>'
ls -la "$HOME/Library/LaunchAgents" /Library/LaunchAgents /Library/LaunchDaemons | grep -i '<bid 尾段>'
ls -la "$HOME/Library/Logs/DiagnosticReports" | grep -i '<名字>'
mdfind "<bid 尾段>"          # Spotlight 内容索引，做兜底交叉验证
mdfind -name "<名字>"
```

## 4. 移入废纸篓（可恢复）

优先用系统原生的 `/usr/bin/trash`（macOS 自带，不需要装 `trash-cli`）：

```bash
trash -v "<path1>" "<path2>"
```

`-v` 会回显实际落盘的新文件名（重名会自动加时间戳后缀，形如 `com.lab421.forel 00-21-45-083.forel`）。

**动手前必须做的事**（用户明确授权「删除/移动」也不例外）：
1. 列出每一个将被移动的完整路径 + 大小；
2. 说明风险（本例：都是应用缓存，不含个人文档，且可还原）；
3. 确认用的是 trash 而不是 `rm`。

## 5. 终检

```bash
mdfind "<bid 尾段>"                       # 应无自身相关命中
find "$HOME/Library" /Applications /Library -maxdepth 3 -iname '*<名字>*' 2>/dev/null
find /private/var/folders -maxdepth 5 -iname '*<bid 尾段>*' 2>/dev/null
ls -la "$HOME/.Trash" | grep -i '<bid 尾段>'
```

废纸篓核对时**用 `grep -E 'a|b'`，不要用 `grep 'a\|b'`** —— macOS 自带的是 BSD grep，BRE 模式下 `\|` 不是「或」，会静默匹配不到，让人误以为文件没进废纸篓。

## 6. 收尾说明（要主动告知用户）

- **LaunchServices 残留**：`lsregister -dump | grep -i <bid>` 通常仍有注册记录。属良性，mo 会触发一次刷新，剩下的会随数据库老化消失，不影响使用，**不要手动去 rebuild LaunchServices 数据库**（耗时且有副作用）。
- **`~/Library/Application Support/<bid>/` 里可能有用户数据**（本例 `forel.db` 是规则数据库）。删除前先看内容，并在汇报里明确告知「已进废纸篓、可还原」。
- **Mole 自身的副产物**：`mo` 扫描/清理会在 `~/.Trash` 里留下几十个 `mole.*` 临时文件（本例 95 个）。无害，清空废纸篓即消失；如果数量夸张可主动提一句。
- **需 sudo 的路径**（`/Library/LaunchDaemons`、`/Library/Application Support`）：Agent 环境无法执行 sudo，把命令写给用户，让其在自己的终端跑。

## 7. 环境坑速查

| 现象 | 原因 | 解 |
|---|---|---|
| `mo uninstall` 卡住不动 | 纯交互，等 stdin | `printf 'y\n\n' \| mo uninstall <name>` |
| 脚本中途莫名退出，前面什么都没输出 | zsh 裸通配符无匹配直接 abort | 脚本开头 `setopt nonomatch` |
| grep 匹配不到明明存在的文件 | macOS BSD grep 不支持 `\|` | 改用 `grep -E 'a\|b'` |
| `mo` 报 `Could not remove` | mo 自身缺陷，与权限无关 | 手动 `trash` 掉 |
| 磁盘空间没释放 | 沙盒缓存 `/private/var/folders/**/C/<bid>` 未被覆盖 | 手动 `trash` 掉 |
| `mdfind` 命中无关文件 | 是**内容**索引命中（二进制里凑巧含该串） | 用 `plutil -p` / `grep` 复核归属，别误删 |
