---
name: own-multica-task-dispatch
description: 把仓内「开发任务清单」（own-requirements-to-task-packet 产出，如 docs/需求/changes/G2-x-<需求>/需求开发任务清单.md）或 Multica 立项文档表格推送到 Multica g2 工作区：清单 doc + 开发父单 + 每个 T 一条子单（默认不指派、待领取；用户明确要求派给具体人时才指派），并可按工作日历排 due_date。当用户说「推送任务到 multica」「发放任务清单」「建父单子单」「任务清单上 multica」「任务发放」「排每个人的截止时间」「任务排期」时使用。
triggers:
  - 推送任务
  - 发放任务清单
  - 父单子单
  - 任务发放
  - 任务排期
  - 截止时间
---

# Multica 任务发放（开发任务清单 → 父单+子单）

> 定位：上游 `own-requirements-to-task-packet`（生成清单）→ 本 skill（发放到 multica）→ `own-multica-task-pipeline`（接单处理）。整体编排见 `own-req-to-delivery-pipeline`（11 节点：N1 接 multica 任务 → … → N8 任务清单 → N9 推送 Multica → N10 开发与提交 → N11 QA 核验）。**发放后每个动作都要在对应 Multica 任务上评论留痕**（本 skill 负责发放那一步的评论）。
> 平台 REST 端点、认证（PAT 来源 magpie library）、坑（快照、files[]、状态机）全部见 `own-multica-config`，本文件不重复。发放动作优先用 MCP 工具 `mcp__multica-g2__create_doc / create_issue / search / add_comment`（覆盖全部所需）；无 MCP 时按 own-multica-config 的 REST 表。

## 硬规则

1. **发放是外发动作**：拟建父单+子单清单（标题/状态/依赖/优先级）先给用户过目，批准后才创建。
2. **幂等**：创建前必须先 `search` 需求名与「开发-」前缀的父单（标题 `开发-<需求名>`；历史旧口径 `<需求名>·开发` 也算命中）；命中已建父单或同名子单 → 停，报告已有 issue 号，只补缺，不重建。
3. **默认不指派 assignee**：create_issue 带 assignee + active status（如 todo）会**立即派发**。待领取单一律 assignee 留空。**用户明确要求「派给某某 / 分配给这三个人」时才指派**，此时 assignee 必须用成员的 **user_id**（不是 member id，见 §Multica CLI 口径）。**若清单要同时记「开发负责人 / 审核负责人 / 测试负责人」三个人**，assignee 装不下（单值），改用三个 `actor` 自定义属性，见 `own-multica-config` §三个角色负责人，CLI 写法 `mc issue property set <G2-xx> --name "审核负责人" --value "郭忠虎"`。
4. **待定项不建子单**：状态为「待口径拍板 / 待范围确认」等非「待发放」的 T 不建子单，在父单 description 列为 blocking 项。
5. **依赖顺序创建**：先建无依赖 T，再建有依赖 T，Blocked by 才能引用真实 issue identifier；禁止文字占位。
6. **来源先读最新**：清单/立项文档必须**当场重新读一次**取最新 revision（他人可能已改，revision 会漂移），不要沿用上一轮快照。表格按列解析，并**校验每行单元格数与列语义**（见 §表格串位）。
7. **一个任务一条单**：源表里一行 = 一条子单；同一功能的多个二级菜单若在源表**分行**就分行建单，不合并成一条。
8. **排期按工作日，且 start/due 一次写全**：start_date 与 due_date 都只按工作日历推进（周末与法定节假日不算，**调休上班的周末算工作日**）；每人各自从指定日期并行开工，任务在个人内串行占用工作日；父单 start 取最早子单、due 取最晚子单。**用户往往会先要「截止时间」、再补「开始时间」——排期时一次把两个字段都算好写上，别等第二轮返工。**
9. **发放即要评论（2026-12-24 属主定）**：建单完成后**每条子单都要 `add_comment` 一条派发上下文**（来源需求与清单路径 / 父单与兄弟单号 / 本单验收要点 / 下一步＝接单后跑什么 / 谁来接），父单留一条发放汇总评论（父单号 + 子单号列表 + blocking 项）。没评论＝发放这一步没做完。
10. **标题必须带「开发-」前缀（2026-12-25 属主定）**：本 skill 建出来的**每一条** issue（父单与全部子单）标题**必须**以 `开发-` 开头，用来在 Multica 里一眼区分「开发任务」与需求单、缺陷单等其他类型。父单＝`开发-<需求名>`，子单＝`开发-T<n> <任务名>（<端>）`。前缀是**硬性**的：清单里任务名本身带不带「开发」都不影响，前缀照加；已有单缺前缀时按 §幂等 处理（不要顺手改标题，避免与别的单混淆）。
11. **parent 归属三级判定（2026-12-31 属主定）**：建单或补挂 parent 一律按此判定，不凭手感。①来源主任务**明确**（需求编号、描述「来源需求单/所属需求」、清单路径可唯一映射到一条需求主任务）→ **必须** `parent_issue_id` 挂到该主任务本身，**禁止挂总清单单或顶层**（G2-54 教训：旧「兄弟挂法」把 15 条开发父单全挂到了总清单 G2-54 下，2026-12-31 已全部改挂）；②映射**不唯一/存疑**（多个候选主任务、标题对不上号、口径变更跨需求）→ **不要擅自挂**，给属主**推荐建议**（候选单号 + 依据一句话），确认后再挂；③**确实无**对应主任务 → 才允许直接建在顶层。归属调整完成后：父单（或总清单单）`add_comment` 留痕（带 `idempotency_key`，列完整映射表），总清单描述里的映射表同步更新。

## 流程

1. **解析清单**：读开发任务清单——总表（`# | 任务 | 端 | 依赖 | 优先 | 状态`）+ 各 `## T*` 小节（含验收）+「通用验收与流程要求」的口径速查表。跳过状态非「待发放」的行。
2. **定位需求单**：从清单路径提取需求编号（`G2-\d+`），在 workspace 里搜到需求 issue（CLI：`issue list --limit 100 --offset N --output json` 后本地过滤）；找不到就问用户，不猜。
3. **建清单 doc**：`create_doc`，标题「<需求名> 开发任务清单」，全文照抄，拿 URL。需求单已有等价 doc 则复用不重建。
4. **建开发父单**：
   - 标题：`开发-<需求名>`（**必须带「开发-」前缀**，见硬规则 10）
   - parent_issue_id：**来源需求单本身**（2026-12-31 属主改定；旧口径「需求单的父级（兄弟挂法）」会把开发父单挂到总清单单下，已废弃）。来源需求单不明确时按硬规则 11 三级判定：不唯一 → 给推荐建议待属主确认；确实无 → 才挂顶层
   - status=todo，assignee 留空
   - description：仓内清单路径 + doc 链接 + 发放口径（子单按 T 号一条一单，领取后走 `own-multica-task-pipeline`）+ blocking 项列表（待口径/待范围的 T 号与原因）
5. **建子单**（每个可发放 T 一条，按依赖顺序）：
   - 标题：`开发-T<n> <任务名>（<端>）`（**必须带「开发-」前缀**，见硬规则 10）
   - parent_issue_id = 开发父单；assignee 留空
   - status：依赖全部就绪 → `todo`；依赖未就绪 → `backlog`
   - priority：P0=high，P1=medium，P2=low，无=none
   - body 按下方模板
6. **回填 + 评论留痕**：清单「更新记录」表加一行（日期 / 变更=发放到 multica：父单+子单号列表 / 来源）；需求单 `add_comment` 一条发放完成评论（列出父/子单号）；**每条子单再 `add_comment` 一条派发上下文**（来源需求与清单路径 / 父单与兄弟单号 / 本单验收要点 / 下一步 / 谁来接），父单留一条发放汇总评论（子单号列表 + blocking 项）。写评论带 `idempotency_key` 防重复。
7. **汇报**：输出表格——issue identifier / 标题 / 状态 / 依赖 / 链接；注明未发放项与原因。

## Multica CLI 口径（issue 侧）

MCP 工具 `mcp__multica-g2__*` **不保证注入到当前会话**（工具列表里没有就按下面 CLI 走）。CLI 路径与认证见 `own-multica-config`。

```bash
M=/Applications/Multica.app/Contents/Resources/app.asar.unpacked/resources/bin/multica
mc() { $M --profile desktop-100.102.21.108-3000 \
            --workspace-id aa5d59eb-9b84-4dbf-b47d-368a4e558559 "$@"; }
mc project list --output json          # 项目 id（按 title 取，如 xlm-scrm）
mc workspace member list --output json # 成员 id / user_id / name / email
mc issue list --project <project-id> --output json
```

坑：

- **全局 flag 必须放在子命令前面**：`$M --profile X --workspace-id Y issue create ...`。放在后面报 `unknown flag`。
- **zsh 不对未加引号的变量做分词**：`P="--profile a --workspace-id b"; $M $P issue list` 会被当成**一个**参数，报 `unknown command "list"`。用上面的 shell 函数或字面量参数，别用裸变量。
- **assignee 用 user_id，不是 member id**：`workspace member list` 同时给 `id` 与 `user_id`，issue 返回的 `assignee_id` 等于 **user_id**。传错会指派失败或指派到别的对象。
- **`issue list --limit` 上限 100**，更多用 `--offset` 翻页后合并。
- **本版本 CLI 的 `issue search` 不可用**（help 里有，实际报 `unknown command`）：改用 `issue list` + `jq` 本地过滤做幂等检查。
- **建单加 `--no-start`**：避免创建/改状态时触发 agent run（指派给人时尤其要加）。
- 建子单：`issue create --title --description-file <file> --project <pid> --parent <父单uuid> --assignee-id <user_id> --status todo --no-start --output json`。
- 改截止日期：`issue update <G2-xx> --due-date YYYY-MM-DD --no-start --output json`。

## 排期（工作日历 → start_date + due_date）

```bash
S=~/.skills-manager/skills/own-multica-task-dispatch/scripts/schedule-due-dates.py
python3 "$S" --plan plan.json --start 2026-12-24            # 只算不写
python3 "$S" --plan plan.json --start 2026-12-24 --print-calendar  # 先核工作日历
python3 "$S" --plan plan.json --start 2026-12-24 --parent G2-40 --apply  # 写回
```

`plan.json`：`{"负责人": [["G2-42", 17], ["G2-51", 0.75]], ...}`。

> 脚本位置：`~/.skills-manager/skills/...` 是 **Mac 本机中央库**路径；**工作区 agent 用的是 skill 附件里的 `scripts/schedule-due-dates.py`**（随 skill 的 `files[]` 一起上传）。两边内容同一份，改动后两边都要更新（见 `own-multica-config` §工作区 Skill Management 的同步纪律）。

- 口径：每人从 `--start` **并行**开工；个人内任务**串行**占用工作日；0.75 人天落在下一个工作日；**任务开始日 = 占用区间第一个工作日，截止日 = 累计人天向上取整对应的工作日**（相邻半天任务可同日交接）；父单 start = 最早子单、due = 最晚子单。
- 脚本内置当年法定节假日与调休上班日（当前为 2027 年安排），**每年国务院办公厅另发通知，用前核对**；对不上用 `--holiday` / `--workday` 临时覆盖。
- `--apply` 一次写入 start_date + due_date（`issue update --start-date --due-date --no-start`）；排完要**逐条 `issue list` 复核**两个日期，再报给用户。

## 表格串位（源表单元格里值错位）

源文档常被人手工改动，可能出现「时间列写着金额、A 档列写着天数」这类**整行右移/左移一位**。

- 解析时**校验每行单元格数一致**，并做**列语义抽查**：时间列应以「天」结尾、金额列应为纯数字。
- 发现串位：**按上下文纠正后再登记**（例如 时间=0.75天 / A=500 / B=348 / C=212），并在汇报里**明确提示文档该行有问题**，问用户要不要顺手修正文档——不要默默照抄错值，也不要擅自改文档。

## 子单 body 模板

```markdown
## What to build

<该 T 小节的目标，端到端行为描述；不写层内实现细节与具体文件路径>

## 验收标准

- [ ] <清单小节验收条目逐条>
- [ ] 带「没有实现会红」的断言（后端=单测/对账 SQL；前端=关键交互断言；写不出在 commit body 注明无自动化回归）

## Blocked by

- <前置子单 identifier>（或 `None - can start immediately`）

## 上下文

- 任务清单：<doc URL>（仓内 `<清单路径>`）
- 口径速查表：<清单口径速查表全文摘录——发放时随任务带上下文>
- 领取后流程：`own-multica-task-pipeline`（接单→按规模裁剪→分支→实现→MR→收尾清单）
```

## 属性打标（发放后批量给 issue 写自定义属性）

场景：发放后按业务口径给子单打标（2026-12-30 实例：G2-40 下 13 条子单标「是否是主任务=是」，区分主任务与其下层切片单）。MCP `update_issue` **没有 properties 参数**；CLI 随桌面端 App 装——**本机（jie）没装 Multica 桌面端**，`/Applications/Multica.app/.../bin/multica` 不存在，CLI 路径整条失效，直接走 REST：

```bash
# PAT 兜底（无桌面端 profile ~/.multica/profiles/... 时）：magpie 注册进 Claude Code 的 MCP 配置里现成就有
T=$(python3 -c "import json;d=json.load(open('$HOME/.claude.json'));print(d['mcpServers']['multica-g2']['headers']['Authorization'].split()[1])")
B=http://100.102.21.108:3000
# 1) 列属性定义：拿 property id；select 属性再拿 config.options[] 里选项 id
curl -s -H "Authorization: Bearer $T" "$B/api/properties?workspace_slug=g2"
# 2) 逐条写值；select 属性 value 必须传**选项 id**（传选项名报 value must be one of the option ids）
V=<option-uuid>; P=<property-uuid>
for ID in G2-41 G2-42 G2-43; do
  curl -s -X PUT -H "Authorization: Bearer $T" -H 'Content-Type: application/json' \
    -d "{\"value\":\"$V\"}" "$B/api/issues/$ID/properties/$P?workspace_slug=g2"
done
```

坑：

- REST 路径的 issue 位置**可直接用 identifier**（`G2-41`），不必先换算 UUID。
- 属性不存在时不要猜 id：先 `GET /api/properties` 按名字核对（属性定义只有人类 owner/admin 能建；本例「是否是主任务」select 是用户当天在 UI 建好的）。
- 批量写完**抽最后一条 GET 回读复核**（`GET /api/issues/<ID>?workspace_slug=g2` 看 `properties` 值袋）。
- 属性定义、值袋格式、actor 传 `member:<uuid>` 等详见 `own-multica-config` §写属性的 REST 面。

### 按父单批量打标全部子任务 + 汇总表回填父单描述（2026-12-30 G2-54 实战）

任务形态：「把 <父单> 下子任务按规则标『是否是主任务』」，规则常是标题机械判定（如标题以「开发」结尾→否，其余→是）。流程：

1. **取全部子任务**：单条 issue 响应**没有 `children` 字段**，`blocking/blocked_by` 也不装子任务——唯一路径 = `GET /api/issues?workspace_slug=g2&limit=100&offset=N` 全量翻页，本地按 `parent_issue_id == 父单uuid` 过滤。**坑：list 端点返回键是 `issues` + `total`，不是 `data`**；`data.get('data')` 拿空数组且 `len(batch)<100` 让翻页循环静默 break，得 0 条还不报错——子任务数对不上先核对返回键。
2. **机械判定先过边界案例**：「以开发**结尾**」≠「开发-**前缀**」（G2-54 下 6 条 `开发-` 开头单按结尾规则判『是』）。判完把边界单号列给用户，别只报总数；用户口径不同只重写那几条。
3. **批量 PUT + 回读复核**：逐条 `PUT /api/issues/<identifier>/properties/<P>`；复核抽「两值 + 边界」三条（如 是/否/前缀单），比只抽最后一条更能抓判定错。
4. **父单评论留痕**：`add_comment` 带 `idempotency_key`，汇总值/条数/边界案例/复核结果。
5. **汇总表回填父单描述**：MCP `update_issue` 支持 `description` 全量替换 + `description_base_revision` 乐观锁（空描述=0；写后 `description_revision` +1）。78 行大表用 python 拼 markdown（单元格内 `|` 转义成 `\|`），别手拼；写完 `GET` 回读 description_revision 与表格行数。
6. **表加列/改结构＝全量重写，别逐行 description_edits**（2026-12-30 G2-54 加「备注」列实证）：`description_edits` 只适合单行小改（如往某单元格补一句）；整表加列要动表头+全部 78 行，逐条 edit 又长又脆。行数据留在本地 `/tmp/*.json`（identifier+title），python 重建全表后走 **REST `PUT /api/issues/{id}?workspace_slug=g2`，body `{"description": ...}`——该端点收 description（实测 desc_rev 3→4）**，比 MCP 传 5KB 内联省 token；写完回读 desc_rev + 数据行数 + 目标行。
7. **长备注进独立列，不塞任务名单元格**：脚本路径、佐证链接这类长文本放「备注」列并反引号包路径，任务名保持短、可读、可排序——用户验收时会按列扫。

## 验收

- **所有新建 issue 的标题都以 `开发-` 开头**（父单 `开发-<需求名>`、子单 `开发-T<n> <任务名>（<端>）`），逐条 `issue list` 回读复核。
- 每条子单在 multica 可独立接单（状态/指派/评论独立）。
- Blocked by 全部指向真实 issue identifier。
- 源表一行 = 一条子单，**没有合并**；已发条数 = 源表应发条数。
- assignee：默认无（待领取）；用户要求派给具体人时，每条子单的 assignee = 该人 **user_id**，且已复核。
- 有排期时：每条子单 start/due 均已回读复核，父单 start = 最早子单、due = 最晚子单，工作日跳过周末与法定节假日（含调休上班日）。
- 清单更新记录已回填；发放前有用户批准记录。
- **每条子单都有一条派发上下文评论**（做了什么/上下文/下一步/谁接），父单有一条发放汇总评论。

Evidence: 设计自 2026-12-18 G2-9 发放方案会话（父单+子单形态用户确认）；**2026-12-23 首次实跑**（洗脸猫 SCRM 二阶段立项 → Multica 项目 xlm-scrm：1 父单 G2-40 + 13 条子单 G2-41…G2-53，逐一指派卓德广/郭忠虎/肖东，随后按工作日历排期 start/due 2026-12-24…2027-01-26；assignee 必须用 user_id、排期脚本与表格串位坑均为本次踩出）；**2026-12-30 G2-54 实跑**（NO-12-23 优化调整内容：83 条子任务按标题结尾规则批量打标「是否是主任务」（5 否 78 是，6 条前缀边界单先报用户），78 条主任务表经 update_issue 回填父单描述；issues 键名坑为本次踩出）。

## 相关

- 文档内容读写（`doc get/update`、表格列重算、revision 冲突、桌面端缓存不同步）见 `own-multica-doc-edit`。
- 平台地址、PAT、工作区 skill 上传与绑定见 `own-multica-config`。
- 接单后的处理流程（状态流转 → 分级裁剪 → 实现 → MR）见 `own-multica-task-pipeline`。
- **2026-12-30 变更**：新增 §属性打标——发放后批量写 issue 自定义属性的 REST 兜底（MCP 无 properties 参数、本机无桌面端 CLI 失效时：PAT 从 `~/.claude.json` mcpServers 的 Authorization 取；select 属性 value 必须传选项 id；issue 路径可直接用 identifier；写完回读复核）。
- **2026-12-30 变更（G2-54 实战）**：§属性打标新增「按父单批量打标全部子任务 + 汇总表回填父单描述」小节——子任务只能全量翻页按 `parent_issue_id` 本地过滤（单条响应无 children 字段）；list 端点返回键是 `issues` 不是 `data`（拿错键翻页静默 0 条）；标题机械判定先报边界案例（结尾≠前缀）；描述回填用 `update_issue` 的 `description` + `description_base_revision`（空描述=0），大表 python 拼。
- **2026-12-31 变更（G2-54 加备注列实战）**：回填小节补第 6/7 条——表加列/改结构走 REST `PUT /api/issues/{id}` 全量重写 `description`（该端点收 description，实测 desc_rev 3→4），`description_edits` 只留单行小改；长备注（脚本路径等）进独立「备注」列反引号包裹，不塞任务名单元格。
- **2026-12-25 变更**：新增硬规则 10「标题必须带「开发-」前缀」——父单标题由 `<需求名>·开发` 改为 `开发-<需求名>`，子单标题由 `T<n> <任务名>（<端>）` 改为 `开发-T<n> <任务名>（<端>）`；幂等检索口径同步为「开发-」前缀（兼容历史旧口径 `<需求名>·开发`）。
- **2026-12-24 变更**：新增硬规则 9「发放即要评论」与流程第 6 步的评论留痕——每条子单评论派发上下文、父单评论发放汇总；定位注记补上 11 节点编排层（N8 推送 Multica）。
