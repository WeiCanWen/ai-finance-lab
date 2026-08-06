from __future__ import annotations

import hashlib
import json
import re
from datetime import datetime
from pathlib import Path
from typing import Any


ASSET_COLORS = {
    "股票": "#003b83",
    "债券": "#1d7fd0",
    "基金": "#19aaa5",
    "现金": "#dcae43",
    "权证": "#9aa3ad",
    "其它": "#ff7f22",
    "其他": "#ff7f22",
}

RISK_NOTICE = "基金过往业绩不代表未来表现，市场有风险，投资需谨慎。"
WEAK_RATINGS = ("一般", "稍差", "较差", "差")
GOOD_RATINGS = ("优秀", "良好")


def make_report_id(source_name: str, payload: bytes | str) -> str:
    if isinstance(payload, str):
        payload = payload.encode("utf-8", errors="ignore")
    digest = hashlib.sha1(source_name.encode("utf-8", errors="ignore") + payload).hexdigest()
    return digest[:12]


def numeric(value: Any, default: float = 0.0) -> float:
    text = str(value or "")
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if not match:
        return default
    return float(match.group(0))


def percent_value(value: Any) -> float:
    return numeric(value)


def clean_text(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value or "")).strip()


def first_nonempty(*values: Any) -> str:
    for value in values:
        text = clean_text(value)
        if text:
            return text
    return ""


def truncate(text: str, max_len: int) -> str:
    text = clean_text(text)
    if len(text) <= max_len:
        return text
    return text[: max_len - 1].rstrip("，。；、 ") + "…"


def rating_class(text: str) -> str:
    if "极度高估" in text or "高估" in text:
        return "hot"
    if "极度低估" in text or "低估" in text:
        return "cool"
    if "较差" in text or "稍差" in text:
        return "bad"
    if "优秀" in text or "良好" in text:
        return "good"
    return "neutral"


def normalize_from_source(source: dict[str, Any], report_id: str, source_type: str, source_name: str) -> dict[str, Any]:
    metrics = source.get("metrics") or {}
    allocation = source.get("asset_allocation") or {}
    industry = source.get("industry") or {}

    asset_rows = normalize_asset_rows(allocation.get("asset_type_rows") or source.get("asset_rows") or [])
    risk_rows = normalize_risk_rows(allocation.get("risk_type_rows") or source.get("risk_type_rows") or [])
    industry_rows = normalize_industry_rows(industry.get("industry_rows") or source.get("industry_rows") or [])
    fund_scores = normalize_fund_scores(source.get("fund_scores") or [])
    add_recommendations = source.get("add_recommendations") or []
    suggested_industries = industry.get("suggested_add_industries") or source.get("suggested_add_industries") or []

    report_date = first_nonempty(source.get("report_date"), extract_date(source_name), datetime.now().strftime("%Y/%m/%d"))
    client_id = clean_text(source.get("client_id") or "")
    market_value = first_nonempty(metrics.get("market_value_raw"), source.get("market_value_raw"))

    good_count = len(source.get("good_funds") or [row for row in fund_scores if row.get("ratingClass") == "good"])
    weak_count = len(source.get("weak_funds") or [row for row in fund_scores if row.get("ratingClass") == "bad"])
    fund_count = first_nonempty(metrics.get("fund_count"), str(len(fund_scores) or len(risk_rows) or ""))

    context = {
        "stockWeight": find_weight(asset_rows, "股票"),
        "bondWeight": find_weight(asset_rows, "债券"),
        "cashWeight": find_weight(asset_rows, "现金"),
        "topIndustries": [row["industry"] for row in industry_rows[:3] if row.get("industry")],
        "suggestedIndustries": [clean_text(item) for item in suggested_industries if clean_text(item)],
        "goodCount": good_count,
        "weakCount": weak_count,
        "fundCount": fund_count,
    }

    headline = make_headline(source, context)
    diagnostics = make_core_diagnostics(source, context)
    add_directions = make_add_directions(add_recommendations, suggested_industries)
    fund_actions = make_fund_actions(fund_scores)
    strengths, weaknesses = make_portfolio_evidence(source, context, fund_actions, industry_rows)
    dip_buy_opportunities = make_dip_buy_opportunities(add_recommendations, fund_actions, industry_rows)
    reduce_count = sum(1 for item in fund_actions if item["actionClass"] == "reduce")
    hold_count = sum(1 for item in fund_actions if item["actionClass"] == "hold")

    return {
        "id": report_id,
        "sourceType": source_type,
        "sourceName": source_name,
        "meta": {
            "title": "基金组合诊断摘要",
            "reportDate": report_date,
            "clientId": client_id,
            "version": "客户沟通版",
        },
        "headline": headline,
        "metrics": [
            {
                "label": "近一年组合收益",
                "value": first_nonempty(metrics.get("one_year_return"), metrics.get("one_year_annualized_return"), "--"),
                "sub": "",
                "tone": "gold",
            },
            {
                "label": "最大回撤",
                "value": first_nonempty(metrics.get("max_drawdown"), "--"),
                "sub": first_nonempty(metrics.get("max_drawdown_period"), ""),
                "tone": "blue",
            },
            {
                "label": "当前持有",
                "value": f"{fund_count or '--'}只基金",
                "sub": "",
                "tone": "gold",
            },
            {
                "label": "建议配置",
                "value": f"{first_nonempty(metrics.get('suggested_fund_count'), '3-4')}只基金",
                "sub": "",
                "tone": "gold",
            },
            {
                "label": "组合市值（估算）",
                "value": market_value or "--",
                "sub": "",
                "tone": "gold",
            },
        ],
        "coreDiagnostics": diagnostics,
        "assetRows": asset_rows,
        "riskRows": risk_rows,
        "industryRows": industry_rows,
        # 每一条输入基金都必须有一条动作结论；不要按固定数量截断。
        "fundScores": fund_scores,
        "fundActions": fund_actions,
        "actionOverview": {"reduce": reduce_count, "hold": hold_count, "watch": len(fund_actions) - reduce_count - hold_count},
        "portfolioStrengths": strengths,
        "portfolioWeaknesses": weaknesses,
        "dipBuyOpportunities": dip_buy_opportunities,
        "assetDiagnosis": make_asset_diagnosis(asset_rows),
        "industryAdvice": make_industry_advice(add_directions, industry.get("concentration_summary")),
        "addDirections": add_directions,
        "riskNotice": RISK_NOTICE,
        "rawSource": source,
    }


def normalize_asset_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for row in rows:
        name = first_nonempty(row.get("asset_type"), row.get("type"), row.get("name"))
        if not name:
            continue
        amount = first_nonempty(row.get("amount_raw"), row.get("amount"), row.get("金额（元）"), row.get("金额"))
        weight = first_nonempty(row.get("weight"), row.get("占比"), row.get("ratio"))
        normalized.append(
            {
                "assetType": name,
                "amount": amount or "0.00",
                "weight": weight or "0.00%",
                "weightValue": percent_value(weight),
                "color": ASSET_COLORS.get(name, "#7c8aa0"),
            }
        )
    return normalized


def normalize_risk_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    groups: dict[str, dict[str, Any]] = {}
    for row in rows:
        risk_type = first_nonempty(row.get("risk_type"), row.get("风险类型"), row.get("type"))
        if not risk_type:
            continue
        group = groups.setdefault(risk_type, {"riskType": risk_type, "fundCount": 0, "weightTotal": 0.0, "funds": []})
        group["fundCount"] += 1
        group["weightTotal"] += percent_value(row.get("fund_weight") or row.get("weight"))
        fund_name = first_nonempty(row.get("fund_name"), row.get("代表基金（示例）"), row.get("基金名称"))
        if fund_name:
            group["funds"].append(fund_name)
        explicit_total = first_nonempty(row.get("risk_type_total"), row.get("占比"))
        if explicit_total:
            group["explicitTotal"] = explicit_total

    result = []
    for group in groups.values():
        weight = group.get("explicitTotal") or f"{group['weightTotal']:.2f}%"
        result.append(
            {
                "riskType": group["riskType"],
                "fundCount": f"{group['fundCount']}只",
                "weight": weight,
                "sampleFunds": "、".join(group["funds"][:2]) or "—",
            }
        )
    total_count = sum(numeric(row["fundCount"]) for row in result)
    if result:
        result.append({"riskType": "合计", "fundCount": f"{int(total_count)}只", "weight": "100.00%", "sampleFunds": "—"})
    return result


def normalize_industry_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for row in rows:
        name = first_nonempty(row.get("industry"), row.get("行业"))
        if not name:
            continue
        valuation = first_nonempty(row.get("valuation"), row.get("估值水平"), row.get("assessment"))
        normalized.append(
            {
                "industry": name,
                "amount": first_nonempty(row.get("amount_raw"), row.get("金额（元）"), row.get("amount"), "0.00"),
                "equityWeight": first_nonempty(row.get("equity_weight"), row.get("占权益比"), row.get("weight"), "0.00%"),
                "valuation": valuation or "—",
                "ratingClass": rating_class(valuation),
            }
        )
    return sorted(normalized, key=lambda item: percent_value(item["equityWeight"]), reverse=True)[:9]


def normalize_fund_scores(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    normalized = []
    for row in rows:
        name = first_nonempty(row.get("fund_name"), row.get("基金名称"))
        if not name:
            continue
        rating = first_nonempty(row.get("overall_rating"), row.get("综合评级"), row.get("rating"))
        normalized.append(
            {
                "fundName": name,
                "fundCode": first_nonempty(row.get("fund_code"), row.get("基金代码")),
                "style": first_nonempty(row.get("investment_style"), row.get("投资风格"), row.get("style")),
                "score": first_nonempty(row.get("overall_score"), row.get("综合得分"), row.get("score"), "--"),
                "rating": rating or "--",
                "ratingClass": rating_class(rating),
                "nav": first_nonempty(
                    row.get("unit_nav"), row.get("current_nav"), row.get("latest_nav"), row.get("nav"),
                    row.get("单位净值"), row.get("最新净值"), row.get("当前净值"),
                ),
                "navDate": first_nonempty(row.get("nav_date"), row.get("net_value_date"), row.get("净值日期")),
                "navSource": first_nonempty(row.get("nav_source"), row.get("净值来源")),
                "volatilityRisk": first_nonempty(row.get("volatility_risk"), row.get("波动风险")),
                "capture": first_nonempty(row.get("up_down_capture"), row.get("上下行捕获")),
                "performanceRating": first_nonempty(row.get("performance_rating"), row.get("业绩评价")),
                "fundType": first_nonempty(row.get("fund_type"), row.get("基金类型")),
                "riskLevel": first_nonempty(row.get("risk_level"), row.get("风险等级")),
                "oneYearReturn": first_nonempty(row.get("one_year_return"), row.get("近一年收益")),
                "sixMonthReturn": first_nonempty(row.get("six_month_return"), row.get("近六个月收益")),
                "yearToDateReturn": first_nonempty(row.get("year_to_date_return"), row.get("今年以来收益")),
                "sinceInceptionReturn": first_nonempty(row.get("since_inception_return"), row.get("成立以来收益")),
                "maxDrawdown1y": first_nonempty(row.get("max_drawdown_1y"), row.get("近一年最大回撤")),
                "actionClass": clean_text(row.get("actionClass")),
            }
        )
    return sorted(normalized, key=lambda item: numeric(item["score"]), reverse=True)


def make_fund_actions(fund_scores: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """综合评分、评级和真实阶段收益生成动作；单位净值只作辅助信息。"""
    result = []
    for row in fund_scores:
        explicit = clean_text(row.get("actionClass"))
        rating = clean_text(row.get("rating"))
        score = numeric(row.get("score"), -1)
        nav_text = clean_text(row.get("nav"))
        nav_value = numeric(nav_text, -1) if nav_text else -1
        nav_below_one = nav_value >= 0 and nav_value < 1
        one_year = numeric(row.get("oneYearReturn"), 0)
        since_inception = numeric(row.get("sinceInceptionReturn"), 0)
        has_return_data = bool(row.get("oneYearReturn") or row.get("sinceInceptionReturn"))
        weak_rating = any(label in rating for label in WEAK_RATINGS)
        strong_quality = any(label in rating for label in GOOD_RATINGS) or score >= 75
        consistent_positive = has_return_data and one_year > 0 and since_inception > 0

        if (weak_rating and not consistent_positive) or (has_return_data and one_year < 0 and since_inception < 0) or (has_return_data and since_inception <= -20 and one_year < 10):
            action, action_class = "减仓/退出", "reduce"
        elif (strong_quality and (not has_return_data or one_year >= 0)) or consistent_positive:
            action, action_class = "继续持有", "hold"
        elif score < 0 and not rating and not has_return_data and explicit == "reduce":
            action, action_class = "减仓/退出", "reduce"
        else:
            action, action_class = "继续持有", "hold"

        evidence = []
        if nav_text:
            nav_date = f"（{row.get('navDate')}）" if row.get("navDate") else ""
            evidence.append(f"单位净值{nav_text}{nav_date}" + ("，仍低于初始面值，但需结合收益修复判断" if nav_below_one else "，当前高于初始面值"))
        else:
            evidence.append("净值未提供，本次不按净值触发")
        if rating and rating != "--":
            score_text = f"、综合得分{row['score']}" if score >= 0 else ""
            evidence.append(f"综合评价{rating}{score_text}" + ("，整体质量表现偏弱" if weak_rating else ""))
        if row.get("performanceRating"):
            evidence.append(f"业绩评价{row['performanceRating']}")
        if row.get("volatilityRisk"):
            evidence.append(f"波动风险{row['volatilityRisk']}")

        if action_class == "reduce":
            conclusion = "分批降低仓位；若后续评分与业绩仍无改善，可退出，腾出资金给更高质量或更分散的方向。"
        elif action_class == "hold":
            style = clean_text(row.get("style")) or "当前"
            conclusion = f"质量指标较好，可保留作为{style}配置；控制单只权重并持续复核回撤。"
        else:
            conclusion = "当前没有充分的调出证据，暂按保留处理，并持续复核收益与回撤。"

        result.append({
            **row,
            "action": action,
            "actionClass": action_class,
            "reason": "；".join(evidence[:3]) + "。" + conclusion,
        })
    return result


def make_portfolio_evidence(
    source: dict[str, Any],
    context: dict[str, Any],
    fund_actions: list[dict[str, Any]],
    industry_rows: list[dict[str, Any]],
) -> tuple[list[str], list[str]]:
    metrics = source.get("metrics") or {}
    strengths: list[str] = []
    weaknesses: list[str] = []
    one_year = first_nonempty(metrics.get("one_year_return"), metrics.get("one_year_annualized_return"))
    drawdown = first_nonempty(metrics.get("max_drawdown"), "--")
    if one_year:
        target = strengths if numeric(one_year) > 0 else weaknesses
        target.append(f"近一年收益{one_year}，" + ("组合取得正收益" if numeric(one_year) > 0 else "收益为负，修复能力偏弱"))
    if drawdown != "--":
        weaknesses.append(f"最大回撤{drawdown}，说明持有期间仍可能出现明显波动")

    good = [item for item in fund_actions if item["actionClass"] == "hold"]
    weak = [item for item in fund_actions if item["actionClass"] == "reduce"]
    if good:
        strengths.append(f"{len(good)}只基金综合评价达到良好/优秀或得分较高，为组合提供质量支撑")
    if weak:
        weaknesses.append(f"{len(weak)}只基金触发调出规则，弱势持仓数量偏多，影响资金使用效率")

    stock = numeric(context.get("stockWeight"))
    hot = [row["industry"] for row in industry_rows if row.get("ratingClass") == "hot"]
    cool = [row["industry"] for row in industry_rows if row.get("ratingClass") == "cool"]
    if stock >= 60:
        concentration = f"股票资产占比{context.get('stockWeight') or '--'}，组合对权益市场波动较敏感"
        if hot:
            concentration += f"；{'、'.join(hot[:2])}处于高估/极度高估"
        weaknesses.append(concentration)
    elif context.get("stockWeight"):
        strengths.append(f"股票资产占比{context['stockWeight']}，权益暴露相对可控")

    if hot and stock < 60:
        weaknesses.append(f"{ '、'.join(hot[:3]) }处于高估/极度高估，集中持有会放大估值回落风险")
    if cool:
        strengths.append(f"{ '、'.join(cool[:2]) }处于低估/极度低估，提供分批布局观察窗口")
    return strengths[:3] or ["暂无足够数据判断优势"], weaknesses[:3] or ["暂无足够数据判断短板"]


def make_dip_buy_opportunities(
    recommendations: list[dict[str, Any]],
    fund_actions: list[dict[str, Any]],
    industry_rows: list[dict[str, Any]],
) -> list[dict[str, str]]:
    low_value = [row["industry"] for row in industry_rows if row.get("ratingClass") == "cool"]
    opportunities: list[dict[str, str]] = []
    for row in recommendations:
        name = first_nonempty(row.get("fund_name"), row.get("基金名称"))
        if not name:
            continue
        asset = first_nonempty(row.get("asset_type"), row.get("资产类型"), "增配方向")
        theme = first_nonempty(row.get("theme"), row.get("投资主题"))
        code = first_nonempty(row.get("fund_code"), row.get("基金代码"))
        reason = theme or f"用于补充{asset}暴露，降低组合对单一市场或单一风格的依赖"
        opportunities.append({
            "fundName": name,
            "fundCode": code,
            "direction": asset,
            "action": "分批定投",
            "reason": f"{reason}；建议分期投入，不以单次买入判断市场底部。",
        })
        if len(opportunities) >= 3:
            return opportunities

    for row in fund_actions:
        if row["actionClass"] != "hold" or any(item["fundName"] == row["fundName"] for item in opportunities):
            continue
        valuation_note = f"，并可关注{'、'.join(low_value[:2])}等低估方向" if low_value else ""
        opportunities.append({
            "fundName": row["fundName"],
            "fundCode": row.get("fundCode", ""),
            "direction": row.get("style") or "优质基金",
            "action": "定投观察",
            "reason": f"综合评价{row.get('rating') or '--'}、得分{row.get('score') or '--'}，质量基础较好{valuation_note}；仍需分批投入并控制仓位。",
        })
        if len(opportunities) >= 3:
            break
    return opportunities


def make_headline(source: dict[str, Any], context: dict[str, Any]) -> str:
    top_industries = "、".join(context["topIndustries"][:2])
    suggested = make_add_directions(source.get("add_recommendations") or [], context["suggestedIndustries"])
    stock = numeric((context.get("stockWeight") or "0").replace("%", ""))
    equity_desc = "偏高" if stock >= 60 else "相对均衡"
    return truncate(
        f"近一年收益表现较好，但权益资产占比{equity_desc}，行业集中于{top_industries or '重点赛道'}；"
        f"建议保留优质基金、替换弱势基金，并增加{(suggested or '多元资产').replace(' | ', '、')}等多元资产配置。",
        96,
    )


def make_core_diagnostics(source: dict[str, Any], context: dict[str, Any]) -> list[dict[str, str]]:
    weak_count = context.get("weakCount") or 0
    good_count = context.get("goodCount") or 0
    total = context.get("fundCount") or "--"
    high_valuation = "、".join(context.get("topIndustries", [])[:3])
    return [
        {
            "number": "1",
            "title": "组合配置：",
            "body": truncate(
                f"股票资产占比约{context['stockWeight'] or '--'}，债券占比约{context['bondWeight'] or '--'}，现金占比约{context['cashWeight'] or '--'}。当前组合偏权益，建议提升多元配置。",
                72,
            ),
        },
        {
            "number": "2",
            "title": "行业穿透：",
            "body": truncate(
                f"组合集中于{high_valuation or '重点行业'}等板块，需关注高估或极度高估行业，适度增配低估或分散型方向。",
                72,
            ),
        },
        {
            "number": "3",
            "title": "个基质量：",
            "body": truncate(
                f"{total}只基金中有{good_count}只综合表现较好，{weak_count}只建议重点跟踪或替换，保留优质基金并提升资金使用效率。",
                72,
            ),
        },
    ]


def make_asset_diagnosis(asset_rows: list[dict[str, Any]]) -> str:
    stock = find_weight(asset_rows, "股票")
    bond = find_weight(asset_rows, "债券")
    return truncate(f"您的配置比例建议调整，当前股票约{stock or '--'}、债券约{bond or '--'}，建议增加中债、港股、美股、美债、黄金类基金配置，提高资产配置的多元性。", 76)


def make_industry_advice(add_directions: str, summary: str | None = None) -> str:
    if add_directions:
        return truncate(f"建议增配以下低估或极度低估方向的权益基金：{add_directions}。", 82)
    return truncate(summary or "建议关注低估、分散度较高的行业方向，降低单一高估赛道对组合波动的影响。", 82)


def make_add_directions(add_recommendations: list[dict[str, Any]], suggested_industries: list[Any]) -> str:
    names = []
    for row in add_recommendations:
        asset = first_nonempty(row.get("asset_type"), row.get("资产类型"))
        if asset:
            names.append(asset)
    for item in suggested_industries:
        text = clean_text(item)
        if text:
            names.append(text)
    deduped = []
    for name in names:
        if name and name not in deduped:
            deduped.append(name)
    return " | ".join(deduped[:6])


def find_weight(asset_rows: list[dict[str, Any]], asset_type: str) -> str:
    for row in asset_rows:
        if row.get("assetType") == asset_type:
            return row.get("weight", "")
    return ""


def extract_date(text: str) -> str:
    match = re.search(r"(20\d{2})[-_/年.]?(\d{1,2})[-_/月.]?(\d{1,2})", text)
    if not match:
        return ""
    year, month, day = match.groups()
    return f"{year}/{int(month):02d}/{int(day):02d}"


def load_json_file(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8-sig"))


def save_report(path: Path, report: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
