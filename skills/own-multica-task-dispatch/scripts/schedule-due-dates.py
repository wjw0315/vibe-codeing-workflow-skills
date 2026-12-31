#!/usr/bin/env python3
"""按工作日历给 Multica 子单排 start_date / due_date（周末与法定节假日不算工时）。

用法：
  python3 schedule-due-dates.py --plan plan.json                 # 只算不写
  python3 schedule-due-dates.py --plan plan.json --apply         # 算完写回 multica
  python3 schedule-due-dates.py --plan plan.json --print-calendar  # 打印工作日历

plan.json 格式（负责人 → 有序任务列表，任务 = [issue 标识, 人天]）：
  {
    "肖东":   [["G2-42", 17]],
    "郭忠虎": [["G2-44", 4], ["G2-45", 8], ["G2-51", 0.75]]
  }

排期口径：
  - 每人各自从 --start 起**并行**开工，任务在个人内**串行**占用工作日。
  - 周末、法定节假日不算；**调休上班的周末算工作日**。
  - 不足 1 整天（0.75 等）落在下一个工作日（向上取整到工作日序号）。
  - 任务开始日 = 其占用区间的第一个工作日（floor(累计前人天)+1）；
    任务截止日 = 累计人天向上取整对应的工作日。相邻的半天任务可同日交接。
  - --parent 指定的父单 due = 全部子单最晚 due。

节假日数据：见 HOLIDAYS / MAKEUP_WORKDAYS，**每年国务院办公厅会另发通知，
用前必须核对当年最新安排**，不一致就用 --holiday / --workday 临时覆盖。
"""

import argparse
import datetime as dt
import json
import math
import subprocess

MULTICA_BIN = "/Applications/Multica.app/Contents/Resources/app.asar.unpacked/resources/bin/multica"

# 国务院办公厅关于 2027 年部分节假日安排的通知（国办发明电〔2026〕10 号）
HOLIDAYS = {
    "2027-01-01", "2027-01-02", "2027-01-03",          # 元旦
    "2027-02-05", "2027-02-06", "2027-02-07",          # 春节
    "2027-02-08", "2027-02-09", "2027-02-10",
    "2027-02-11", "2027-02-12", "2027-02-13",
}
MAKEUP_WORKDAYS = {"2027-01-31", "2027-02-14"}        # 春节调休上班的周日


def build_calendar(start, holidays, makeup, count):
    days, day = [], start
    while len(days) < count:
        iso = day.isoformat()
        if iso in makeup or (day.weekday() < 5 and iso not in holidays):
            days.append(day)
        day += dt.timedelta(days=1)
    return days


def schedule(plan, start, holidays, makeup):
    """返回 [(issue, 负责人, 人天, start_date, due_date)]，按负责人分组串行排。"""
    total_days = sum(
        math.ceil(days)
        for tasks in plan.values()
        for _, days in tasks
    )
    calendar = build_calendar(start, holidays, makeup, max(total_days, 1))
    result = []
    for owner, tasks in plan.items():
        cumulative = 0.0
        for issue, days in tasks:
            before = cumulative
            cumulative += float(days)
            start_day = calendar[max(1, math.floor(before) + 1) - 1]
            due = calendar[max(1, math.ceil(cumulative)) - 1]
            result.append((issue, owner, days, start_day, due))
    return result


def apply_to_multica(rows, profile, workspace_id, parent=None, no_start=True):
    for issue, _owner, _days, start, due in rows:
        cmd = [MULTICA_BIN, "--profile", profile, "--workspace-id", workspace_id,
               "issue", "update", issue, "--start-date", str(start),
               "--due-date", str(due), "--output", "json"]
        if no_start:
            cmd.append("--no-start")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        if proc.returncode != 0:
            print(f"{issue} 写入失败：{proc.stderr.strip()[:200]}")
            continue
        print(f"{issue} start={start} due={due} 已写入")
    if parent:
        first = min(row[3] for row in rows)
        last = max(row[4] for row in rows)
        cmd = [MULTICA_BIN, "--profile", profile, "--workspace-id", workspace_id,
               "issue", "update", parent, "--start-date", str(first),
               "--due-date", str(last), "--output", "json"]
        if no_start:
            cmd.append("--no-start")
        proc = subprocess.run(cmd, capture_output=True, text=True)
        print(f"{parent} start={first} due={last} {'已写入' if proc.returncode == 0 else '写入失败'}")


def main():
    parser = argparse.ArgumentParser(description="按工作日历排 Multica 子单截止日期")
    parser.add_argument("--plan", required=True, help="plan.json 路径")
    parser.add_argument("--start", default=dt.date.today().isoformat(), help="排期起始日（含），默认今天")
    parser.add_argument("--holiday", action="append", default=[], help="额外非工作日 YYYY-MM-DD，可重复")
    parser.add_argument("--workday", action="append", default=[], help="额外工作日（调休上班）YYYY-MM-DD，可重复")
    parser.add_argument("--apply", action="store_true", help="写回 Multica（issue update --due-date）")
    parser.add_argument("--parent", help="父单标识，due 取子单最晚日期")
    parser.add_argument("--profile", default="desktop-100.102.21.108-3000")
    parser.add_argument("--workspace-id", default="aa5d59eb-9b84-4dbf-b47d-368a4e558559")
    parser.add_argument("--print-calendar", action="store_true", help="打印前 30 个工作日")
    args = parser.parse_args()

    holidays = HOLIDAYS | set(args.holiday)
    makeup = MAKEUP_WORKDAYS | set(args.workday)
    start = dt.date.fromisoformat(args.start)

    if args.print_calendar:
        for index, day in enumerate(build_calendar(start, holidays, makeup, 30), 1):
            print(index, day, day.strftime("%a"))
        return

    with open(args.plan, encoding="utf-8") as handle:
        plan = json.load(handle)
    rows = schedule(plan, start, holidays, makeup)
    for issue, owner, days, start_day, due in rows:
        print(f"{issue} {owner} {days}人天 {start_day} -> {due}")
    if args.apply:
        apply_to_multica(rows, args.profile, args.workspace_id, args.parent)


if __name__ == "__main__":
    main()
