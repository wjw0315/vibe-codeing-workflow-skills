#!/usr/bin/env python3
"""按 key 列的数值重算 Markdown 表格的若干列。默认只校验，不改文件。

用法：
  python3 md-table-recalc.py --file table.md --key-col 时间 \
      --set "金额 A档=700" --set "金额 B档=484"          # 校验模式
  python3 md-table-recalc.py --file table.md --key-col 时间 \
      --set "金额 A档=700" --set "金额 B档=484" --apply  # 写回模式
  python3 md-table-recalc.py --file table.md --key-col 时间 \
      --set "金额 A档=2000/3" --lock-total "金额 A档=70000" --apply

规则：目标列新值 = key 列数值 × 单价；key 列无数值的行目标列必须为空。
单价可写整数、小数或分数（2000/3 = 666.666...）。
--lock-total 指定该列合计（总价锁定）：按最大余数法把总价精确分配到各行，
各行与「天数 × 单价」的偏差小于 0.01 元，合计与锁定总价分毫不差。
"""

import argparse
import re
import sys
from fractions import Fraction
from decimal import Decimal, ROUND_HALF_UP

NUM = re.compile(r"(\d+(?:\.\d+)?)")
FRACTION = re.compile(r"\s*(\d+(?:\.\d+)?)\s*/\s*(\d+(?:\.\d+)?)\s*")


def split_row(line):
    """拆出表格行的单元格列表（去掉首尾空列）。"""
    cells = line.split("|")
    if len(cells) < 2:
        return None
    return cells[1:-1]


def is_separator(cells):
    return bool(cells) and all(c.strip() and set(c.strip()) <= set("-:") for c in cells)


def format_number(value, decimals):
    """按指定小数位四舍五入（ROUND_HALF_UP），再去掉多余的 0。"""
    quantum = Decimal(1).scaleb(-decimals)
    return format(value.quantize(quantum, rounding=ROUND_HALF_UP).normalize(), "f")


def parse_rate(text):
    """把单价解析成分数，支持 700 / 484.5 / 2000/3。"""
    match = FRACTION.fullmatch(text)
    if match:
        return Fraction(Decimal(match.group(1))) / Fraction(Decimal(match.group(2)))
    return Fraction(Decimal(text))


def to_cents(value):
    """分数金额换算成分（整数），保留完整精度。"""
    return value * 100


def main():
    parser = argparse.ArgumentParser(description="Markdown 表格列重算/校验")
    parser.add_argument("--file", required=True)
    parser.add_argument("--key-col", required=True, help="作为计算依据的列名")
    parser.add_argument("--set", action="append", default=[], metavar="列名=单价",
                        help="目标列与单价，可重复")
    parser.add_argument("--lock-total", action="append", default=[], metavar="列名=总价",
                        help="该列合计锁定值（总价），按最大余数法精确分配，可重复")
    parser.add_argument("--apply", action="store_true", help="把重算结果写回文件")
    parser.add_argument("--decimals", type=int, default=2, help="结果小数位数（默认 2）")
    args = parser.parse_args()

    rates = {}
    for item in args.set:
        name, sep, rate = item.rpartition("=")
        if not sep:
            sys.exit(f"--set 参数格式应为「列名=单价」：{item}")
        rates[name.strip()] = parse_rate(rate.strip())

    locks = {}
    for item in args.lock_total:
        name, sep, total = item.rpartition("=")
        if not sep:
            sys.exit(f"--lock-total 参数格式应为「列名=总价」：{item}")
        locks[name.strip()] = Decimal(total.strip())

    lines = open(args.file, encoding="utf-8").read().split("\n")

    header = None
    header_index = None
    for index, line in enumerate(lines):
        if not line.startswith("|"):
            continue
        cells = split_row(line)
        if not cells or is_separator(cells):
            continue
        header = [cell.strip() for cell in cells]
        header_index = index
        break
    if header is None:
        sys.exit("未找到表头行")

    if args.key_col not in header:
        sys.exit(f"表头里没有列「{args.key_col}」")
    key_index = header.index(args.key_col)

    targets = []
    for name, rate in rates.items():
        if name not in header:
            sys.exit(f"表头里没有列「{name}」")
        targets.append((header.index(name), rate))
    needed = max([key_index] + [index for index, _ in targets])

    counted = mismatched = written = 0
    bases = []          # 有 key 数值的行：行号与 key 数值
    for index in range(header_index + 1, len(lines)):
        line = lines[index]
        if not line.startswith("|"):
            continue
        cells = split_row(line)
        if not cells or is_separator(cells):
            continue
        if len(cells) <= needed:
            continue
        match = NUM.search(cells[key_index])
        if match:
            bases.append((index, Fraction(Decimal(match.group(1)))))

    # 按锁定总价做最大余数法分配：先向下取整到分，再把剩余的分按小数部分从大到小补回去
    locked_values = {}
    for name, total in locks.items():
        if name not in rates:
            sys.exit(f"--lock-total 指定的列「{name}」没有对应的 --set 单价")
        if name not in header:
            sys.exit(f"表头里没有列「{name}」")
        column = header.index(name)
        exact = [bases_base * rates[name] * 100 for _, bases_base in bases]
        floors = [int(value // 1) for value in exact]
        target = int(total * 100)
        remainder = target - sum(floors)
        if remainder < 0:
            sys.exit(f"锁定总价 {total} 小于按单价算出的合计，请检查单价与总价是否配套")
        if remainder > len(exact):
            sys.exit(f"锁定总价 {total} 与按单价算出的合计相差过大，无法分摊")
        if remainder:
            order = sorted(range(len(exact)), key=lambda i: (-(exact[i] - floors[i]), -bases[i][1], i))
            for i in order[:remainder]:
                floors[i] += 1
        locked_values[column] = floors

    for index in range(header_index + 1, len(lines)):
        line = lines[index]
        if not line.startswith("|"):
            continue
        cells = split_row(line)
        if not cells or is_separator(cells):
            continue
        if len(cells) <= needed:
            mismatched += 1
            print(f"第 {index + 1} 行：列数不足（{len(cells)} 列）")
            continue

        match = NUM.search(cells[key_index])
        if not match:
            for column, _ in targets:
                if cells[column].strip():
                    mismatched += 1
                    print(f"第 {index + 1} 行 {header[column]}：应为空，实际 {cells[column].strip()!r}")
            continue

        counted += 1
        base = Fraction(Decimal(match.group(1)))
        expected = []
        for column, rate in targets:
            if column in locked_values:
                position = [i for i, (row_index, _) in enumerate(bases) if row_index == index][0]
                value = Decimal(locked_values[column][position]) / 100
                expected.append((column, format_number(value, args.decimals)))
            else:
                value = Decimal(base.numerator * rate.numerator) / Decimal(base.denominator * rate.denominator)
                expected.append((column, format_number(value, args.decimals)))
        changed = False
        for column, value in expected:
            if cells[column].strip() != value:
                mismatched += 1
                changed = True
                print(f"第 {index + 1} 行 {header[column]}：期望 {value}，实际 {cells[column].strip()!r}")
            if args.apply:
                cells[column] = f" {value} "
        if args.apply and changed:
            lines[index] = "|" + "|".join(cells) + "|"
            written += 1

    if args.apply:
        open(args.file, "w", encoding="utf-8").write("\n".join(lines))

    print(f"数据行 {counted}，不一致 {mismatched}，改写行 {written}")
    if mismatched and not args.apply:
        sys.exit(1)


if __name__ == "__main__":
    main()
