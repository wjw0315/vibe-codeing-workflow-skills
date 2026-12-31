#!/usr/bin/env python3
"""Claude Code SessionStart hook: 开一个新会话就重置 bugfix 捕获状态。"""
import json
import os
import sys
import time

STATE_DIR = os.path.expanduser("~/.claude/bugfix-capture/state")
MAX_STATE_AGE = 7 * 24 * 3600


def main():
    raw = sys.stdin.read()
    session_id = "default"
    try:
        data = json.loads(raw) if raw.strip() else {}
        session_id = data.get("session_id", "default")
    except Exception:
        pass

    os.makedirs(STATE_DIR, exist_ok=True)
    path = os.path.join(STATE_DIR, session_id + ".json")
    state = {
        "session_id": session_id,
        "started": time.time(),
        "fixes": {},
        "index_updated": False,
    }
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False)
    os.replace(tmp, path)

    now = time.time()
    for name in os.listdir(STATE_DIR):
        p = os.path.join(STATE_DIR, name)
        try:
            if now - os.path.getmtime(p) > MAX_STATE_AGE:
                os.remove(p)
        except Exception:
            pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
