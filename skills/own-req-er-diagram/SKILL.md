---
name: own-req-er-diagram
description: "从数据库设计与迁移脚本产出 Mermaid erDiagram 实体关系视图，区分物理关系键与 JSON 逻辑引用，标注基数与业务含义，并做渲染与一致性校验。当用户说「画 ER 图」「实体关系图」「ER diagram」「表关系视图」「补 ER」时使用。"
metadata:
  agents: "all"
default-enabled: true
triggers:
  - 画 ER 图
  - 实体关系图
  - ER diagram
  - 表关系视图
  - 补 ER
  - own-req-er-diagram
---

# own-req-er-diagram — ER 图

本技能是 `own-grill-db-er-flow-req-task-doc` 流水线的 Step 3。输出 `<功能名>-ER图.md`。

## 前置

以 `<功能名>-数据库设计.md` 与迁移脚本为输入；两者冲突时以迁移脚本为准。

## 内容要求

- Mermaid `erDiagram`，一图呈现本域实体；大域可拆多图。
- 实体名、字段名、枚举与数据库设计一致；冲突时以迁移脚本为准。
- 实线只用于有明确关系键；JSON 内引用、逻辑参照用虚线或注释声明，不伪装成外键。
- 每个关系标注基数与业务含义。
- 表下必须有"关系与语义要点"，解释多态、软删、幂等、多来源覆写等易错模型。
- 引用使用相对路径链接，禁止 `.md#anchor` 与 wikilink。

## 校验

- Mermaid 语法可渲染；
- 图中表名与数据库设计表名一致；
- 图中字段不引入设计外字段；
- 逻辑引用不标成物理外键。

### 真实渲染（2026-11-25 实证）

- 先抽取文档中 mermaid 代码围栏内的内容到 `/tmp/x.mmd` 再渲染，不要整篇文档直接喂给 mmdc。
- 本机 `mmdc` 报 `Could not find Chrome (ver x.y.z)`（puppeteer 缓存 `/Users/jiaweiwu/.cache/puppeteer` 无该版本）时**不要安装浏览器**，直接指定本机 Chrome：

```bash
PUPPETEER_EXECUTABLE_PATH="/Applications/Google Chrome.app/Contents/MacOS/Google Chrome" \
  mmdc -i /tmp/x.mmd -o /tmp/x.svg
```

- 通过判据：生成非空 SVG 且根节点带目标图类型的 class（ER 图为 `class="erDiagram"`）。
- 渲染后删除临时 `.mmd`/`.svg`；校验记录写「mmdc 真实渲染通过（大小/耗时/根节点 class）」，不得写「语法看起来没问题」。

## 反面模式

- ER 图把 JSON 逻辑引用画成外键；
- 图上字段与数据库设计/脚本不一致；
- 画了没有关系键的伪边，或留下孤立节点。
