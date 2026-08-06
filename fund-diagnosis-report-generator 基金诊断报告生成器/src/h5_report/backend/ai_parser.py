from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from typing import Any


SCHEMA_HINT = {
    "client_id": "",
    "report_date": "YYYY/MM/DD",
    "metrics": {
        "one_year_return": "",
        "max_drawdown": "",
        "max_drawdown_period": "",
        "fund_count": "",
        "suggested_fund_count": "",
        "market_value_raw": "",
    },
    "asset_allocation": {
        "asset_type_rows": [{"asset_type": "股票", "amount_raw": "0.00", "weight": "0.00%"}],
        "risk_type_rows": [{"risk_type": "A股", "fund_code": "", "fund_name": "", "investment_style": "", "fund_weight": "", "risk_type_total": ""}],
    },
    "industry": {
        "industry_rows": [{"industry": "", "amount_raw": "", "equity_weight": "", "valuation": ""}],
        "suggested_add_industries": [],
        "concentration_summary": "",
    },
    "fund_scores": [{"fund_name": "", "fund_code": "", "investment_style": "", "overall_score": "", "overall_rating": ""}],
    "add_recommendations": [{"asset_type": "", "fund_name": "", "fund_code": ""}],
    "local_summary": "",
}


def ai_docx_to_source(extracted: dict[str, Any]) -> dict[str, Any] | None:
    api_key = os.environ.get("OPENAI_API_KEY")
    if not api_key:
        return None
    model = os.environ.get("OPENAI_MODEL", "gpt-4.1-mini")
    text = compact_extracted(extracted)
    prompt = (
        "你是基金组合诊断报告解析器。请从用户提供的 DOCX 抽取文本和表格中，"
        "提取一张基金组合诊断摘要页所需字段。只返回 JSON，不要 Markdown。"
        "如果字段缺失就填空字符串或空数组。字段结构必须贴近这个 schema：\n"
        f"{json.dumps(SCHEMA_HINT, ensure_ascii=False)}\n\n"
        "注意：不要编造基金名称、代码、收益率、日期或金额；只能使用原文出现的数据。"
    )
    body = {
        "model": model,
        "input": [
            {"role": "system", "content": prompt},
            {"role": "user", "content": text[:45000]},
        ],
        "text": {"format": {"type": "json_object"}},
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(body).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            payload = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError):
        return None

    content = extract_response_text(payload)
    if not content:
        return None
    try:
        parsed = json.loads(content)
    except json.JSONDecodeError:
        return None
    parsed["status"] = "ai"
    parsed["file_name"] = extracted.get("file_name", "")
    return parsed


def compact_extracted(extracted: dict[str, Any]) -> str:
    lines = [f"文件名：{extracted.get('file_name', '')}", "", "段落："]
    lines.extend(extracted.get("paragraphs") or [])
    lines.append("")
    lines.append("表格：")
    for index, table in enumerate(extracted.get("tables") or [], start=1):
        lines.append(f"[表格 {index}]")
        for row in table:
            lines.append(" | ".join(row))
    return "\n".join(lines)


def extract_response_text(payload: dict[str, Any]) -> str:
    if payload.get("output_text"):
        return payload["output_text"]
    chunks = []
    for item in payload.get("output", []):
        for content in item.get("content", []):
            if content.get("type") in {"output_text", "text"}:
                chunks.append(content.get("text", ""))
    return "".join(chunks).strip()

