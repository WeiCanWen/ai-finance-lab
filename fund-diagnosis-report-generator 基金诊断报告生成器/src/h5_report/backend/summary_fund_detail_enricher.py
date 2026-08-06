from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


SKILL_ID = "TTFUND_BASE_INFOS"


def _hidden_process_kwargs() -> dict[str, Any]:
    """Prevent ttskill from opening visible console windows on Windows."""
    if os.name != "nt":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 0
    return {"startupinfo": startupinfo, "creationflags": subprocess.CREATE_NO_WINDOW}
RISK_LABELS = {"1": "低风险", "2": "中低风险", "3": "中风险", "4": "中高风险", "5": "高风险"}


def enrich_report_fund_details(source: dict[str, Any]) -> dict[str, Any]:
    """为 Summary 补充基金类型、阶段收益和风险等级；失败时保留原报告。"""
    report = copy.deepcopy(source)
    if os.environ.get("TTFUND_DETAIL_ENRICH", "1").strip().lower() in {"0", "false", "off", "no"}:
        return report
    cli = shutil.which("ttskill")
    funds = report.get("fund_scores") or []
    if not cli or not funds:
        return report
    version = _installed_version(cli)
    if not version:
        return report

    cache: dict[str, dict[str, Any] | None] = {}
    histories: list[dict[str, float]] = []
    for fund in funds:
        fund_id = _first(fund.get("fund_code"), fund.get("fund_name"))
        if not fund_id:
            continue
        if fund_id not in cache:
            cache[fund_id] = _query_details(cli, version, fund_id)
        details = cache[fund_id]
        if not details:
            continue
        history = details.get("_nav_history")
        if isinstance(history, dict) and history:
            histories.append(history)
        for key, value in details.items():
            if not key.startswith("_") and value and not _first(fund.get(key)):
                fund[key] = value
        fund["detail_source"] = "天天基金 TTFUND_BASE_INFOS"
    portfolio = _equal_weight_portfolio_metrics(histories)
    metrics = report.setdefault("metrics", {})
    if portfolio.get("one_year_return") and not _first(metrics.get("one_year_return"), metrics.get("one_year_annualized_return")):
        metrics["one_year_return"] = portfolio["one_year_return"]
    if portfolio.get("max_drawdown") and not _first(metrics.get("max_drawdown")):
        metrics["max_drawdown"] = portfolio["max_drawdown"]
    return report


def _installed_version(cli: str) -> str:
    try:
        result = subprocess.run(
            [cli, "skill", "info", SKILL_ID, "--json"], capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=10, **_hidden_process_kwargs(),
        )
        if result.returncode == 0:
            return str(json.loads(result.stdout).get("version") or "")
    except Exception:
        pass
    return ""


def _query_details(cli: str, version: str, fund_id: str) -> dict[str, Any] | None:
    temp_dir = Path(tempfile.mkdtemp(prefix="ttfund_summary_detail_"))
    request_path = temp_dir / "request.json"
    output_path = temp_dir / "result.json"
    try:
        body = {"fcode": fund_id, "nav_range": "n"} if fund_id.isdigit() else {"fund_name": fund_id, "nav_range": "n"}
        request_path.write_text(json.dumps(body, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run(
            [cli, "invoke", SKILL_ID, "--action", "query", "--body", str(request_path),
             "--skill-version", version, "--output", str(output_path), "--summary"],
            capture_output=True, text=True, encoding="utf-8", errors="replace", timeout=45,
            **_hidden_process_kwargs(),
        )
        if result.returncode != 0 or not output_path.exists():
            return None
        payload = json.loads(output_path.read_text(encoding="utf-8-sig"))
        gateway_body = (((payload.get("data") or {}).get("raw_result") or {}).get("body") or {})
        rows = gateway_body.get("data") or []
        if not gateway_body.get("success") or not rows or not isinstance(rows[0], dict):
            return None
        details: dict[str, Any] = _extract_details(rows[0])
        comprehensive = ((gateway_body.get("expansion") or {}).get("comprehensive_info") or {})
        nav_history = comprehensive.get("nav_history") or {}
        history = _extract_nav_history(nav_history.get("items") or [])
        if history:
            details["_nav_history"] = history
            if not details.get("max_drawdown_1y"):
                details["max_drawdown_1y"] = _max_drawdown(history)
        holdings = comprehensive.get("fund_profile_holdings") or {}
        details["_asset_allocation"] = holdings.get("asset_allocation_latest") or {}
        details["_sector_allocation"] = holdings.get("sector_allocation") or []
        details["_themes"] = comprehensive.get("relate_theme") or []
        unique_rows = comprehensive.get("unique_info") or []
        if unique_rows and isinstance(unique_rows[0], dict):
            details["_sharpe1"] = unique_rows[0].get("SHARP1")
        return details
    except Exception:
        return None
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _extract_details(row: dict[str, Any]) -> dict[str, str]:
    risk_code = _first(row.get("RISKLEVEL"))
    return {
        "fund_code": _first(row.get("FCODE"), row.get("QDCODE")),
        "fund_name": _first(row.get("SHORTNAME"), row.get("FULLNAME")),
        "fund_type": _first(row.get("FTYPE")),
        "risk_level": RISK_LABELS.get(risk_code, risk_code),
        "one_year_return": _percent(row.get("SYL_1N")),
        "six_month_return": _percent(row.get("SYL_6Y")),
        "year_to_date_return": _percent(row.get("SYL_JN")),
        "since_inception_return": _percent(row.get("SYL_LN")),
        "max_drawdown_1y": _percent(row.get("MAXRETRA1")),
        "unit_nav": _first(row.get("DWJZ")),
        "nav_date": _first(row.get("FSRQ")),
    }


def _extract_nav_history(items: Any) -> dict[str, float]:
    history: dict[str, float] = {}
    if not isinstance(items, list):
        return history
    for item in items:
        if not isinstance(item, dict):
            continue
        date = _first(item.get("FSRQ"))
        value = _first(item.get("LJJZ"), item.get("DWJZ"))
        try:
            nav = float(value)
        except (TypeError, ValueError):
            continue
        if date and nav > 0:
            history[date] = nav
    return history


def _max_drawdown(history: dict[str, float]) -> str:
    peak = 0.0
    worst = 0.0
    for date in sorted(history):
        value = history[date]
        peak = max(peak, value)
        if peak > 0:
            worst = min(worst, value / peak - 1)
    return f"{worst * 100:.2f}%" if history else ""


def _equal_weight_portfolio_metrics(histories: list[dict[str, float]]) -> dict[str, str]:
    if not histories:
        return {}
    common_dates = set(histories[0])
    for history in histories[1:]:
        common_dates &= set(history)
    dates = sorted(common_dates)
    if len(dates) < 2:
        return {}
    starts = [history[dates[0]] for history in histories]
    levels = [sum(history[date] / start for history, start in zip(histories, starts)) / len(histories) for date in dates]
    peak = levels[0]
    worst = 0.0
    for level in levels:
        peak = max(peak, level)
        worst = min(worst, level / peak - 1)
    total_return = levels[-1] / levels[0] - 1
    return {"one_year_return": f"{total_return * 100:.2f}%", "max_drawdown": f"{worst * 100:.2f}%"}


def _percent(value: Any) -> str:
    text = _first(value)
    return f"{text}%" if text and not text.endswith("%") else text


def _first(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text and text not in {"--", "None", "null"}:
            return text
    return ""
