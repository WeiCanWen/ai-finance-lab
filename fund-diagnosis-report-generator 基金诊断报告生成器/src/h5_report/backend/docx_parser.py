from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from docx import Document

from normalizer import clean_text, extract_date, first_nonempty


def extract_docx(path: Path) -> dict[str, Any]:
    doc = Document(str(path))
    paragraphs = [clean_text(p.text) for p in doc.paragraphs if clean_text(p.text)]
    tables = []
    for table in doc.tables:
        rows = []
        for row in table.rows:
            cells = [clean_text(cell.text) for cell in row.cells]
            if any(cells):
                rows.append(cells)
        if rows:
            tables.append(rows)
    return {
        "file_name": path.name,
        "paragraphs": paragraphs,
        "tables": tables,
        "plain_text": "\n".join(paragraphs + ["\t".join(cell for cell in row) for table in tables for row in table]),
    }


def heuristic_docx_to_source(extracted: dict[str, Any]) -> dict[str, Any]:
    text = extracted.get("plain_text") or ""
    source: dict[str, Any] = {
        "file_name": extracted.get("file_name", ""),
        "client_id": parse_client_id(extracted.get("file_name", ""), text),
        "report_date": parse_report_date(extracted.get("file_name", ""), text),
        "metrics": parse_metrics(text),
        "asset_allocation": {
            "asset_type_rows": [],
            "risk_type_rows": [],
            "diagnosis": "",
        },
        "industry": {
            "industry_rows": [],
            "suggested_add_industries": [],
            "concentration_summary": "",
        },
        "fund_scores": [],
        "add_recommendations": [],
        "local_summary": "",
        "status": "heuristic",
    }

    for table in extracted.get("tables") or []:
        classified = classify_table(table)
        if classified["kind"] == "asset":
            source["asset_allocation"]["asset_type_rows"].extend(classified["rows"])
        elif classified["kind"] == "risk":
            source["asset_allocation"]["risk_type_rows"].extend(classified["rows"])
        elif classified["kind"] == "industry":
            source["industry"]["industry_rows"].extend(classified["rows"])
        elif classified["kind"] == "fund_score":
            source["fund_scores"].extend(classified["rows"])
        elif classified["kind"] == "add_recommendation":
            source["add_recommendations"].extend(classified["rows"])

    source["industry"]["suggested_add_industries"] = parse_suggested_industries(text)
    source["local_summary"] = parse_summary(text, source)
    return source


def parse_client_id(file_name: str, text: str) -> str:
    for pattern in [r"客户(?:号|ID)?[:：\s]*([A-Za-z0-9_-]+)", r"client[_\s-]?id[:：\s]*([A-Za-z0-9_-]+)"]:
        match = re.search(pattern, text, re.I)
        if match:
            return match.group(1)
    match = re.match(r"([A-Za-z0-9_-]+)[_ -]", file_name)
    return match.group(1) if match else ""


def parse_report_date(file_name: str, text: str) -> str:
    return first_nonempty(extract_date(text[:800]), extract_date(file_name))


def parse_metrics(text: str) -> dict[str, str]:
    metrics = {
        "one_year_return": find_near_percent(text, ["近一年", "一年收益", "组合收益", "年化收益"]),
        "max_drawdown": find_near_percent(text, ["最大回撤", "回撤"]),
        "max_drawdown_period": find_period(text),
        "fund_count": find_count(text, ["当前持有", "持有", "基金数量"]),
        "suggested_fund_count": find_suggested_count(text),
        "market_value_raw": find_market_value(text),
    }
    return {key: value for key, value in metrics.items() if value}


def find_near_percent(text: str, keywords: list[str]) -> str:
    for keyword in keywords:
        pattern = re.compile(rf"{re.escape(keyword)}[^%\n\r]{{0,40}}(-?\d+(?:\.\d+)?%)")
        match = pattern.search(text)
        if match:
            return match.group(1)
    return ""


def find_period(text: str) -> str:
    match = re.search(r"(20\d{2}[-/]\d{1,2}[-/]\d{1,2})\s*[-至~—]\s*(20\d{2}[-/]\d{1,2}[-/]\d{1,2})", text)
    return f"{match.group(1)}-{match.group(2)}" if match else ""


def find_count(text: str, keywords: list[str]) -> str:
    for keyword in keywords:
        match = re.search(rf"{re.escape(keyword)}[^\n\r]{{0,20}}(\d+)\s*只", text)
        if match:
            return match.group(1)
    match = re.search(r"(\d+)\s*只基金", text)
    return match.group(1) if match else ""


def find_suggested_count(text: str) -> str:
    match = re.search(r"建议[^\n\r]{0,20}?(\d+\s*[-~至]\s*\d+)\s*只", text)
    return match.group(1).replace("至", "-").replace("~", "-").replace(" ", "") if match else ""


def find_market_value(text: str) -> str:
    match = re.search(r"(?:组合市值|市值|资产规模)[^\n\r]{0,20}?(\d+(?:\.\d+)?)\s*(元|万元|万)?", text)
    if not match:
        return ""
    unit = match.group(2) or "元"
    return f"{match.group(1)}{unit}"


def classify_table(table: list[list[str]]) -> dict[str, Any]:
    if not table:
        return {"kind": "unknown", "rows": []}
    header = [clean_text(cell) for cell in table[0]]
    header_text = "|".join(header)
    data_rows = table[1:]
    if "资产类型" in header_text and "占比" in header_text:
        return {"kind": "asset", "rows": rows_to_dicts(header, data_rows, {"资产类型": "asset_type", "金额": "amount_raw", "占比": "weight"})}
    if "风险类型" in header_text:
        return {"kind": "risk", "rows": rows_to_dicts(header, data_rows, {"风险类型": "risk_type", "基金名称": "fund_name", "基金代码": "fund_code", "投资风格": "investment_style", "占比": "fund_weight"})}
    if "行业" in header_text and ("估值" in header_text or "权益" in header_text):
        return {"kind": "industry", "rows": rows_to_dicts(header, data_rows, {"行业": "industry", "金额": "amount_raw", "权益": "equity_weight", "占比": "equity_weight", "估值": "valuation"})}
    if "基金名称" in header_text and ("综合得分" in header_text or "综合评级" in header_text):
        return {"kind": "fund_score", "rows": rows_to_dicts(header, data_rows, {"基金名称": "fund_name", "基金代码": "fund_code", "投资风格": "investment_style", "综合得分": "overall_score", "综合评级": "overall_rating"})}
    if "增配" in header_text or "资产类型" in header_text and "基金代码" in header_text:
        return {"kind": "add_recommendation", "rows": rows_to_dicts(header, data_rows, {"资产类型": "asset_type", "基金名称": "fund_name", "基金代码": "fund_code"})}
    return {"kind": "unknown", "rows": []}


def rows_to_dicts(header: list[str], rows: list[list[str]], mapping: dict[str, str]) -> list[dict[str, str]]:
    result = []
    mapped_indices: list[tuple[int, str]] = []
    for index, title in enumerate(header):
        for needle, key in mapping.items():
            if needle in title:
                mapped_indices.append((index, key))
                break
    for row in rows:
        item = {}
        for index, key in mapped_indices:
            item[key] = row[index] if index < len(row) else ""
        if any(item.values()):
            result.append(item)
    return result


def parse_suggested_industries(text: str) -> list[str]:
    match = re.search(r"建议增配(?:以下)?(.{0,80}?)(?:。|\n|$)", text)
    if not match:
        return []
    return [item.strip(" ：:，,、。 ") for item in re.split(r"[、,，|]", match.group(1)) if item.strip(" ：:，,、。 ")]


def parse_summary(text: str, source: dict[str, Any]) -> str:
    for line in text.splitlines():
        line = clean_text(line)
        if len(line) >= 28 and ("建议" in line or "组合" in line) and ("收益" in line or "配置" in line):
            return line[:150]
    metrics = source.get("metrics") or {}
    return f"当前组合近一年收益为{metrics.get('one_year_return', '--')}，最大回撤为{metrics.get('max_drawdown', '--')}。建议保留优质基金、替换弱势基金，并提升多元资产配置。"

