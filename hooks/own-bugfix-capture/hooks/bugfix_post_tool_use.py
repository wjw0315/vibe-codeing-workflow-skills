#!/usr/bin/env python3
"""Claude Code PostToolUse hook: 记录「看起来像 bug 修复」的编辑。

规则来源：magpie library/instructions.md 的「修完 bug 必须沉淀」+ skill own-bugfix-doc。
只在项目里已经有 docs/bugfix/ 目录时才记录；没有就不管，不给无关项目添噪音。

误报治理（2026-12-17，owner 要求：识别出确实是 BUG 处理才进判断流程）：
- 不再命中裸词 fix/fixed/patch —— 它们大量出现在 CSS（position: fixed）、
  标识符（pageSize fixed）里，曾把写原型的会话误判成修 bug。
- 项目相对路径 docs/ 下的改动（需求/原型/设计稿/文档）一律不记录。
- Write 新建且 git 未跟踪的文件 = 新产物，不算对既有代码的修复。

state 文件：~/.claude/bugfix-capture/state/<session_id>.json
"""
import json
import os
import re
import subprocess
import sys
import time

STATE_DIR = os.path.expanduser("~/.claude/bugfix-capture/state")
MAX_STATE_AGE = 7 * 24 * 3600

# 只留强信号词；弱词（fix/fixed/patch）误报率高，砍掉。
STRONG_FIX = re.compile(
    r"(?i)(\bbugs?\b|hotfix|\bregression\b|\bcrash(es|ed)?\b|\bnull\s*pointer\b|\bNPE\b|\bsegfault\b"
    r"|\bdeadlock\b|\bleak\b|\brace\s*condition\b"
    r"|修复|修正|缺陷|报错|崩溃|死锁|回归|卡死|内存泄漏|竞态|误删|误报)"
)
# 这些文件里的 "fix" 多半不是 bug 修复
SKIP_EXT = {".md", ".mdx", ".rst", ".txt", ".log", ".lock", ".po", ".mo"}


def load_state(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return {}


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(state, fh, ensure_ascii=False)
    os.replace(tmp, path)


def added_text(tool_name, tool_input):
    if tool_name == "Write":
        return tool_input.get("content", "") or ""
    if tool_name == "Edit":
        return tool_input.get("new_string", "") or ""
    if tool_name == "MultiEdit":
        return "\n".join(e.get("new_string", "") or "" for e in tool_input.get("edits", []) or [])
    return ""


def file_path_of(tool_name, tool_input):
    return tool_input.get("file_path", "") or ""


def find_project(start_dir):
    """从 start_dir 往上找项目根：含 docs/bugfix/ 的那一层。没找到返回 None。"""
    cur = os.path.abspath(start_dir)
    while True:
        if os.path.isdir(os.path.join(cur, "docs", "bugfix")):
            return cur
        parent = os.path.dirname(cur)
        if parent == cur:
            return None
        cur = parent


def is_untracked(project, rel):
    """git 未跟踪 = 新建文件（新产物），不是对既有代码的修复。git 不可用时保守返回 False。"""
    try:
        out = subprocess.run(
            ["git", "-C", project, "status", "--porcelain", "--", rel],
            capture_output=True, text=True, timeout=5,
        ).stdout
        return out.startswith("??")
    except Exception:
        return False


def main():
    raw = sys.stdin.read()
    if not raw.strip():
        return
    try:
        data = json.loads(raw)
    except Exception:
        return

    tool_name = data.get("tool_name", "")
    tool_input = data.get("tool_input") or {}
    session_id = data.get("session_id", "default")
    path = file_path_of(tool_name, tool_input)
    if not path:
        return

    path = os.path.abspath(path)
    os.makedirs(STATE_DIR, exist_ok=True)
    state_path = os.path.join(STATE_DIR, session_id + ".json")
    state = load_state(state_path)
    state.setdefault("session_id", session_id)
    state.setdefault("started", time.time())
    state.setdefault("fixes", {})
    state.setdefault("index_updated", False)

    # 写了 bugfix 索引 = 已沉淀
    if path.replace("\\", "/").endswith("docs/bugfix/README.md"):
        state["index_updated"] = True
        state["index_updated_at"] = time.time()
        save_state(state_path, state)
        return

    if os.path.splitext(path)[1].lower() in SKIP_EXT:
        save_state(state_path, state)
        return

    project = find_project(os.path.dirname(path))
    if not project:
        save_state(state_path, state)
        return

    # docs/ 下的改动（需求/原型/设计稿/文档）不是代码修复，不记录
    rel = os.path.relpath(path, project).replace("\\", "/")
    if rel.startswith("docs/"):
        save_state(state_path, state)
        return

    # Write 新建且 git 未跟踪的文件 = 新产物，不记录
    if tool_name == "Write" and is_untracked(project, rel):
        save_state(state_path, state)
        return

    text = added_text(tool_name, tool_input)
    if not text or not STRONG_FIX.search(text):
        save_state(state_path, state)
        return

    key = path
    state["fixes"][key] = {
        "file": path,
        "project": project,
        "at": time.time(),
        "snippet": " ".join(text.split())[:200],
    }
    state["project"] = project
    save_state(state_path, state)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
    # 老状态清理
    try:
        now = time.time()
        for name in os.listdir(STATE_DIR):
            p = os.path.join(STATE_DIR, name)
            if now - os.path.getmtime(p) > MAX_STATE_AGE:
                os.remove(p)
    except Exception:
        pass
