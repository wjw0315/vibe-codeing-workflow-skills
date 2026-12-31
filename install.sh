#!/usr/bin/env bash
# vibe-codeing-workflow-skills one-click installer (GStack-style).
#
# Skills install targets : claude-code | opencode | codex | pi | omp | skills-manager
# Bugfix hooks targets   : claude-code | codex | magpie
#
# Usage:
#   ./install.sh                          # interactive target picker
#   ./install.sh --skills claude-code,codex --hooks claude-code,magpie
#   ./install.sh --all                    # all skill targets + all hook targets
#   ./install.sh --skills ... --hooks ... --force   # replace foreign copies (backs up)
#   ./install.sh --skills none --hooks none         # only refresh state/bin (rarely useful)
#
# Layout after install:
#   agent skill dirs      → symlink into this repo (skills/<name>)
#   skills-manager        → copy into ~/.skills-manager/skills/<name> (authoritative central)
#   bugfix hook scripts   → ~/.skills-manager/skills/own-bugfix-capture/  (stable, canonical)
#                           (fallback ~/.local/share/vibe-skills-hub/hooks/ when no skills-manager)
#   magpie library        → symlink own-bugfix-capture → hook scripts dir
#   update tooling        → ~/.local/share/vibe-skills-hub/bin/{update-check,upgrade}
#   state                 → ~/.config/vibe-skills-hub/ (installed.json, version, cache, snooze)
#   upgrade reminder      → SessionStart hook in Claude Code (+ Codex when selected)
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
VERSION="$(head -n1 "$REPO/VERSION")"
STATE_DIR="${VIBE_SKILLS_STATE_DIR:-$HOME/.config/vibe-skills-hub}"
BIN_DIR="${VIBE_SKILLS_BIN_DIR:-$HOME/.local/share/vibe-skills-hub/bin}"
MULTICA_REPO_MARKER="vibe-codeing-workflow-skills"

SKILL_TARGETS=(claude-code opencode codex pi omp skills-manager)
HOOK_TARGETS=(claude-code codex magpie)

SKILLS_SEL=""
HOOKS_SEL=""
FORCE=0
YES=0

usage() { grep '^#' "$0" | sed 's/^# \{0,1\}//'; exit "${1:-0}"; }
[ "${1:-}" = "-h" ] && usage 0

while [ $# -gt 0 ]; do
  case "$1" in
    --skills) SKILLS_SEL="$2"; shift 2 ;;
    --hooks)  HOOKS_SEL="$2"; shift 2 ;;
    --all)    SKILLS_SEL="all"; HOOKS_SEL="all"; shift ;;
    --force)  FORCE=1; shift ;;
    --yes)    YES=1; shift ;;
    *) echo "unknown flag: $1" >&2; usage 1 ;;
  esac
done

# ── interactive picker ────────────────────────────────────────────────
pick() { # pick <prompt> <var> <option...>
  local prompt="$1" var="$2"; shift 2
  if [ -t 0 ]; then
    echo "$prompt"
    local i=1 opt
    for opt in "$@"; do echo "  $i) $opt"; i=$((i+1)); done
    echo "  a) all    n) none"
    local sel
    read -r -p "选择 (逗号分隔, 如 1,3 / a / n): " sel
    case "$sel" in
      a|A) eval "$var=all" ;;
      n|N|"") eval "$var=none" ;;
      *) local out="" j o
         IFS=',' read -ra parts <<< "$sel"
         for p in "${parts[@]}"; do
           p="$(echo "$p" | tr -d ' ')"
           [[ "$p" =~ ^[0-9]+$ ]] || continue
           j=$((p-1)); o=("$@"); [ -n "${o[$j]:-}" ] || continue
           out="${out:+$out,}${o[$j]}"
         done
         eval "$var=$out" ;;
    esac
  fi
}
if [ -z "$SKILLS_SEL" ]; then pick "技能安装到哪些目标?" SKILLS_SEL "${SKILL_TARGETS[@]}"; fi
if [ -z "$HOOKS_SEL" ]; then pick "BUG 修复 hooks 安装到哪些目标?" HOOKS_SEL "${HOOK_TARGETS[@]}"; fi
[ "$SKILLS_SEL" = "all" ] && SKILLS_SEL="$(IFS=,; echo "${SKILL_TARGETS[*]}")"
[ "$HOOKS_SEL" = "all" ] && HOOKS_SEL="$(IFS=,; echo "${HOOK_TARGETS[*]}")"

IFS=',' read -ra _sk <<< "${SKILLS_SEL:-}"
IFS=',' read -ra _hk <<< "${HOOKS_SEL:-}"
# "none" → 空数组
[ "${_sk[0]:-}" = "none" ] && _sk=()
[ "${_hk[0]:-}" = "none" ] && _hk=()
valid() { local x; for x in "${@:3}"; do [ "$x" = "$2" ] && return 0; done; return 1; }
for t in "${_sk[@]:-}"; do [ -z "$t" ] && continue; valid "$t" "$t" "${SKILL_TARGETS[@]}" || { echo "bad skill target: $t" >&2; exit 1; }; done
for t in "${_hk[@]:-}"; do [ -z "$t" ] && continue; valid "$t" "$t" "${HOOK_TARGETS[@]}" || { echo "bad hook target: $t" >&2; exit 1; }; done

echo "==> vibe-codeing-workflow-skills v$VERSION"
echo "    skills → ${_sk[*]:-none}"
echo "    hooks  → ${_hk[*]:-none}"

# ── skills ────────────────────────────────────────────────────────────
DEST=""; COPY_MODE=0
skill_dest() { # <target> → 设置 DEST; COPY_MODE=1 表示 copy 目标
  COPY_MODE=0
  case "$1" in
    claude-code)    DEST="$HOME/.claude/skills" ;;
    opencode)       DEST="$HOME/.config/opencode/skills" ;;
    codex)          DEST="$HOME/.codex/skills" ;;
    pi)             DEST="$HOME/.pi/agent/skills" ;;
    omp)            DEST="$HOME/.omp/agent/skills" ;;
    skills-manager) DEST="$HOME/.skills-manager/skills"; COPY_MODE=1 ;;
  esac
}

install_one_skill() { # <target> <name>
  local target="$1" name="$2"
  local src="$REPO/skills/$name"
  skill_dest "$target"   # 设置全局 DEST / COPY_MODE
  local entry="$DEST/$name"
  mkdir -p "$DEST"
  if [ "$COPY_MODE" = "1" ]; then
    if [ -L "$entry" ]; then
      case "$(readlink "$entry")" in
        *"$MULTICA_REPO_MARKER"*) rm -f "$entry" ;;
        *) echo "  跳过 $name@$target: 已有软链指向别处 ($(readlink "$entry"))"; return 0 ;;
      esac
      # rm 后 entry 不存在, 走正常 copy
    fi
    if [ -e "$entry" ] && [ ! -L "$entry" ]; then
      if [ -f "$entry/.installed-by" ] && grep -q "vibe-skills-hub" "$entry/.installed-by" 2>/dev/null; then
        rm -rf "$entry"
      elif [ "$FORCE" = "1" ]; then
        mv "$entry" "$entry.bak-$(date +%Y%m%d-%H%M%S)"
      else
        echo "  跳过 $name@$target: 已存在非本仓库副本 (--force 可覆盖, 会先备份)"; return 0
      fi
    fi
    cp -R "$src" "$entry"
    printf 'vibe-skills-hub v%s\n' "$VERSION" > "$entry/.installed-by"
    echo "  安装 $name@$target (copy)"
  else
    if [ -L "$entry" ]; then
      case "$(readlink "$entry")" in
        *"$MULTICA_REPO_MARKER"*) ;;
        *) echo "  跳过 $name@$target: 已有软链指向别处 ($(readlink "$entry"))"; return 0 ;;
      esac
    elif [ -e "$entry" ]; then
      if [ "$FORCE" = "1" ]; then
        mv "$entry" "$entry.bak-$(date +%Y%m%d-%H%M%S)"
      else
        echo "  跳过 $name@$target: 已存在真实目录 (--force 可覆盖, 会先备份)"; return 0
      fi
    fi
    ln -sfn "$src" "$entry"
    echo "  安装 $name@$target (symlink)"
  fi
}

n_skills=0
for t in "${_sk[@]:-}"; do
  [ -z "$t" ] && continue
  for dir in "$REPO"/skills/*/; do
    [ -d "$dir" ] || continue
    install_one_skill "$t" "$(basename "$dir")"
    n_skills=$((n_skills+1))
  done
done

# ── bugfix hooks ──────────────────────────────────────────────────────
HOOK_SRC="$REPO/hooks/own-bugfix-capture"
# Canonical staging: skills-manager central (matches magpie symlink + codex registrations).
HOOK_STAGE="$HOME/.skills-manager/skills/own-bugfix-capture"
if [ ! -d "$HOME/.skills-manager/skills" ]; then
  HOOK_STAGE="$HOME/.local/share/vibe-skills-hub/hooks/own-bugfix-capture"
fi
stage_hooks() {
  mkdir -p "$HOOK_STAGE"
  cp -R "$HOOK_SRC/SKILL.md" "$HOOK_SRC/hooks" "$HOOK_SRC/install.sh" "$HOOK_STAGE/"
  chmod +x "$HOOK_STAGE"/hooks/*.py 2>/dev/null || true
}
want_hook() { case " ${_hk[*]:-} " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

# settings json mutation helpers (jq-free)
json_add_hook() { # <file> <event> <matcher> <command>
  python3 - "$1" "$2" "$3" "$4" <<'PY'
import json, sys
path, event, matcher, cmd = sys.argv[1:5]
try:
    d = json.load(open(path, encoding="utf-8"))
except Exception:
    d = {}
hooks = d.setdefault("hooks", {})
entries = hooks.setdefault(event, [])
for e in entries:
    for h in e.get("hooks", []):
        if h.get("command") == cmd:
            print("  已注册 %s" % event); sys.exit(0)
entry = {"hooks": [{"type": "command", "command": cmd}]}
if matcher:
    entry["matcher"] = matcher
entries.append(entry)
print("  注册   %s" % event)
json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=2)
open(path, "a", encoding="utf-8").write("\n")
PY
}

if want_hook claude-code || want_hook codex; then
  stage_hooks
  echo "==> bugfix hooks 脚本已就位: $HOOK_STAGE"
fi

if want_hook magpie; then
  MLIB="$HOME/.config/magpie/library/skills"
  if [ -d "$MLIB" ]; then
    entry="$MLIB/own-bugfix-capture"
    if [ -L "$entry" ]; then
      ln -sfn "$HOOK_STAGE" "$entry"; echo "  magpie 库: 软链已更新 → $HOOK_STAGE"
    elif [ -e "$entry" ]; then
      echo "  magpie 库: own-bugfix-capture 已存在且非软链, 未动"
    else
      ln -s "$HOOK_STAGE" "$entry"; echo "  magpie 库: 已建软链 → $HOOK_STAGE"
    fi
  else
    echo "  跳过 magpie: 未找到 $MLIB (先装 magpie 或把 skills-manager 中央库软链进去)"
  fi
fi

if want_hook claude-code; then
  S="$HOME/.claude/settings.json"
  mkdir -p "$(dirname "$S")"; [ -f "$S" ] || echo '{}' > "$S"
  cp "$S" "$S.bak-bugfix-$(date +%Y%m%d-%H%M%S)"
  # magpie 库路径优先 (各机器命令串一致, magpie 统一接管); 无 magpie 则用 staging 路径
  HD="$HOME/.config/magpie/library/skills/own-bugfix-capture/hooks"
  [ -d "$HD" ] || HD="$HOOK_STAGE/hooks"
  json_add_hook "$S" "PostToolUse"  "Edit|Write" "python3 $HD/bugfix_post_tool_use.py"
  json_add_hook "$S" "Stop"         ""           "python3 $HD/bugfix_stop.py"
  json_add_hook "$S" "SessionStart" ""           "python3 $HD/bugfix_session_start.py"
fi

if want_hook codex; then
  HJ="$HOME/.codex/hooks.json"
  mkdir -p "$(dirname "$HJ")"; [ -f "$HJ" ] || echo '{"hooks":{}}' > "$HJ"
  cp "$HJ" "$HJ.bak-bugfix-$(date +%Y%m%d-%H%M%S)"
  SD="$HOOK_STAGE/hooks"
  ADP="$HOME/.skills-manager/skills/own-magpie-config/hooks/codex-hook-adapter.py"
  json_add_hook "$HJ" "SessionStart" "startup|resume|clear|compact" "python3 $SD/bugfix_session_start.py"
  if [ -f "$ADP" ]; then
    json_add_hook "$HJ" "PostToolUse" "apply_patch|Edit|Write" "python3 $ADP --guard bugfix-post --script $SD/bugfix_post_tool_use.py"
    json_add_hook "$HJ" "Stop" "" "python3 $ADP --guard bugfix-stop --script $SD/bugfix_stop.py"
  else
    echo "  跳过 codex PostToolUse/Stop: 未找到适配器 $ADP (装 own-magpie-config 后重跑 install.sh)"
  fi
fi

# ── update tooling + state ────────────────────────────────────────────
mkdir -p "$STATE_DIR" "$BIN_DIR"
cp "$REPO/bin/update-check" "$REPO/bin/upgrade" "$BIN_DIR/"
chmod +x "$BIN_DIR/update-check" "$BIN_DIR/upgrade"
printf '%s\n' "$VERSION" > "$STATE_DIR/version"
python3 - "$STATE_DIR/installed.json" "$REPO" "$(IFS=,; echo "${_sk[*]:-}")" "$(IFS=,; echo "${_hk[*]:-}")" <<'PY'
import json, sys, datetime
path, repo, sk, hk = sys.argv[1:5]
d = {"version": None, "repo": repo,
     "skills_targets": [x for x in sk.split(",") if x],
     "hooks_targets": [x for x in hk.split(",") if x],
     "installed_at": datetime.datetime.now().isoformat(timespec="seconds")}
d["version"] = open(repo + "/VERSION").read().strip()
json.dump(d, open(path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
PY

# 升级提醒: Claude Code SessionStart (技能或 hooks 任一装进 claude-code 就注册)
if want_hook claude-code || valid claude-code x "${_sk[@]:-}"; then
  S="$HOME/.claude/settings.json"
  json_add_hook "$S" "SessionStart" "" "\"$BIN_DIR/update-check\" 2>/dev/null || true"
fi
# Codex SessionStart 提醒 (技能装进 codex 时)
if valid codex x "${_sk[@]:-}"; then
  HJ="$HOME/.codex/hooks.json"
  [ -f "$HJ" ] || echo '{"hooks":{}}' > "$HJ"
  json_add_hook "$HJ" "SessionStart" "startup|resume|clear|compact" "\"$BIN_DIR/update-check\" 2>/dev/null || true"
fi

echo "==> 完成 v$VERSION: ${n_skills:-0} 个技能 × ${_sk[*]:-0} 目标; hooks → ${_hk[*]:-none}"
echo "    升级检查: $BIN_DIR/update-check (--snooze 暂缓 / --force 强查)"
echo "    一键升级: $BIN_DIR/upgrade"
