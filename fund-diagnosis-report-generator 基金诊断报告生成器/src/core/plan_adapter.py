from __future__ import annotations

import copy
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import paths

ROOT = paths.PROJECT_ROOT
FRONTEND_DIR = paths.FRONTEND_DIR
OUTPUTS_DIR = paths.OUTPUTS_DIR

paths.ensure_on_path(FRONTEND_DIR)

import renderer  # noqa: E402


PLAN_FOLDER_NAMES = {
    1: "方案一_均衡量化修复型",
    2: "方案二_稳健修复型",
    3: "方案三_激进修复型",
    4: "方案四_指数增强型",
}


def clean_text(value, default: str = "") -> str:
    text = str(value or "").strip()
    if not text:
        return default
    return re.sub(r"\s+", " ", text)


def safe_filename(value: str) -> str:
    name = clean_text(value, "客户")
    return re.sub(r'[\\/:*?"<>|]+', "_", name)[:80]


def pct(value, default: str = "") -> str:
    text = clean_text(value)
    if not text:
        return default
    if "%" in text:
        return text
    match = re.search(r"-?\d+(?:\.\d+)?", text)
    if match:
        return f"{match.group(0)}%"
    return text


def fund_name_code(item: dict, prefer_replacement: bool = False) -> tuple[str, str]:
    if prefer_replacement:
        name = item.get("replacement_fund_name") or item.get("fund_name") or item.get("name")
        code = item.get("replacement_fund_code") or item.get("fund_code") or item.get("code")
    else:
        name = item.get("fund_name") or item.get("name") or item.get("replacement_fund_name")
        code = item.get("fund_code") or item.get("code") or item.get("replacement_fund_code")
    return clean_text(name, "待补充基金"), clean_text(code, "------")


def role_from_item(item: dict, fallback: str) -> str:
    return clean_text(
        item.get("theme")
        or item.get("reason")
        or item.get("fund_style")
        or item.get("investment_style")
        or item.get("asset_type"),
        fallback,
    )


def products_from_backend(report: dict, base_products: list[dict], plan_id: int) -> list[dict]:
    rows: list[dict] = []

    # 0. 模板里被"锁定"的产品优先保留(用户在编辑器勾了🔒, 不希望被诊断数据覆盖)。
    locked_codes = set()
    for item in base_products:
        if item.get("locked"):
            kept = copy.deepcopy(item)
            kept.pop("locked", None)
            rows.append(kept)
            locked_codes.add(clean_text(kept.get("code")))

    def not_locked(item) -> bool:
        # 跳过与已锁定产品同代码的候选, 避免重复。
        return clean_text(fund_name_code(item)[1]) not in locked_codes

    # 1. 优先使用后端增配推荐，这最接近前端方案表的"5只基金"。
    for item in (report.get("add_recommendations", []) or []):
        if not not_locked(item):
            continue
        name, code = fund_name_code(item)
        rows.append(
            {
                "name": name,
                "code": code,
                "role": role_from_item(item, "增配方向"),
                "weight": clean_text(item.get("weight") or item.get("purchase_amount_raw"), "20%"),
            }
        )

    # 2. 如果不足5只，用建议替换后的基金补足。
    for item in (report.get("switch_candidates", []) or []):
        if not not_locked(item):
            continue
        name, code = fund_name_code(item, prefer_replacement=True)
        rows.append(
            {
                "name": name,
                "code": code,
                "role": role_from_item(item, "替换低效持仓"),
                "weight": "20%",
            }
        )

    # 3. 再用优秀/良好基金补足，保留后端认可的持仓。
    for item in (report.get("good_funds", []) or []):
        if not not_locked(item):
            continue
        name, code = fund_name_code(item)
        rows.append(
            {
                "name": name,
                "code": code,
                "role": role_from_item(item, "保留优质持仓"),
                "weight": "20%",
            }
        )

    # 4. 最后用前端模板原始(未锁定)基金补足，不破坏五行结构。
    for item in base_products:
        if item.get("locked"):
            continue
        rows.append(copy.deepcopy(item))

    deduped: list[dict] = []
    seen = set()
    for item in rows:
        key = (clean_text(item.get("name")), clean_text(item.get("code")))
        if key in seen:
            continue
        seen.add(key)
        deduped.append(item)
        if len(deduped) == 5:
            break

    for index, item in enumerate(deduped, start=1):
        item["index"] = str(index)
        item["weight"] = clean_text(item.get("weight"), "20%")
    return deduped


def metric_values(report: dict, base_data: dict) -> list[dict]:
    metrics = report.get("metrics", {}) or {}
    base_metrics = base_data.get("metrics", [])
    base_one = base_metrics[0].get("value", "") if len(base_metrics) > 0 else ""
    base_drawdown = base_metrics[1].get("value", "") if len(base_metrics) > 1 else ""

    one_year = pct(metrics.get("one_year_return") or metrics.get("one_year_annualized_return"), base_one)
    drawdown = pct(metrics.get("max_drawdown"), base_drawdown)

    return [
        {
            "icon_type": "calendar",
            "label": "近1年加权收益率参考",
            "value": one_year,
            "tone": "warm",
        },
        {
            "icon_type": "shield",
            "label": "组合回撤压力参考",
            "value": drawdown,
            "tone": "safe",
        },
    ]


def communication_from_report(report: dict, base_text: str) -> str:
    summary = clean_text(report.get("local_summary"))
    if not summary:
        return base_text
    return summary[:92]


def build_plan_data(report: dict, plan_id: int) -> dict:
    data = copy.deepcopy(renderer.load_plan_data(plan_id))
    # 兜底用当天日期, 不再写死已过期的固定日期。
    today = datetime.now().strftime("%Y/%m/%d")
    report_date = clean_text(report.get("report_date"), today)

    data["products"] = products_from_backend(report, data.get("products", []), plan_id)
    data["metrics"] = metric_values(report, data)
    data["metric_source"] = f"（数据来源：FMDS组合诊断报告，诊断日期：{report_date}）"
    data["communication"] = communication_from_report(report, data.get("communication", ""))

    return data


def output_folder_for_report(report: dict, output_root: Path) -> Path:
    client = clean_text(report.get("client_id"), "客户")
    date = clean_text(report.get("report_date"), "")
    # 末尾带时分, 同一天多次生成不会堆 _2/_3 后缀。
    hm = datetime.now().strftime("%H%M")
    date_part = f"{date}_{hm}" if date else hm
    folder_name = safe_filename(f"{client}_四方案图_{date_part}")
    folder = Path(output_root) / folder_name
    suffix = 2
    while folder.exists():
        folder = Path(output_root) / f"{folder_name}_{suffix}"
        suffix += 1
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def generate_from_report_dict(report: dict, output_root: Path | None = None) -> Path:
    output_root = Path(output_root or OUTPUTS_DIR)
    output_root.mkdir(parents=True, exist_ok=True)
    output_dir = output_folder_for_report(report, output_root)

    plan_data_dir = output_dir / "plan_data"
    html_dir = output_dir / "html"
    image_dir = output_dir / "png"
    plan_data_dir.mkdir(parents=True, exist_ok=True)
    html_dir.mkdir(parents=True, exist_ok=True)
    image_dir.mkdir(parents=True, exist_ok=True)

    (output_dir / "backend_report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    for plan_id in renderer.plan_ids():
        data = build_plan_data(report, plan_id)
        data_path = plan_data_dir / f"plan_{plan_id}.json"
        html_path = html_dir / f"plan_{plan_id}.html"
        png_path = image_dir / f"plan_{plan_id}.png"
        data_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        renderer.render_plan_html(plan_id, data=data, output_path=html_path)
        renderer.export_png(html_path, png_path, data=data)

    write_index(output_dir)
    return output_dir


def generate_plans_into(report: dict, output_dir: Path, png_output_dir: Path | None = None) -> Path:
    """生成四方案 HTML + JSON + PNG。

    output_dir: 副产物(plan_data/html)写入目录。
    png_output_dir: 4 张 png 写入目录; 为 None 时写到 output_dir/png(老行为)。
    显式传 png_output_dir 可让 4 张图直接落到报告根目录, 而 html/plan_data 留在副产物目录。
    """
    output_dir = Path(output_dir)
    plan_data_dir = output_dir / "plan_data"
    html_dir = output_dir / "html"
    image_dir = Path(png_output_dir) if png_output_dir is not None else output_dir / "png"
    plan_data_dir.mkdir(parents=True, exist_ok=True)
    html_dir.mkdir(parents=True, exist_ok=True)
    image_dir.mkdir(parents=True, exist_ok=True)

    # 1. 先生成全部 HTML 和数据(纯文件 IO, 很快)。
    plan_jobs = []  # (plan_id, html_path, png_path, data)
    for plan_id in renderer.plan_ids():
        data = build_plan_data(report, plan_id)
        data_path = plan_data_dir / f"plan_{plan_id}.json"
        html_path = html_dir / f"plan_{plan_id}.html"
        png_path = image_dir / f"plan_{plan_id}.png"
        data_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        renderer.render_plan_html(plan_id, data=data, output_path=html_path)
        plan_jobs.append((plan_id, html_path, png_path, data))

    # 2. 四张图作为一批一次性截图(共享 playwright browser, 省掉反复启停)。
    shot = _load_shot_module()
    if shot is not None:
        jobs = [
            shot.ShotJob(
                html_path=html_path,
                output_path=png_path,
                width=renderer.CANVAS_WIDTH,
                height=renderer.CANVAS_HEIGHT,
            )
            for _, html_path, png_path, _ in plan_jobs
        ]
        results = shot.render_html_to_png_batch(jobs)
        # 截图失败的单张, 回退到 renderer.export_png(含 PIL 兜底), 保证总能出图。
        for (_plan_id, html_path, png_path, data), result in zip(plan_jobs, results):
            if not result.ok:
                renderer.export_png(html_path, png_path, data=data)
    else:
        # 没有统一工具时, 回退到逐张渲染。
        for _plan_id, html_path, png_path, data in plan_jobs:
            renderer.export_png(html_path, png_path, data=data)

    return output_dir


def _load_shot_module():
    import importlib

    paths.ensure_project_root()
    try:
        return importlib.import_module("_browser_shot")
    except Exception:
        return None


def generate_from_report_json(report_json_path: Path, output_root: Path | None = None) -> Path:
    report_json_path = Path(report_json_path)
    report = json.loads(report_json_path.read_text(encoding="utf-8"))
    output_dir = generate_from_report_dict(report, output_root)
    shutil.copy2(report_json_path, output_dir / "source_backend_report.json")
    return output_dir


def write_index(output_dir: Path) -> Path:
    rows = []
    for plan_id in renderer.plan_ids():
        title = PLAN_FOLDER_NAMES[plan_id]
        rows.append(
            f"""
            <article class="card">
              <h2>{title}</h2>
              <img src="png/plan_{plan_id}.png" alt="{title}">
              <p>
                <a href="html/plan_{plan_id}.html" target="_blank">打开 HTML</a>
                <a href="png/plan_{plan_id}.png" target="_blank">打开 PNG</a>
                <a href="plan_data/plan_{plan_id}.json" target="_blank">查看填充数据</a>
              </p>
            </article>
            """
        )
    html = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>四方案生成结果</title>
  <style>
    body {{
      margin: 0;
      padding: 24px;
      background: #eef2f7;
      color: #10233f;
      font-family: "Microsoft YaHei", Arial, sans-serif;
    }}
    .wrap {{
      max-width: 1180px;
      margin: 0 auto;
    }}
    h1 {{
      margin: 0 0 18px;
      font-size: 26px;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 18px;
    }}
    .card {{
      background: #fff;
      border: 1px solid #d8e1ef;
      padding: 14px;
      box-shadow: 0 12px 36px rgba(16, 35, 63, .08);
    }}
    .card h2 {{
      margin: 0 0 10px;
      font-size: 16px;
    }}
    .card img {{
      display: block;
      width: 100%;
      height: auto;
      border: 1px solid #e1e7f0;
      background: #fff;
    }}
    .card p {{
      display: flex;
      gap: 12px;
      margin: 10px 0 0;
      font-size: 13px;
      font-weight: 800;
    }}
    a {{
      color: #1559ad;
      text-decoration: none;
    }}
    @media (max-width: 900px) {{
      .grid {{ grid-template-columns: 1fr; }}
    }}
  </style>
</head>
<body>
  <main class="wrap">
    <h1>四方案生成结果</h1>
    <section class="grid">
      {''.join(rows)}
    </section>
  </main>
</body>
</html>
"""
    path = output_dir / "index.html"
    path.write_text(html, encoding="utf-8")
    return path
