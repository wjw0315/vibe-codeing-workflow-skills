#!/usr/bin/env python3
"""Claude Code Stop hook: 修完 bug 却没留记录时，拦一次让 Claude 补索引行。

- 只在项目里已有 docs/bugfix/ 时生效（项目自己选了这项规范才管）
- stop_hook_active 为 true 时放行（避免死循环；Claude Code 另有 block 上限）
- 误报治理（2026-12-17，owner 要求：识别出确实是 BUG 处理才进判断流程）：
  ① 会话意图过滤 —— 读 transcript_path 的用户消息，没有 BUG 信号词直接放行；
  ② 路径过滤 —— docs/ 下的改动、git 未跟踪的新建文件不算代码修复，过滤后没有候选就放行。
- 输出 {"decision":"block","reason":"..."} 让这一轮继续，去补 docs/bugfix/README.md
"""
import json
import os
import re
import subprocess
import sys
import time

STATE_DIR = os.path.expanduser("~/.claude/bugfix-capture/state")

# 用户消息里的 BUG 信号；一个都没有说明这不是处理 BUG 的对话
INTENT = re.compile(
    r"(?i)(\bbugs?\b|hotfix|regression|缺陷|报错|崩溃|复发|排查|修复|死锁|回归"
    r"|禅道|生产问题|阻断了|看板异常|复现)"
)

# 斜杠命令/skill 正文展开免疫（2026-12-31 误报根因，owner 指出）：宿主把命令与 skill 全文
# 注入为 user 消息，正文常含 BUG/修复字样（如流水线 skill 的「禅道生产 BUG 闭环」表），
# 不是用户真实输入。命中这些标记或超长的 user text 一律不作为 BUG 意图信号。
COMMAND_EXPANSION = re.compile(r"(<command-name>|<command-message>|<command-args>|<local-command|Caveat: )")
MAX_REAL_INPUT_LEN = 6000

# 功能开发定性（owner 2026-12-31 定：功能开发不是 BUG 处理，不得拦）：
# 候选文件所在仓分支名走 bugfix/fix/hotfix 前缀，或 HEAD 提交为 fix 类型才算 BUG 修复；
# feature 分支 + feat 提交 = 功能开发，放行。
BUGFIX_BRANCH = re.compile(r"(^|/)(bugfix|fix|hotfix)[-/]", re.I)
BUGFIX_COMMIT = re.compile(r"^fix[(:：\s]", re.I)


def transcript_has_bug_intent(data):
    """读会话 transcript，任一用户消息带 BUG 信号词即认为在处理 BUG。
    transcript 缺失或读不了时返回 False（放行：不误拦非 BUG 对话优先）。"""
    path = data.get("transcript_path")
    if not path or not os.path.exists(path):
        return False
    try:
        with open(path, encoding="utf-8", errors="ignore") as fh:
            for line in fh:
                if not INTENT.search(line):
                    # 快速预筛：整行不含信号词就不用解析 JSON
                    continue
                try:
                    entry = json.loads(line)
                except Exception:
                    continue
                if entry.get("type") != "user":
                    continue
                content = (entry.get("message") or {}).get("content")
                texts = []
                if isinstance(content, str):
                    texts.append(content)
                elif isinstance(content, list):
                    for block in content:
                        if isinstance(block, dict) and block.get("type") == "text":
                            texts.append(block.get("text") or "")
                # 只认用户真实输入：命令展开/超长注入不算 BUG 意图信号
                real = [t for t in texts if not COMMAND_EXPANSION.search(t) and len(t) <= MAX_REAL_INPUT_LEN]
                if any(INTENT.search(t) for t in real):
                    return True
    except Exception:
        return False
    return False


def is_untracked(project, rel):
    try:
        out = subprocess.run(
            ["git", "-C", project, "status", "--porcelain", "--", rel],
            capture_output=True, text=True, timeout=5,
        ).stdout
        return out.startswith("??")
    except Exception:
        return False


def work_is_bugfix(fixes):
    """按分支/提交给本轮改动定性（owner 2026-12-31）：候选文件所在仓任一命中
    bugfix 类分支或 fix 类型提交 → BUG 处理；全部为 feature 类 → 功能开发，放行。
    git 全部不可用时保守返回 True（宁拦勿漏）。"""
    checked = 0
    for v in fixes.values():
        f = v.get("file", "")
        d = os.path.dirname(f) or "."
        try:
            branch = subprocess.run(
                ["git", "-C", d, "branch", "--show-current"],
                capture_output=True, text=True, timeout=5,
            ).stdout.strip()
            if branch and BUGFIX_BRANCH.search(branch):
                return True
            subject = subprocess.run(
                ["git", "-C", d, "log", "-1", "--format=%s"],
                capture_output=True, text=True, timeout=5,
            ).stdout.strip()
            if subject and BUGFIX_COMMIT.match(subject):
                return True
            checked += 1
        except Exception:
            return True
    return checked == 0


def code_fix_candidates(fixes, project):
    """过滤掉 docs/ 路径与 git 未跟踪的新建文件，剩下的才算「代码修复」。"""
    kept = []
    for v in fixes.values():
        f = v.get("file", "")
        if project and f.startswith(project):
            rel = os.path.relpath(f, project).replace("\\", "/")
            if rel.startswith("docs/"):
                continue
            if is_untracked(project, rel):
                continue
        kept.append(v)
    return kept


REASON = """本轮改了看起来像 bug 修复的文件，但项目还没有对应的 bugfix 索引记录 —— 按项目规范补一行再结束本轮。

要改的文件：{files}

动作（规范见 skill `own-bugfix-doc`）：
1. 打开 {index}，按现有表头在表格里追加一行（新行插在表头下方，表格只追加不重写；列以该表现状为准）：
   - 日期/最后更新用今天（{today}）
   - 症状标签 2–4 个，用反引号包裹，如 `MySQL` `DDL阻塞`（这是唯一能 grep 到的东西）
   - 根因写已确认的真实原因，不写猜测；没定位就写 `待确认`
   - 状态新登记先写 `待修复`；改完并复测后推进到 `待验证`/`已修复`
   - 没有详情文件时「详情」列写 `—`
2. 排查过程 ≥3 步且有可复用手法，或坑很隐蔽、涉及环境差异时，才另建 {detail_dir}/<日期>-<短题>.md，并在索引行里链接它；同因复发追加到已有详情，不新建文件。
3. 如果项目还没有 docs/bugfix/ 目录，就先建目录并把表格头写进 README.md。

只补索引行即可，不需要重写已修好的代码。补完这次就会正常结束。"""


def main():
    raw = sys.stdin.read()
    if not raw.strip():
        return
    try:
        data = json.loads(raw)
    except Exception:
        return

    if data.get("stop_hook_active"):
        return

    session_id = data.get("session_id", "default")
    state_path = os.path.join(STATE_DIR, session_id + ".json")
    if not os.path.exists(state_path):
        return
    try:
        with open(state_path, encoding="utf-8") as fh:
            state = json.load(fh)
    except Exception:
        return

    fixes = state.get("fixes") or {}
    if not fixes:
        return
    if state.get("index_updated"):
        return

    project = state.get("project") or ""
    index = os.path.join(project, "docs", "bugfix", "README.md")
    try:
        if os.path.exists(index) and os.path.getmtime(index) > float(state.get("started", 0)):
            return
    except Exception:
        pass

    kept = code_fix_candidates(fixes, project)
    if not kept:
        return

    if not work_is_bugfix(fixes):
        return

    if not transcript_has_bug_intent(data):
        return

    files = "\n".join("- %s" % v.get("file", "") for v in kept[-5:])
    detail_dir = os.path.join(project, "docs", "bugfix", "detail")
    reason = REASON.format(
        files=files,
        index=index,
        detail_dir=detail_dir,
        today=time.strftime("%Y-%m-%d"),
    )
    sys.stdout.write(json.dumps({"decision": "block", "reason": reason}, ensure_ascii=False))
    sys.stdout.write("\n")


if __name__ == "__main__":
    try:
        main()
    except Exception:
        pass
