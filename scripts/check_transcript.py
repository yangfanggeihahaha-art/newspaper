#!/usr/bin/env python3
"""Check line ledgers and compare reviewed text with saved output."""
import argparse
import difflib
from pathlib import Path
import re
import sys

ROW = re.compile(r"L([0-9]+)\|([0-9]+)\|(.*)")


def load_ledger(path):
    rows = []
    for line_number, raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(), 1):
        if not raw.strip():
            continue
        match = ROW.fullmatch(raw)
        if not match:
            raise ValueError(f"{path}:{line_number} 应为 L01|字数|原行文字")
        index, count, body = match.groups()
        short = body.endswith("~")
        rows.append((int(index), int(count), body.removesuffix("~"), short))
    if not rows:
        raise ValueError(f"{path} 没有逐行记录")
    return rows


def check_ledger(rows, row_count, columns):
    issues = []
    if row_count is not None and len(rows) != row_count:
        issues.append(f"行数 {len(rows)}，预期 {row_count}")
    first = rows[0][0]
    for offset, (index, count, body, short) in enumerate(rows):
        label = f"L{index:02d}"
        if index != first + offset:
            issues.append(f"{label} 编号不连续")
        if count != len(body):
            issues.append(f"{label} 声明 {count} 字位，实际记录 {len(body)} 字符")
        if columns is not None:
            if len(body) > columns:
                issues.append(f"{label} 超出 {columns} 格")
            elif len(body) < columns and not short:
                issues.append(f"{label} 短行 {len(body)}/{columns}，请对图核实")
    return issues


def compare_lines(before, after, fromfile, tofile):
    return list(difflib.unified_diff(before, after, fromfile, tofile, lineterm=""))


def read_body(path):
    # Normalize a terminal newline only. Keep paragraph breaks and all spaces.
    return path.read_text(encoding="utf-8-sig").removesuffix("\n").split("\n")


def positive(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("请输入正整数")
    return number


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("ledger", type=Path)
    parser.add_argument("--rows", type=positive)
    parser.add_argument("--cols", type=positive)
    parser.add_argument("--compare", type=Path, help="另一份逐行底稿")
    parser.add_argument("--expected", type=Path, help="复核底稿生成的预期交付正文")
    parser.add_argument("--final", type=Path, help="从已保存成品读回的正文")
    args = parser.parse_args()
    if bool(args.expected) != bool(args.final):
        parser.error("--expected 和 --final 必须成对提供")
    try:
        rows = load_ledger(args.ledger)
        issues = check_ledger(rows, args.rows, args.cols)
        diffs = []
        if args.compare:
            other = load_ledger(args.compare)
            previous = [f"L{i:02d}|{body}" for i, _, body, _ in other]
            current = [f"L{i:02d}|{body}" for i, _, body, _ in rows]
            diffs.extend(compare_lines(previous, current, "对照底稿", "当前底稿"))
        if args.final:
            diffs.extend(compare_lines(read_body(args.expected), read_body(args.final),
                                       "预期正文", "成稿读回"))
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 2
    for item in issues + diffs:
        print(item)
    if issues or diffs:
        print("发现待核差异")
        return 1
    print("所选文本检查未发现差异")
    return 0


if __name__ == "__main__":
    sys.exit(main())
