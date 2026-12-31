---
name: own-frontend-design
description: "前端/UI 设计任务的入口：先按上游 frontend-design 规范做设计，再按本机规则落到 docs/design/<所属端或工程模块>/。触发词：做设计、UI 稿、页面设计、视觉设计、改版设计、设计稿归档、frontend design。"
default-enabled: true
triggers:
  - 做设计
  - UI 稿
  - 页面设计
  - 视觉设计
  - 前端设计
  - 设计稿
  - 改版设计
  - frontend design
---

# Own Frontend Design

本 skill 是**薄封装**，不复制上游内容：设计方法论、审美原则、文案规则全部来自上游 `frontend-design`。
本文件只负责两件事：**强制先读上游** + **规定设计产物落在哪**。

## 1. 第一步：读上游，不要凭记忆做设计

动手前必须读取并完整执行上游 skill：

```
read skill://frontend-design
```

- 上游内容（设计原则、排版/色彩/布局约束、两遍流程：先出 token 计划再评审再写码、自我批判与文案规范）**一字不改地照用**。
- 本 skill **不得内联上游正文**。内联即分叉，上游升级就失效。
- 若 `skill://frontend-design` 读不到：停止并报告"上游 frontend-design 不可用"，**不要**用自己的记忆顶替，也不要复制一份进本目录。

## 2. 设计产物存放路径规则（本机强约束）

所有设计稿最终落到仓库内：

```
docs/design/<所属端或工程模块>/<版本或迭代名>/
```

规则：

1. **第一层按端或工程模块分**，用中文名，例如 `docs/design/pc运营端/`、`docs/design/共享客户端-第一版/`。
   - 端 = 使用方（pc运营端、小程序端、H5 端…）；工程模块 = 独立仓库/子工程/App 名。
2. **第二层按版本或迭代名分**（如「第一版」「V2」「2026-11 改版」），同一模块的多次设计不互相覆盖。
3. **入口固定**：目录内必须有 `index.html` 作为可打开的总入口；子页面资源放 `screens/`（`base.css` + 各页面 html），**只用相对路径**，保证目录整体拷走仍可离线打开。
4. **不留临时目录**：`.impeccable/preview`、`/tmp/xxx`、`prototype/` 等只作过程产物；交付前必须把最终稿 `rsync -a` 到 `docs/design/...`，并在同目录留一份必要的设计说明（`DESIGN.md` 或同名 `.md`）。
5. 已有目录不复用别人的版本子目录；新设计新建版本目录，不要覆盖历史稿。

完成后用一句话回报落地路径与文件清单（入口 + 页面数），便于核对。

### 开工前的三条核对

1. **先核对目标端，不猜**：需求只说功能/页面名、没说端时，先确认所属工程（`geer-pc-tenant` = PC 运营端 / `ManagerUniApp-pad` = PAD / `managerapp-smd` = 手机 APP），按端落到 `docs/design/<端>/`；不要把 PC 稿画成 PAD（2026-12-15 G2-2 被用户纠正过一次，重做）。
2. **先读目标端 `DESIGN.md` 与参照模块源码**：沿用现有设计令牌（色/字/圆角/间距）和组件样式，不另起一套视觉。
3. **关联工单先标 `in_progress`**：任务带 Multica/工单号时，动手前先 `update_issue(status="in_progress")`；交付设计稿后把落地路径 + 待确认项 comment 回工单，状态保持 `in_progress` 等确认，确认前不标 `done`、不改生产代码。

### 自检

- 用本地 headless Chromium 逐页截图 + 交互探针：检查横向溢出、console 报错、关键交互（筛选展开、切换、抽屉/弹窗）。
- `file://` 下父页取 iframe `contentDocument` 返回 null 属跨源限制，不代表 iframe 空白；以整页截图为准。

## 3. 上游升级策略

- 升级 = 升级 `frontend-design` 本体（由 skills-manager 的 update/deploy 处理），**本 skill 不动**。
- 只有当"落地路径规则"或"上游引用方式"变化时，才改本 skill。
- 评审本 skill 时检查两条：① 是否仍然只引用、未内联上游；② 路径规则是否仍与 `docs/design/` 现状一致。

## 4. 与其它 skill 的边界

- 纯视觉/交互设计 → 本 skill（含上游）。
- 已确定要写生产代码的前端实现 → 上游设计结论 + 对应编码 skill；本 skill 只管设计与产物归档。
- 浏览器截图/验收 → `ego-browser` / `playwright`；本 skill 不负责自动化验收。
