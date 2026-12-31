#!/usr/bin/env bash
# sync-from-multica.sh — 从 Multica 工作区重新拉取技能快照到 skills/。
#
# 用法: ./bin/sync-from-multica.sh [--workspace g2] [--check]
#   --check  只比对不写入, 输出差异清单
#
# 来源: Multica workspace skills REST API (快照制, 本地改过不回推)。
# PAT 取 ~/.claude.json → mcpServers["multica-g2"].headers.Authorization。
# 有差异时: 手动 bump VERSION 并提交, 客户端才会收到升级提醒。
set -euo pipefail
REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
API="${MULTICA_API:-http://100.102.21.108:3000}"
WS="g2"
CHECK=0
[ "${1:-}" = "--workspace" ] && WS="$2"
[ "${1:-}" = "--check" ] && CHECK=1

PAT=$(python3 -c "
import json
d=json.load(open('$HOME/.claude.json'))
for k in ('multica-g2','multica-own'):
    try:
        print(d['mcpServers'][k]['headers']['Authorization'].split('Bearer ')[1]); break
    except Exception: pass
")
[ -n "$PAT" ] || { echo "取不到 Multica PAT (~/.claude.json mcpServers)" >&2; exit 1; }

python3 - "$API" "$WS" "$REPO" "$PAT" "$CHECK" <<'PY'
import json, sys, urllib.request, hashlib, os
api, ws, repo, pat, check = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4], sys.argv[5] == "1"
def get(url):
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + pat})
    return json.load(urllib.request.urlopen(req, timeout=15))
items = get(f"{api}/api/skills?workspace_slug={ws}")
if isinstance(items, dict): items = items.get("skills") or items.get("data")
added, updated, unchanged, removed = [], [], [], []
seen = set()
for s in items:
    full = get(f"{api}/api/skills/{s['id']}?workspace_slug={ws}")
    name = full.get("name"); seen.add(name)
    base = os.path.join(repo, "skills", name)
    meta_p = os.path.join(base, ".multica-meta.json")
    old_sha = None
    if os.path.exists(meta_p):
        old_sha = json.load(open(meta_p)).get("content_sha256")
    new_sha = hashlib.sha256((full.get("content") or "").encode()).hexdigest()
    for f in (full.get("files") or []):
        if f.get("path"):
            new_sha = hashlib.sha256((new_sha + (f.get("content") or "")).encode()).hexdigest()
    if old_sha is None: added.append(name)
    elif old_sha != new_sha: updated.append(name)
    else: unchanged.append(name)
    if check or old_sha == new_sha: continue
    os.makedirs(base, exist_ok=True)
    open(os.path.join(base, "SKILL.md"), "w", encoding="utf-8").write(full.get("content") or "")
    for f in (full.get("files") or []):
        p = f.get("path")
        if not p: continue
        fp = os.path.join(base, p)
        os.makedirs(os.path.dirname(fp), exist_ok=True)
        open(fp, "w", encoding="utf-8").write(f.get("content") or "")
    json.dump({"multica_id": full.get("id"), "updated_at": full.get("updated_at"),
               "content_sha256": new_sha,
               "files": [f.get("path") for f in (full.get("files") or [])]},
              open(meta_p, "w"), ensure_ascii=False, indent=1)
for d in sorted(os.listdir(os.path.join(repo, "skills"))):
    if d not in seen and os.path.isdir(os.path.join(repo, "skills", d)):
        removed.append(d)
print(f"远端 {len(seen)} 个技能 (workspace={ws})")
for label, lst in (("新增", added), ("有更新", updated), ("远端已删", removed)):
    for n in lst: print(f"  {label}: {n}")
if not check and (added or updated or removed):
    print("→ 有变化: 逐项核对后 bump VERSION 并提交, 安装端 update-check 才会提醒升级")
elif check and (added or updated or removed):
    print("→ --check 未写入; 去掉 --check 执行同步")
else:
    print("  无差异")
PY
