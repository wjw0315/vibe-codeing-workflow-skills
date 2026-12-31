# vibe-codeing-workflow-skills

技能集合的安装仓库（参考 GStack 形态）：一键安装到多个 agent，仓库更新后自动提醒升级。含 BUG 修复沉淀 hooks 的分发。

## 内容

- `skills/` — 21 个技能，快照自 Multica g2 工作区（`bin/sync-from-multica.sh` 可重新同步）：
  code-review, implement, own-frontend-design, own-multica-doc-edit, own-multica-task-dispatch,
  own-multica-task-pipeline, own-qa-ledger-doc, own-req-db-design, own-req-er-diagram,
  own-req-grill-decisions, own-req-to-delivery-pipeline, own-requirements-to-task-packet,
  pmspec-apply, pmspec-apply-artifacts, pmspec-explore, pmspec-init, pmspec-propose,
  pmspec-review, pmspec-update, to-issues, to-spec
- `hooks/own-bugfix-capture/` — BUG 修复沉淀 hooks（PostToolUse 识别修复类改动 / Stop 校验 bugfix 索引 / SessionStart 提示），规范内核是 `own-bugfix-doc`。

## 一键安装

```bash
./install.sh                    # 交互式选目标
```

| 目标 | 技能安装位置 | 形态 |
| --- | --- | --- |
| claude-code | `~/.claude/skills/` | symlink |
| opencode | `~/.config/opencode/skills/` | symlink |
| codex | `~/.codex/skills/` | symlink |
| pi | `~/.pi/agent/skills/` | symlink |
| omp | `~/.omp/agent/skills/` | symlink |
| skills-manager | `~/.skills-manager/skills/` | copy（权威中央库） |

```bash
# 非交互
./install.sh --skills claude-code,codex --hooks claude-code,magpie
./install.sh --all            # 全部目标
./install.sh --skills ... --force   # 已存在同名非本仓库副本时, 备份后覆盖
```

BUG 修复 hooks 目标（`--hooks`）：

| 目标 | 动作 |
| --- | --- |
| claude-code | 注册 3 个 hook 进 `~/.claude/settings.json`（PostToolUse/Stop/SessionStart） |
| codex | 注册进 `~/.codex/hooks.json`（SessionStart 直连；PostToolUse/Stop 经 codex-hook-adapter） |
| magpie | 在 `~/.config/magpie/library/skills/` 放 `own-bugfix-capture` 软链 |

hook 脚本权威位置 `~/.skills-manager/skills/own-bugfix-capture/`（无 skills-manager 时回退 `~/.local/share/vibe-skills-hub/hooks/`），与 magpie 库软链、claude/codex 注册串保持一致。

## 升级提醒（参考 GStack）

- 仓库根 `VERSION` 是升级信号：改了 `skills/` 或 `hooks/` 就 bump。
- 安装后 `~/.local/share/vibe-skills-hub/bin/update-check` 对比远程 `main` 的 VERSION：
  - 新版本 → 打印 `UPGRADE_AVAILABLE <旧> <新>`（Claude Code / Codex 的 SessionStart hook 已注册，开场自动可见）
  - 远端不可达 → `CHECK_FAILED ... UNKNOWN, not up-to-date`（绝不假装最新）
  - `--snooze` 暂缓（24h → 48h → 7d 递进），`--force` 强制重查
  - `~/.config/vibe-skills-hub/auto-upgrade` 存在时自动执行升级
- 升级：`~/.local/share/vibe-skills-hub/bin/upgrade` = `git pull` + 按安装记录重装。

symlink 安装的 agent（claude-code/opencode/codex/pi/omp）`git pull` 后即刻生效，无需重装；skills-manager 副本与 hook 脚本由 `upgrade` 重新落地。

## 维护（仓库侧）

```bash
bin/sync-from-multica.sh          # 从 Multica g2 工作区同步技能快照
bin/sync-from-multica.sh --check  # 只比对
# 有差异 → 核对 → bump VERSION → 提交推送
```

## 状态目录

`~/.config/vibe-skills-hub/`：`installed.json`（目标记录）、`version`（已装版本）、`last-update-check`（缓存）、`update-snoozed`（暂缓）。
