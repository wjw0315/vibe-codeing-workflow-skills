#!/usr/bin/env bash
# 把 bug 修复沉淀的三个 hook 注册进 Claude Code 的 settings.json（幂等）。
# 优先用 magpie 库里的固定路径，这样各机器注册出来的命令串一致、magpie 也能统一接管。
set -euo pipefail

HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
LIB="$HOME/.config/magpie/library/skills/own-bugfix-capture/hooks"
# 用 ~ 写死库里的路径，各机器注册出来的命令串一致，magpie 也能统一接管
if [ -f "$LIB/bugfix_stop.py" ]; then
  HOOKDIR='~/.config/magpie/library/skills/own-bugfix-capture/hooks'
else
  HOOKDIR="$HERE"
fi

SETTINGS="$HOME/.claude/settings.json"
mkdir -p "$(dirname "$SETTINGS")"
if [ ! -f "$SETTINGS" ]; then
  printf '{\n}\n' > "$SETTINGS"
fi
cp "$SETTINGS" "$SETTINGS.bak-bugfix-$(date +%Y%m%d-%H%M%S)"

python3 - "$HOOKDIR" "$SETTINGS" <<'PY'
import json, sys
hookdir, path = sys.argv[1], sys.argv[2]
with open(path, encoding="utf-8") as fh:
    d = json.load(fh)
hooks = d.setdefault("hooks", {})

def add(event, matcher, cmd):
    entries = hooks.setdefault(event, [])
    for entry in entries:
        for hook in entry.get("hooks", []):
            if hook.get("command") == cmd:
                print("已注册  %s" % event)
                return
    entry = {"hooks": [{"type": "command", "command": cmd}]}
    if matcher:
        entry["matcher"] = matcher
    entries.append(entry)
    print("新增    %s" % event)

add("PostToolUse", "Edit|Write", "python3 %s/bugfix_post_tool_use.py" % hookdir)
add("Stop", None, "python3 %s/bugfix_stop.py" % hookdir)
add("SessionStart", None, "python3 %s/bugfix_session_start.py" % hookdir)

with open(path, "w", encoding="utf-8") as fh:
    json.dump(d, fh, ensure_ascii=False, indent=2)
    fh.write("\n")
PY

echo "设置文件：$SETTINGS"
echo "hook 目录：$HOOKDIR"
