# -*- coding: utf-8 -*-
"""可编辑报告生成器：HTML 内联编辑 + docx 导出。

输入：标准 backend_report.json (字典)
输出 (写到 output_dir)：
    editable_report.html          - 浏览器可打开，文字可内联编辑
    editable_report_data.json     - 持久化编辑内容（HTML 保存时下载）
    editable_report.docx          - Word 版本
"""
from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

import paths

PROJECT_ROOT = paths.PROJECT_ROOT
TEMPLATES_DIR = PROJECT_ROOT / "frontend" / "templates"

PLAN_NAMES = {
    1: "方案一_均衡量化修复型",
    2: "方案二_稳健修复型",
    3: "方案三_激进修复型",
    4: "方案四_指数增强型",
}

DEFAULT_RISK_WARNING = (
    "本报告仅供客户经理内部参考，不构成任何投资建议。"
    "基金投资有风险，过往业绩不预示未来表现，请投资者结合自身风险承受能力审慎决策。"
)


def _esc(v: Any) -> str:
    """HTML 转义 + 字符串化，避免 None 抛错。"""
    return html.escape(str(v or ""), quote=True)


def _default_data(report: dict[str, Any]) -> dict[str, Any]:
    """从 backend_report.json 提取默认可编辑字段。"""
    metrics = report.get("metrics", {}) or {}
    return {
        "client_id": report.get("client_id", "") or report.get("file_name", ""),
        "client_name": report.get("client_name", "") or report.get("client_id", ""),
        "report_date": report.get("report_date", ""),
        "summary": report.get("local_summary", ""),
        "metrics": {
            "近一年收益": metrics.get("one_year_return", "N/A"),
            "近一年年化": metrics.get("one_year_annualized_return", "N/A"),
            "最大回撤": metrics.get("max_drawdown", "N/A"),
            "回撤区间": metrics.get("max_drawdown_period", "N/A"),
            "持仓数量": metrics.get("fund_count", "N/A"),
            "建议数量": metrics.get("suggested_fund_count", "N/A"),
            "组合市值": metrics.get("market_value_raw", "N/A"),
        },
        "diagnosis_text": _compose_diagnosis(report),
        "plan_descriptions": [
            _default_plan_text(1, report),
            _default_plan_text(2, report),
            _default_plan_text(3, report),
            _default_plan_text(4, report),
        ],
        "risk_warning": DEFAULT_RISK_WARNING,
    }


def _compose_diagnosis(report: dict[str, Any]) -> str:
    """拼接诊断摘要文本（可被人工修改）。"""
    metrics = report.get("metrics", {}) or {}
    parts = [
        f"近一年收益：{metrics.get('one_year_return', 'N/A')}",
        f"近一年最大回撤：{metrics.get('max_drawdown', 'N/A')}",
        f"持仓基金数量：{metrics.get('fund_count', 'N/A')}（建议 {metrics.get('suggested_fund_count', 'N/A')}）",
    ]
    summary = report.get("local_summary", "")
    if summary:
        parts.append(summary)
    return "\n\n".join(parts)


def _default_plan_text(idx: int, report: dict[str, Any]) -> str:
    """每个方案的默认说明文字，用户可在 HTML 内修改。"""
    name = PLAN_NAMES.get(idx, f"方案{idx}")
    adds = report.get("add_recommendations", []) or []
    add_text = ""
    if adds:
        bullets = "\n".join(
            f"• {a.get('asset_type', '')}：{a.get('fund_name', '')}（{a.get('theme', '')}）权重 {a.get('weight', '')}"
            for a in adds
        )
        add_text = f"\n\n拟增配方向：\n{bullets}"
    return f"{name}：基于客户当前持仓与风险偏好，给出该风险等级下的修复方案。{add_text}"


def build_editable_report(
    report: dict[str, Any],
    output_dir: Path,
    *,
    existing_data: dict[str, Any] | None = None,
) -> dict[str, Path]:
    """从 backend_report.json 生成可编辑报告三件套。

    Parameters
    ----------
    report : dict
        标准 backend_report.json 字典
    output_dir : Path
        报告输出目录（通常为 outputs/{客户}_{日期}_{时分}/）
    existing_data : dict | None
        已保存的编辑内容（用于"续编辑"），None 则用 report 自动生成默认

    Returns
    -------
    dict[str, Path]
        写入的文件路径字典：{"html": ..., "data": ..., "docx": ...}
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    data = existing_data or _default_data(report)

    html_path = output_dir / "editable_report.html"
    json_path = output_dir / "editable_report_data.json"
    docx_path = output_dir / "editable_report.docx"

    html_path.write_text(_render_html(data), encoding="utf-8")
    json_path.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    _render_docx(data, docx_path)

    return {"html": html_path, "data": json_path, "docx": docx_path}


def _render_html(data: dict[str, Any]) -> str:
    """渲染 editable_report.html（含 contenteditable + 保存按钮 + 打印样式）。"""
    template_path = TEMPLATES_DIR / "editable_report.html"
    css_path = TEMPLATES_DIR / "editable_report_styles.css"
    js_path = TEMPLATES_DIR / "editable_report.js"

    template = template_path.read_text(encoding="utf-8")
    css_text = css_path.read_text(encoding="utf-8")
    js_text = js_path.read_text(encoding="utf-8")

    # JSON 注入到 script 标签里；用 html.escape 避免 </script> 提前闭合
    payload = json.dumps(data, ensure_ascii=False).replace("</", "<\\/")

    return (
        template
        .replace("__CSS__", css_text)
        .replace("__JS__", js_text)
        .replace("__DATA__", payload)
    )


def _render_docx(data: dict[str, Any], output_path: Path) -> None:
    """用 python-docx 渲染 Word 文档。"""
    try:
        from docx import Document
    except ImportError as e:
        raise ImportError(
            "缺少 python-docx 依赖，请先运行: pip install python-docx>=1.0.0"
        ) from e

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    doc = Document()

    # 中文文档标题
    doc.add_heading(f"{data.get('client_name', '')} 基金诊断报告", level=0)

    # 客户信息
    p = doc.add_paragraph()
    p.add_run("客户编号：").bold = True
    p.add_run(str(data.get("client_id", "")))
    p = doc.add_paragraph()
    p.add_run("报告日期：").bold = True
    p.add_run(str(data.get("report_date", "")))

    # 核心指标
    doc.add_heading("一、核心指标", level=1)
    metrics = data.get("metrics", {}) or {}
    if metrics:
        for k, v in metrics.items():
            doc.add_paragraph(f"{k}：{v}", style="List Bullet")
    else:
        doc.add_paragraph("（暂无）")

    # 诊断摘要
    doc.add_heading("二、诊断摘要", level=1)
    for para in str(data.get("diagnosis_text", "")).split("\n\n"):
        if para.strip():
            doc.add_paragraph(para.strip())

    # 配置方案说明
    doc.add_heading("三、配置方案说明", level=1)
    plan_descs = data.get("plan_descriptions", []) or []
    for i, desc in enumerate(plan_descs, 1):
        doc.add_heading(f"方案 {i}（{PLAN_NAMES.get(i, '')}）", level=2)
        if desc and desc.strip():
            for para in desc.split("\n\n"):
                if para.strip():
                    doc.add_paragraph(para.strip())
        else:
            doc.add_paragraph("（未填写）")

    # 风险提示
    doc.add_heading("四、风险提示", level=1)
    doc.add_paragraph(str(data.get("risk_warning", "")))

    doc.save(output_path)


__all__ = ["build_editable_report", "_default_data", "_render_docx"]
