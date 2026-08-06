"""Build a complete Summary-only report from a portfolio using local ttskill."""
from __future__ import annotations

import json
import os
import shutil
import sys
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT / "core"))
sys.path.insert(0, str(ROOT / "h5_report" / "backend"))

from fund_parsing import parse_fund_list
import report_index_builder
import summary_fund_detail_enricher as fund_detail_enricher


def build_ttskill_summary(
    holdings_text: str,
    output_root: Path,
    log: Callable[[str], None] | None = None,
) -> Path:
    cli = shutil.which("ttskill")
    if not cli:
        raise RuntimeError("未找到 ttskill，请先安装并登录天天基金 ttskill CLI。")
    funds = parse_fund_list(holdings_text)
    if not funds or any(not code for code, _ in funds):
        raise ValueError("请输入至少一只基金，格式例如：007343:10000")

    amounts = {code: _amount(value) for code, value in funds}
    rows = [{"fund_code": code, "fund_name": ""} for code, _ in funds]
    details_by_code: dict[str, dict[str, Any]] = {}
    version = fund_detail_enricher._installed_version(cli)
    if not version:
        raise RuntimeError("ttskill 登录状态不可用，请先完成天天基金登录授权。")

    if log:
        log(f"识别到 {len(rows)} 只基金，正在并行获取完整数据…")
    with ThreadPoolExecutor(max_workers=min(4, len(rows))) as pool:
        jobs = {
            pool.submit(fund_detail_enricher._query_details, cli, version, row["fund_code"]): row
            for row in rows
        }
        for index, future in enumerate(as_completed(jobs), start=1):
            row = jobs[future]
            details = future.result() or {}
            if not details.get("fund_name"):
                raise RuntimeError(f"基金 {row['fund_code']} 未取得有效数据，请检查代码或登录状态。")
            details_by_code[row["fund_code"]] = details
            row.update({key: value for key, value in details.items() if not key.startswith("_")})
            _add_quality_score(row, details)
            if log:
                log(f"已完成 {index}/{len(rows)}：{row['fund_name']}")

    total_amount = sum(amounts.values()) or float(len(rows))
    metrics = _portfolio_metrics(rows, amounts, total_amount)
    metrics.update({
        "fund_count": str(len(rows)),
        "suggested_fund_count": str(len(rows)) if len(rows) <= 5 else "5-7",
        "market_value_raw": f"{sum(amounts.values()):,.2f}元",
    })
    asset_rows = _asset_rows(details_by_code, amounts, total_amount)
    risk_rows = _risk_rows(rows, amounts, total_amount)
    industry_rows = _industry_rows(details_by_code, amounts, total_amount)

    good = [row for row in rows if _number(row.get("overall_score")) >= 70]
    weak = [row for row in rows if _number(row.get("overall_score")) < 60]
    report = {
        "client_id": "TTFund组合",
        "file_name": "ttskill_portfolio.json",
        "report_date": datetime.now().strftime("%Y/%m/%d"),
        "metrics": metrics,
        "asset_allocation": {"asset_type_rows": asset_rows, "risk_type_rows": risk_rows},
        "industry": {"industry_rows": industry_rows, "suggested_add_industries": []},
        "fund_scores": rows,
        "good_funds": good,
        "weak_funds": weak,
        "local_summary": "基于天天基金最新公开数据，对组合收益、回撤、资产结构、行业暴露和单只基金质量进行综合诊断。",
    }

    output_root = Path(output_root)
    temp = output_root / "_ttskill_input.json"
    temp.parent.mkdir(parents=True, exist_ok=True)
    temp.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    if log:
        log("数据已齐全，正在生成 Summary 图片…")
    old_detail = os.environ.get("TTFUND_DETAIL_ENRICH")
    old_nav = os.environ.get("TTFUND_NAV_ENRICH")
    os.environ["TTFUND_DETAIL_ENRICH"] = "0"
    os.environ["TTFUND_NAV_ENRICH"] = "0"
    try:
        result = Path(report_index_builder.build_complete_report(
            temp, output_root, make_summary=True, make_plans=False, flat_output=True
        ))
    finally:
        _restore_env("TTFUND_DETAIL_ENRICH", old_detail)
        _restore_env("TTFUND_NAV_ENRICH", old_nav)
        try:
            temp.unlink()
        except OSError:
            pass
    summary = result / "summary.png"
    if not summary.exists():
        raise RuntimeError("数据已返回，但 Summary 图片导出失败。请确认电脑已安装 Edge 或 Chrome。")
    if log:
        log("Summary 图片生成完成。")
    return summary


def _add_quality_score(row: dict[str, Any], details: dict[str, Any]) -> None:
    one_year = _number(row.get("one_year_return"))
    drawdown = abs(_number(row.get("max_drawdown_1y")))
    sharpe = _number(details.get("_sharpe1"))
    score = 55 + max(-20, min(25, one_year / 4)) + max(-8, min(15, sharpe * 8)) - min(20, drawdown * 0.35)
    score = max(0, min(100, score))
    row["overall_score"] = f"{score:.1f}"
    row["overall_rating"] = "优秀" if score >= 80 else "良好" if score >= 70 else "一般" if score >= 60 else "较差"
    row["investment_style"] = row.get("fund_type") or "基金"


def _portfolio_metrics(rows: list[dict[str, Any]], amounts: dict[str, float], total: float) -> dict[str, str]:
    one_year = sum(_number(row.get("one_year_return")) * _weight(row["fund_code"], amounts, total) for row in rows)
    drawdown = sum(abs(_number(row.get("max_drawdown_1y"))) * _weight(row["fund_code"], amounts, total) for row in rows)
    return {"one_year_return": f"{one_year:.2f}%", "max_drawdown": f"-{drawdown:.2f}%"}


def _asset_rows(details: dict[str, dict[str, Any]], amounts: dict[str, float], total: float) -> list[dict[str, str]]:
    mapping = [("股票", "GP"), ("债券", "ZQ"), ("基金", "JJ"), ("现金", "HB"), ("其它", "QT")]
    result = []
    for name, key in mapping:
        pct = sum(_number(item.get("_asset_allocation", {}).get(key)) * _weight(code, amounts, total) for code, item in details.items())
        result.append({"asset_type": name, "amount_raw": f"{total * pct / 100:.2f}", "weight": f"{pct:.2f}%"})
    return result


def _risk_rows(rows: list[dict[str, Any]], amounts: dict[str, float], total: float) -> list[dict[str, str]]:
    totals: dict[str, float] = {}
    for row in rows:
        risk = str(row.get("risk_level") or "未分类")
        totals[risk] = totals.get(risk, 0) + _weight(row["fund_code"], amounts, total) * 100
    result = []
    for row in rows:
        risk = str(row.get("risk_level") or "未分类")
        result.append({
            "risk_type": risk,
            "fund_name": row["fund_name"],
            "fund_weight": f"{_weight(row['fund_code'], amounts, total) * 100:.2f}%",
            "risk_type_total": f"{totals[risk]:.2f}%",
        })
    return result


def _industry_rows(details: dict[str, dict[str, Any]], amounts: dict[str, float], total: float) -> list[dict[str, str]]:
    totals: dict[str, float] = {}
    for code, item in details.items():
        holding_weight = _weight(code, amounts, total)
        for sector in item.get("_sector_allocation") or []:
            name = str(sector.get("HYMC") or "").strip()
            if not name or name == "合计":
                continue
            totals[name] = totals.get(name, 0) + _number(sector.get("ZJZBL")) * holding_weight
    return [
        {"industry": name, "amount_raw": f"{total * pct / 100:.2f}", "equity_weight": f"{pct:.2f}%", "valuation": "--"}
        for name, pct in sorted(totals.items(), key=lambda pair: pair[1], reverse=True)[:9]
        if pct > 0
    ]


def _weight(code: str, amounts: dict[str, float], total: float) -> float:
    amount = amounts.get(code, 0)
    return amount / total if amount > 0 else 1 / max(1, len(amounts))


def _amount(value: str) -> float:
    try:
        return float(str(value).replace(",", "").strip() or 0)
    except ValueError:
        return 0.0


def _number(value: Any) -> float:
    try:
        return float(str(value or "0").replace("%", "").replace(",", "").strip())
    except ValueError:
        return 0.0


def _restore_env(name: str, old: str | None) -> None:
    if old is None:
        os.environ.pop(name, None)
    else:
        os.environ[name] = old
