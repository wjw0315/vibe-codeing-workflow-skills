---
name: own-multica-doc-edit
description: "读写 Multica 知识库文档的 CLI 工作法：文档 get/update、表格列批量重算与逐行复核、桌面端缓存不同步的判别。当用户给出 Multica 文档链接（/g2/docs/<uuid>）要求改内容、重算金额或工期列、核对文档表格时使用。"
default-enabled: true
triggers:
  - Multica 文档
  - Multica 知识库
  - 改 Multica 文档
  - 重算金额
  - 文档表格重算
---

# Multica 知识库文档读写与表格重算

> 部署/接入/备份运维见 `own-multica-config`；在 Multica 上派发并处理任务见 `own-multica-task-pipeline` 与 `own-multica-task-dispatch`。本文件只管**文档内容读写**。

## 0. 最短路径

**不要先开浏览器。** Multica 桌面端自带 CLI，直接读写知识库文档，比 Orca / Playwright 稳定得多（浏览器要登录态，CLI 复用桌面端 profile）。

```bash
M=/Applications/Multica.app/Contents/Resources/app.asar.unpacked/resources/bin/multica
$M doc get <doc-id> --profile desktop-<host>-<port> --workspace-id <uuid> --output json
$M doc update <doc-id> --profile desktop-<host>-<port> --workspace-id <uuid> \
   --base-revision <rev> --content-file <file.md> --message "改了什么" --output json
```

## 1. 环境与认证

| 项 | 值 |
| --- | --- |
| CLI | `/Applications/Multica.app/Contents/Resources/app.asar.unpacked/resources/bin/multica` |
| profile | `desktop-<host>-<port>`（桌面端连自托管后生成，目录 `~/.multica/profiles/desktop-<host>-<port>/`） |
| 工作区 | `--workspace-id <uuid>`（g2 = `aa5d59eb-9b84-4dbf-b47d-368a4e558559`） |
| doc id | 从链接取末段：`http://100.102.21.108:3000/g2/docs/<uuid>` |

坑：

- **参数是 `--workspace-id`，没有 `--workspace`**（写错直接 `unknown flag: --workspace`）。
- `--profile` 不能省：CLI 按 profile 隔离配置与 workspace，省了会去连 Cloud。
- **zsh 不对未加引号的变量做分词**：`P="--profile a --workspace-id b"; $M $P doc get ...` 会把 `$P` 当成**一个**参数，报 `unknown command`。用 shell 函数或字面量参数（下面 §8 已改成函数写法）。
- 服务端地址 / profile 生成口径见 `own-multica-config`。

## 2. 读

```bash
$M doc get <doc-id> ... --output json      # .revision + .content
$M doc get <doc-id> ... --output content   # 纯 Markdown（文档只有表格时就是整篇）
```

`--output json` 的 `.revision` 是后续写入的凭据，**每次读都要取最新的**。revision 会被他人编辑推进（实测同一份文档两天内从 11 走到 18），上一轮记下的 revision **不能当凭据复用**，写前必读。

## 3. 写

```bash
$M doc update <doc-id> ... --base-revision <rev> --content-file <file.md> --message "<变更说明>"
```

- `--base-revision` 必填，且必须是**最近一次 get 拿到的 revision**。
- 成功返回新的 revision（历史里带 message，便于回溯）。
- 被拒绝（有人同时改了同一段落）时：**重新 get → 在新 content 上重做改动 → 用新 revision 再提**。拿新 revision 重发旧 body 会覆盖别人的编辑。

## 4. 桌面端 UI 不同步（最常见的误判）

服务端已经写进去了，桌面端仍渲染旧表格，于是误以为「没写进去」并重复操作。

- **判据以服务端为准**：CLI 重新 `doc get` → `cmp -s 本地.md 服务端.md`。
- 要让 UI 同步：切到别的标签页，再从左侧「知识库」重新点开该文档（AX 树里比对表头与目标行单元格）。
- 用 AX 树读 UI 时注意它给的是**上一次快照的 diff**，可能仍是旧内容；确认方式是比对表头列名与目标行数值，不要只看「文档已打开」。

## 5. 表格列重算标准动作

适用于任何「按行重算某一列/几列」的场景（金额、工期、单价）：

1. 服务端 `content` → 本地 md，**只编辑本地 md**，不在 UI 里手改。
2. 脚本按 key 列（如时间列）重算目标列，其他列原样保留：
   ```bash
   python3 ~/.skills-manager/skills/own-multica-doc-edit/scripts/md-table-recalc.py \
     --file table.md --key-col 时间 \
     --set "金额 A档=700" --set "金额 B档=484" --set "金额 C档=286" --apply
   ```
   不加 `--apply` 就是**校验模式**：逐行比对期望值与实际值，打印「数据行 / 不一致行数」，不一致时退出码 1。
   单价可以写**分数**（`2000/3` = 666.666…）；配 `--lock-total "列名=总价"` 时按**最大余数法**把总价精确分到各行，合计与锁定总价分毫不差：
   ```bash
   python3 ~/.skills-manager/skills/own-multica-doc-edit/scripts/md-table-recalc.py \
     --file table.md --key-col 时间 \
     --set "金额 A档=2000/3" --set "金额 B档=464" --set "金额 C档=848/3" \
     --lock-total "金额 A档=70000" --lock-total "金额 B档=48720" --lock-total "金额 C档=29680" --apply
   ```
   锁定总价与「天数 × 单价」算出的合计差太多（> 每行 1 分）时直接报错，不静默摊派。
3. **独立复核**：写入逻辑与期望逻辑分开跑一遍（校验模式输出不一致数必须为 0）。
4. `doc update --base-revision <rev>` 提交。
5. 再 `doc get` → `cmp -s` 本地与服务端一致。

表格解析坑：

- 单元格两侧空格不定（`3天` / `2 天`），数值正则要容忍空格：`(\d+(?:\.\d+)?)\s*天`。
- **没有 key 数值的行**（划线删除行、子项行）目标列必须保持空，不要按 0 计算。
- 目标列不存在于表头时要直接报错，不要静默跳过。
- 有些文档整篇就是一张表，md 首行即表头，没有前后段落。
- **校验每行单元格数一致**，并抽查列语义（时间列应以「天」结尾、金额列应为纯数字）。手工编辑常把整行值**右移/左移一位**（实测：时间列写着 `500`、A 档列写着 `0.75天`）。发现串位要**按上下文纠正后再重算**，并在汇报里提示用户该行有问题——不要默默照抄错值，也不要擅自改用户的行。

## 6. 口径类改动：先算后写

- 用户说「重算金额」时，**先把单价口径与合计在对话里给出**，确认后再写文档。
- 用户说「合计先不要写入文档」就**不要擅自加合计行**——超出被要求的改动就是越界。
- **精确合计 vs 逐行四舍五入求和**会有分位差，写入前说明用哪个口径（例如 B 档精确 46860.00，逐行相加 46860.02）。
- 用户说「**总价按 X 元**」时：先用 `总价 ÷ 总人天` 得出新的单人天基准，其余档位按同一条规则（底薪/天数 + (新基准−底薪/天数)×比例）重算，再用 `--lock-total` 把总价锁死。**总价为哪一档要说明**：A 档是 100% 模块金额，通常「总价」指 A 档合计。
- 口径会变（底薪折算基数 30 → 25 天），**不要把单价当常量写进文档**，每次按当前基数重算。

## 7. 本项目实例（2026-12-22，洗脸猫 SCRM 二阶段立项）

单人天总价 **700 = 底薪折算到天 + 模块金额折算到天**，底薪折算基数 **25 天/月**（初版按 30 天，后改 25）：

| 档位 | 底薪 | 模块比例 | 单人天 |
| --- | --- | --- | --- |
| A | 2500 | 100% | 2500/25 + (700−2500/25)×100% = 700 |
| B | 4000 | 60% | 4000/25 + (700−4000/25)×60% = 484 |
| C | 6000 | 10% | 6000/25 + (700−6000/25)×10% = 286 |

第二轮：时间由空改为 2 天的三行 → 1400 / 968 / 572。第三轮用户要求「**总价 70000**」→ 新单人天基准 = 70000 ÷ 105 人天 = 2000/3 ≈ 666.67：

| 档位 | 新单人天 | 合计 |
| --- | --- | --- |
| A | 2000/3 ≈ 666.67 | **70000** |
| B | 4000/25 + (2000/3−4000/25)×60% = 464 | **48720** |
| C | 6000/25 + (2000/3−6000/25)×10% = 848/3 ≈ 282.67 | **29680** |

## 8. 常用命令速查

```bash
M=/Applications/Multica.app/Contents/Resources/app.asar.unpacked/resources/bin/multica
mc() { $M --profile desktop-100.102.21.108-3000 \
            --workspace-id aa5d59eb-9b84-4dbf-b47d-368a4e558559 "$@"; }

mc doc get 32f5a711-bd4f-4eab-8360-3e90edab0a72 --output json > /tmp/doc.json
jq -r '.revision, .content' /tmp/doc.json
mc doc history 32f5a711-bd4f-4eab-8360-3e90edab0a72
```

## 9. 相关

- 工作区级 skill 的上传与绑定（REST API + 快照机制）见 `own-multica-config` §工作区 Skill 管理。
- 本 skill 只处理**文档内容**；issue 状态流转见 `own-multica-task-pipeline`。
