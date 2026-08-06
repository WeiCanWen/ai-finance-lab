#!/usr/bin/env python3
"""
A股公告标题抓取工具 v1.0

功能：
- 按日期范围循环抓取每日公告标题
- 支持按股票池（Excel）筛选
- 仅读取公告标题，不解析全文
- 输出 Excel / CSV 结果

用法:
    python fetch_announcements.py --start-date 20260101 --end-date 20260110
    python fetch_announcements.py --start-date 20260101 --end-date 20260110 --stock-pool stocks.xlsx
    python fetch_announcements.py --date 20260415 --output result.xlsx
"""

from __future__ import annotations

import argparse
import re
import sys
from datetime import datetime, timedelta
from pathlib import Path

import akshare as ak
import pandas as pd

# Windows 默认控制台可能使用 GBK，统一切换到 UTF-8，避免中文/emoji 提示导致任务末尾报错。
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")

NOTICE_CATEGORIES = ["持股变动", "财务报告", "重大事项", "资产重组", "风险提示", "信息变更"]


def load_stock_pool(xlsx_path: str) -> set[str]:
    """从 Excel 加载股票池，返回纯数字代码集合（不含交易所后缀）。
    
    支持两种代码格式：
    - 带后缀：000001.SZ -> 000001
    - 纯数字：000001 -> 000001
    """
    df = pd.read_excel(xlsx_path, dtype=str)
    # 尝试识别代码列
    code_col = None
    for col in df.columns:
        col_str = str(col).strip()
        if col_str in ("股票代码", "代码", "证券代码", "code", "Code"):
            code_col = col
            break
    if code_col is None:
        # 使用第一列作为代码列
        code_col = df.columns[0]

    codes: set[str] = set()
    for raw in df[code_col].dropna():
        raw_str = str(raw).strip()
        # 去掉交易所后缀（.SZ / .SH / .BJ 等）
        pure = re.sub(r"\.[A-Za-z]+$", "", raw_str).zfill(6)
        if re.fullmatch(r"\d{6}", pure):
            codes.add(pure)
    return codes


def fetch_day_announcements(date_str: str, stock_pool: set[str] | None) -> pd.DataFrame:
    """抓取指定日期的所有公告标题，可选按股票池过滤。"""
    rows: list[dict] = []

    for category in NOTICE_CATEGORIES:
        try:
            df = ak.stock_notice_report(symbol=category, date=date_str)
        except Exception as exc:
            print(f"  [{date_str}] {category}: 错误 - {exc}", file=sys.stderr)
            continue

        if not isinstance(df, pd.DataFrame) or df.empty or "公告标题" not in df.columns:
            continue

        for _, row in df.iterrows():
            code_raw = str(row.get("代码", "")).strip()
            # 统一成 6 位纯数字
            code = re.sub(r"\.[A-Za-z]+$", "", code_raw).zfill(6)

            if stock_pool and code not in stock_pool:
                continue

            rows.append({
                "日期": date_str,
                "代码": code_raw if code_raw else code,
                "名称": str(row.get("名称", "")).strip(),
                "公告标题": str(row.get("公告标题", "")).strip(),
                "类别": category,
                "公告链接": str(row.get("网址", "")).strip() if "网址" in row.index else "",
            })

    return pd.DataFrame(rows, columns=["日期", "代码", "名称", "公告标题", "类别", "公告链接"])


def date_range(start: str, end: str) -> list[str]:
    """生成从 start 到 end（含）的日期列表，格式 YYYYMMDD。"""
    fmt = "%Y%m%d"
    cur = datetime.strptime(start, fmt)
    stop = datetime.strptime(end, fmt)
    dates: list[str] = []
    while cur <= stop:
        dates.append(cur.strftime(fmt))
        cur += timedelta(days=1)
    return dates


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="A股公告标题抓取工具（支持股票池过滤 + 日期范围循环）"
    )

    date_group = parser.add_mutually_exclusive_group(required=True)
    date_group.add_argument(
        "--date",
        metavar="YYYYMMDD",
        help="指定单个日期（与 --start-date/--end-date 互斥）",
    )
    date_group.add_argument(
        "--start-date",
        metavar="YYYYMMDD",
        help="起始日期（需配合 --end-date 使用）",
    )

    parser.add_argument(
        "--end-date",
        metavar="YYYYMMDD",
        help="结束日期（需配合 --start-date 使用）",
    )
    parser.add_argument(
        "--stock-pool",
        metavar="XLSX_PATH",
        help="股票池 Excel 路径，含「股票代码」列；不传则抓取全市场",
    )
    parser.add_argument(
        "--output",
        metavar="OUTPUT_PATH",
        default="announcements.xlsx",
        help="输出文件路径，支持 .xlsx 或 .csv（默认 announcements.xlsx）",
    )
    parser.add_argument(
        "--no-header",
        action="store_true",
        help="CSV 输出时不写表头",
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()

    # 日期范围校验
    if args.date:
        if not re.fullmatch(r"\d{8}", args.date):
            print("错误：--date 必须是 YYYYMMDD 格式", file=sys.stderr)
            return 1
        dates = [args.date]
    else:
        if not args.end_date:
            print("错误：使用 --start-date 时必须同时指定 --end-date", file=sys.stderr)
            return 1
        if not re.fullmatch(r"\d{8}", args.start_date) or not re.fullmatch(r"\d{8}", args.end_date):
            print("错误：日期必须是 YYYYMMDD 格式", file=sys.stderr)
            return 1
        if args.start_date > args.end_date:
            print("错误：--start-date 不能晚于 --end-date", file=sys.stderr)
            return 1
        dates = date_range(args.start_date, args.end_date)

    # 加载股票池
    stock_pool: set[str] | None = None
    if args.stock_pool:
        pool_path = Path(args.stock_pool)
        if not pool_path.exists():
            print(f"错误：股票池文件不存在: {pool_path}", file=sys.stderr)
            return 1
        stock_pool = load_stock_pool(str(pool_path))
        print(f"📋 股票池已加载：{len(stock_pool)} 只股票")

    # 循环抓取
    all_frames: list[pd.DataFrame] = []
    total_dates = len(dates)
    for i, d in enumerate(dates, 1):
        print(f"[{i}/{total_dates}] 抓取 {d} 公告标题...", end=" ")
        df_day = fetch_day_announcements(d, stock_pool)
        print(f"{len(df_day)} 条")
        if not df_day.empty:
            all_frames.append(df_day)

    if not all_frames:
        print("⚠️  未找到任何公告数据")
        result_df = pd.DataFrame(columns=["日期", "代码", "名称", "公告标题", "类别", "公告链接"])
    else:
        result_df = pd.concat(all_frames, ignore_index=True)

    # 输出
    output_path = Path(args.output)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    if output_path.suffix.lower() == ".csv":
        result_df.to_csv(output_path, index=False, encoding="utf-8-sig", header=not args.no_header)
    else:
        result_df.to_excel(output_path, index=False)

    print(f"\n✅ 完成！共 {len(result_df)} 条公告标题，已保存至: {output_path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
