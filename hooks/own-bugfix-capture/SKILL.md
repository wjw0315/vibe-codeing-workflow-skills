---
name: own-bugfix-capture
description: bug 修复自动沉淀的自动化层：Claude Code hook（PostToolUse 识别修复类改动 + Stop 时校验 docs/bugfix/README.md 索引行）。规范内核是 skill own-bugfix-doc，强制层是 magpie Library 的全局指令「修完 bug 必须沉淀」。当用户提到"bug 记录自动化"、"hook"、"修完不写记录"、"自动归档 bug"时使用。
metadata:
  agents: "all"
triggers:
  - bug 记录自动化
  - bugfix hook
  - 修完不写记录
  - 自动归档 bug
  - 沉淀 hook
---

# own-bugfix-capture：bug 修复沉淀的自动化层

## Codex CLI 侧接入（2026-12-22）

三个 hook 在 Codex 下同样生效，但事件名与协议不同，且要过适配层：

| Claude | Codex | 适配层 | 备注 |
|---|---|---|---|
| `session-start` | `codex:SessionStart` | 不需要（只读 `session_id`） | state 文件按 Codex 的 session_id 建 |
| `claude:PostToolUse` | `codex:PostToolUse` | 需要（`apply_patch` → `Write`/`Edit`） | matcher 用 `apply_patch\|Edit\|Write` |
| `turn-end` | `codex:Stop` | 需要（rollout → Claude transcript） | 适配层负责翻译，脚本才能读懂会话意图 |

适配层：`~/.skills-manager/skills/own-magpie-config/hooks/codex-hook-adapter.py`
（`--guard bugfix-post` / `--guard bugfix-stop`）。magpie 下发 event 用 `codex:` 前缀 + `agents:["codex"]`。

> 排查提示：`fixes` 记不到改动时，先看项目根下**有没有 `docs/bugfix/` 目录**——
> `bugfix_post_tool_use.py` 的 `find_project()` 找不到就静默跳过（与 Codex 适配无关）。


> 规范内核：[skill `own-bugfix-doc`](../own-bugfix-doc/SKILL.md)
> 强制层：magpie Library 全局指令「修完 bug 必须沉淀（防重犯）」（写进各 agent 的指令文件）
> 本层：Claude Code hook，兜住「人忘了说、agent 忘了写」的情况

## 三层分工

| 层 | 在哪 | 管什么 |
|---|---|---|
| 规范 | skill `own-bugfix-doc` | 记什么、怎么写（索引行格式、状态流转、详情文件何时开） |
| 强制 | magpie Library instructions | 告诉所有 agent「修完必须留记录」，并下发到每台机器 |
| 自动化 | 本 skill 的 hooks/ | 检测修复类改动 → 收尾时若没写索引就拦一次 |

## hook 做什么

- **SessionStart** —— 新会话重置捕获状态。
- **PostToolUse**（matcher `Edit|Write`）—— 新增文本命中**强信号**修复关键词（bug/崩溃/死锁/回归/NPE/修复/报错/误删…）才记一笔。
  写 `docs/bugfix/README.md` 本身算「已沉淀」。
  误报治理（2026-12-17 owner 裁定：识别出确实是 BUG 处理才进判断流程）：
  - 裸词 `fix/fixed/patch` 不再命中（`position: fixed`、`table-layout: fixed` 等代码词曾把写原型/样式的会话误判成修 bug）；
  - 项目相对路径 `docs/` 下的改动（需求/原型/设计稿/文档）一律不记录；
  - `Write` 新建且 git 未跟踪的文件＝新产物，不算对既有代码的修复。
- **Stop** —— 本轮有候选修复改动、但 `docs/bugfix/README.md` 没动过时，先过两道过滤再拦：
  ① 候选里剔除 `docs/` 路径与 git 未跟踪的新建文件，剔完为空就放行；
  ② 读 `transcript_path` 扫用户消息，没有任何 BUG 信号词（bug/缺陷/报错/复发/排查/修复/禅道…）就放行——
  不是处理 BUG 的对话不进判断流程；transcript 缺失也放行（不误拦优先）。
  通过两道过滤才输出 `{"decision":"block","reason":...}`，让这一轮继续、去补索引行。

**生效条件**：项目里已有 `docs/bugfix/` 目录（项目自己选了这项规范才管）。
没有这个目录的仓库不记录、不拦。

**状态文件**：`~/.claude/bugfix-capture/state/<session_id>.json`（7 天后自清理）。

## 谁在管这些 hook

hook 由 **magpie Library 统一管理**：脚本在本 skill 目录（magpie 库路径
`~/.config/magpie/library/skills/own-bugfix-capture/hooks/`），注册在 magpie 的 Library hooks 里，
magpie 负责写进各 agent 的配置并保持同步；本机 `~/.claude/settings.json` 里的注册由 magpie 写入。

登记成 Library hook 的步骤（magpie Web UI 的 Library › Hooks › Bring in）：
先在一个 agent 的 settings.json 里出现这个 hook，magpie 会把它认成 "found hook"，
点 Bring in 它就进 Library，之后由 magpie 统一分发和维护。

## 在没被 magpie 接管的机器上装

```bash
bash ~/.config/magpie/library/skills/own-bugfix-capture/hooks/install.sh
```

脚本会把三个 hook 注册进 `~/.claude/settings.json`（幂等，重复跑不会重复注册），
并备份原文件。注册后新开的 Claude Code 会话立即生效。

## 手动检查

```bash
python3 ~/.config/magpie/library/skills/own-bugfix-capture/hooks/bugfix_post_tool_use.py <<< '{"session_id":"t","cwd":"/repo","tool_name":"Edit","tool_input":{"file_path":"/repo/a.py","new_string":"修复：空指针"}}'
cat ~/.claude/bugfix-capture/state/t.json
```

## 已知边界

- 只覆盖 Claude Code。codex / dsh 的 hook 由 magpie 写进各自的 hooks 文件，事件名和语义不同，
  这套脚本没适配；opencode / pi / omp 没有 hook 机制。
- 修复判定靠强信号关键词 + 路径/新建文件过滤 + 会话意图三道闸，仍会漏判（宁可放过），强制层的指令兜底，两层一起用。
- 权威副本在 `~/.skills-manager/skills/own-bugfix-capture/`（skills-manager 管理）；改 hook 后必须同步一份到
  magpie library `~/.config/magpie/library/skills/own-bugfix-capture/hooks/`（运行时读这份）。
