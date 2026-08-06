from __future__ import annotations

import copy
import json
import os
import shutil
import subprocess
import tempfile
from datetime import datetime
from pathlib import Path
from typing import Any


SKILL_ID = "TTFUND_NAV_INFO"


def _hidden_process_kwargs() -> dict[str, Any]:
    """Prevent ttskill from opening visible console windows on Windows."""
    if os.name != "nt":
        return {}
    startupinfo = subprocess.STARTUPINFO()
    startupinfo.dwFlags |= subprocess.STARTF_USESHOWWINDOW
    startupinfo.wShowWindow = 0
    return {"startupinfo": startupinfo, "creationflags": subprocess.CREATE_NO_WINDOW}


def enrich_report_fund_nav(source: dict[str, Any]) -> dict[str, Any]:
    """仅为 Summary 补齐缺失净值；CLI 不可用或查询失败时静默保留原数据。"""
    report = copy.deepcopy(source)
    if os.environ.get("TTFUND_NAV_ENRICH", "1").strip().lower() in {"0", "false", "off", "no"}:
        return report
    cli = shutil.which("ttskill")
    funds = report.get("fund_scores") or []
    if not cli or not funds:
        return report
    version = _installed_version(cli)
    if not version:
        return report

    cache: dict[str, dict[str, str] | None] = {}
    for fund in funds:
        if _existing_nav(fund):
            continue
        fund_id = _first(fund.get("fund_code"), fund.get("fund_name"))
        if not fund_id:
            continue
        if fund_id not in cache:
            cache[fund_id] = _query_latest_nav(cli, version, fund_id)
        result = cache[fund_id]
        if result:
            fund["unit_nav"] = result["unit_nav"]
            fund["nav_date"] = result["nav_date"]
            fund["nav_source"] = "天天基金 TTFUND_NAV_INFO"
    return report


def _installed_version(cli: str) -> str:
    try:
        result = subprocess.run(
            [cli, "skill", "info", SKILL_ID, "--json"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=10,
            **_hidden_process_kwargs(),
        )
        if result.returncode == 0:
            return str(json.loads(result.stdout).get("version") or "")
    except Exception:
        pass
    return ""


def _query_latest_nav(cli: str, version: str, fund_id: str) -> dict[str, str] | None:
    temp_dir = Path(tempfile.mkdtemp(prefix="ttfund_summary_nav_"))
    request_path = temp_dir / "request.json"
    output_path = temp_dir / "result.json"
    try:
        request_path.write_text(json.dumps({"fund_id": fund_id, "range": "y"}, ensure_ascii=False), encoding="utf-8")
        result = subprocess.run(
            [
                cli, "invoke", SKILL_ID, "--action", "query", "--body", str(request_path),
                "--skill-version", version, "--output", str(output_path), "--summary",
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=35,
            **_hidden_process_kwargs(),
        )
        if result.returncode != 0 or not output_path.exists():
            return None
        payload = json.loads(output_path.read_text(encoding="utf-8-sig"))
        body = (((payload.get("data") or {}).get("raw_result") or {}).get("body") or {})
        if not body.get("success"):
            return None
        items = (((body.get("data") or {}).get("nav_history") or {}).get("items") or {})
        return _latest_from_items(items)
    except Exception:
        return None
    finally:
        shutil.rmtree(temp_dir, ignore_errors=True)


def _latest_from_items(items: Any) -> dict[str, str] | None:
    points: list[tuple[str, str]] = []
    if isinstance(items, dict):
        dates = items.get("FSRQ") or []
        navs = items.get("DWJZ") or []
        points = [(str(date), str(navs[index])) for index, date in enumerate(dates) if index < len(navs) and navs[index] not in (None, "")]
    elif isinstance(items, list):
        points = [(str(item.get("FSRQ") or ""), str(item.get("DWJZ") or "")) for item in items if isinstance(item, dict) and item.get("DWJZ") not in (None, "")]
    valid = [(date, nav) for date, nav in points if date and nav]
    if not valid:
        return None
    date, nav = max(valid, key=lambda item: _date_key(item[0]))
    return {"nav_date": date, "unit_nav": nav}


def _date_key(value: str) -> datetime:
    for fmt in ("%Y-%m-%d", "%Y/%m/%d", "%Y%m%d"):
        try:
            return datetime.strptime(value[:10], fmt)
        except ValueError:
            continue
    return datetime.min


def _existing_nav(fund: dict[str, Any]) -> str:
    return _first(fund.get("unit_nav"), fund.get("current_nav"), fund.get("latest_nav"), fund.get("nav"))


def _first(*values: Any) -> str:
    for value in values:
        text = str(value or "").strip()
        if text:
            return text
    return ""
