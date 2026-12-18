# -*- coding: utf-8 -*-
"""把 docs/太空态势与防护分类表_v1.md 的表格导成 xlsx（需要 openpyxl 的解释器）。

不重写内容：md 是唯一事实源，本脚本只做表格搬运与排版——表头加粗、冻结首行、
列宽按最长单元格自适应（中日韩字符按两格宽计）、单元格自动换行。
章节映射：一 框架 / 二 SSA / 三 SPT / 四 CSW / 五 ENB / 六 POL / 七 判定规则 / 九 回测。

用法：
    python scripts/build_space_taxonomy_xlsx.py
    python scripts/build_space_taxonomy_xlsx.py --md docs/xxx.md --out docs/xxx.xlsx
"""
from __future__ import annotations

import argparse
import math
import re
from pathlib import Path

try:
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
    from openpyxl.utils import get_column_letter
except ImportError as exc:  # pragma: no cover
    raise SystemExit("需要 openpyxl：用带 openpyxl 的解释器运行本脚本") from exc

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_MD = ROOT / "docs" / "太空态势与防护分类表_v1.md"
DEFAULT_OUT = ROOT / "docs" / "太空态势与防护分类表_v1.xlsx"

SHEET_ORDER = ["框架", "SSA", "SPT", "CSW", "ENB", "POL", "判定规则", "回测"]
SHEET_BY_HEADING = (
    ("框架", "框架"),
    ("（SSA）", "SSA"),
    ("（SPT）", "SPT"),
    ("（CSW）", "CSW"),
    ("（ENB）", "ENB"),
    ("（POL）", "POL"),
    ("判定规则", "判定规则"),
    ("回测", "回测"),
)

HEADER_FILL = PatternFill("solid", fgColor="1F3864")
HEADER_FONT = Font(bold=True, color="FFFFFF", size=10)
BODY_FONT = Font(size=10)
THIN = Side(style="thin", color="BFBFBF")
BORDER = Border(left=THIN, right=THIN, top=THIN, bottom=THIN)
MAX_WIDTH = 52
MIN_WIDTH = 8


def sheet_name_for(heading: str) -> str | None:
    for token, name in SHEET_BY_HEADING:
        if token in heading:
            return name
    return None


def display_width(text: str) -> int:
    return sum(2 if ord(ch) > 0x2E80 else 1 for ch in text)


def split_sections(text: str) -> dict[str, list[list[str]]]:
    """按 ## 标题切章节，抽每节里的 markdown 表格（多表按出现顺序拼接）。"""
    sections: dict[str, list[list[str]]] = {}
    current = None
    rows: list[list[str]] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line.startswith("## "):
            if current:
                sections[current] = rows
            current = sheet_name_for(line)
            rows = []
            continue
        if current and line.startswith("|"):
            cells = [cell.strip() for cell in line.strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", cell or "") for cell in cells):
                continue
            rows.append(cells)
        elif current and line and rows:
            # 空行不打断表格累积，但小节正文也不入表
            continue
    if current:
        sections[current] = rows
    return sections


def write_sheet(ws, tables: list[list[list[str]]]) -> None:
    widths: dict[int, int] = {}
    row_cursor = 1
    for table_index, table in enumerate(tables):
        if not table:
            continue
        if table_index:
            row_cursor += 1
        header = table[0]
        for col, value in enumerate(header, start=1):
            cell = ws.cell(row=row_cursor, column=col, value=value)
            cell.font = HEADER_FONT
            cell.fill = HEADER_FILL
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            cell.border = BORDER
            widths[col] = max(widths.get(col, 0), display_width(value))
        row_cursor += 1
        for record in table[1:]:
            heights = 1
            for col, value in enumerate(record, start=1):
                cell = ws.cell(row=row_cursor, column=col, value=value)
                cell.font = BODY_FONT
                cell.alignment = Alignment(vertical="top", wrap_text=True)
                cell.border = BORDER
                widths[col] = max(widths.get(col, 0), display_width(value))
                if value:
                    heights = max(heights, math.ceil(display_width(value) / MAX_WIDTH))
            ws.row_dimensions[row_cursor].height = min(15 * max(heights, 1), 120)
            row_cursor += 1
    for col, width in widths.items():
        ws.column_dimensions[get_column_letter(col)].width = max(MIN_WIDTH, min(width + 2, MAX_WIDTH))
    ws.freeze_panes = "A2"
    ws.sheet_view.zoomScale = 90


def build(md_path: Path, out_path: Path) -> list[tuple[str, int]]:
    text = md_path.read_text(encoding="utf-8")
    sections = split_sections(text)
    workbook = Workbook()
    workbook.remove(workbook.active)
    report: list[tuple[str, int]] = []
    for name in SHEET_ORDER:
        rows = sections.get(name) or []
        if not rows:
            continue
        # 按表头行重新切表：遇到与首表同形的表头即开新表
        tables: list[list[list[str]]] = []
        current: list[list[str]] = []
        for record in rows:
            if record and record[0] == rows[0][0] and current:
                tables.append(current)
                current = []
            current.append(record)
        if current:
            tables.append(current)
        worksheet = workbook.create_sheet(title=name)
        write_sheet(worksheet, tables)
        report.append((name, sum(len(table) for table in tables)))
    out_path.parent.mkdir(parents=True, exist_ok=True)
    workbook.save(out_path)
    return report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="太空态势与防护分类表 md -> xlsx")
    parser.add_argument("--md", default=str(DEFAULT_MD))
    parser.add_argument("--out", default=str(DEFAULT_OUT))
    args = parser.parse_args(argv)
    md_path, out_path = Path(args.md), Path(args.out)
    if not md_path.exists():
        raise SystemExit(f"找不到源文件：{md_path}")
    report = build(md_path, out_path)
    for name, count in report:
        print(f"{name}：{count} 行")
    print(f"已写出 {out_path}（{len(report)} 个工作表）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
