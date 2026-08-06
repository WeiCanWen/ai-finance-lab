from __future__ import annotations

import html
import json
import re
import shutil
from datetime import datetime
from pathlib import Path

import h5_adapter
import paths


ROOT = paths.PROJECT_ROOT
OUTPUTS_DIR = paths.OUTPUTS_DIR
HISTORY_PATH = OUTPUTS_DIR / "_history.json"
HISTORY_MAX = 20


def clean_text(value, default: str = "") -> str:
    text = str(value or "").strip()
    return re.sub(r"\s+", " ", text) if text else default


def safe_filename(value: str) -> str:
    return re.sub(r'[\\/:*?"<>|]+', "_", clean_text(value, "客户"))[:80]


def _plans():
    """方案模块只在明确要求生成方案时加载；Summary-only 不依赖旧版 frontend。"""
    import plan_adapter
    return plan_adapter


def esc(value) -> str:
    return html.escape(clean_text(value), quote=True)


def report_folder(report: dict, output_root: Path) -> Path:
    client = clean_text(report.get("client_id"), "客户")
    date = clean_text(report.get("report_date"), "")
    # 末尾带时分, 同一天多次生成不会堆 _2/_3 后缀。
    hm = datetime.now().strftime("%H%M")
    date_part = f"{date}_{hm}" if date else hm
    name = safe_filename(f"{client}_完整诊断报告_{date_part}")
    folder = Path(output_root) / name
    # 兜底: 同一分钟内重复才递增(极少见)。
    suffix = 2
    while folder.exists():
        folder = Path(output_root) / f"{name}_{suffix}"
        suffix += 1
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def load_history() -> list[dict]:
    """读取报告历史(最新的在前)。损坏时返回空列表, 不影响主流程。"""
    try:
        if HISTORY_PATH.exists():
            data = json.loads(HISTORY_PATH.read_text(encoding="utf-8"))
            if isinstance(data, list):
                return data
    except Exception:
        pass
    return []


def record_history(out_dir: Path, report: dict) -> None:
    """登记一条报告历史(去重 + 限长)。失败不抛错, 历史是辅助功能。"""
    try:
        client = clean_text(report.get("client_id"), "客户")
        date = clean_text(report.get("report_date"), "")
        entry = {
            "path": str(out_dir),
            "client": client,
            "report_date": date,
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        }
        history = load_history()
        # 去重: 同路径覆盖旧记录。
        history = [h for h in history if h.get("path") != entry["path"]]
        history.insert(0, entry)
        history = history[:HISTORY_MAX]
        HISTORY_PATH.parent.mkdir(parents=True, exist_ok=True)
        HISTORY_PATH.write_text(json.dumps(history, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        pass


def _export_ai_outputs(out_dir: Path, report: dict) -> None:
    """把 report["ai_outputs"] 里的 AI 产物落地到独立的 ai_outputs/ 文件夹。

    这是纯增量产物: 不改动 summary / plans / index.html, 现有报告形态零影响。
    只有当 AI 生成开关打开且后端 run_batch 写入了非空内容时才会有东西。
    失败只记忽略, 不影响主报告生成。
    """
    try:
        ai = report.get("ai_outputs") or {}
        image_prompt = clean_text(ai.get("image_prompt"))
        manager_script = clean_text(ai.get("manager_script"))
        image_path = ai.get("image_path")
        has_text = bool(image_prompt or manager_script)
        has_image = bool(image_path and Path(str(image_path)).exists())
        if not has_text and not has_image:
            return

        ai_dir = out_dir / "ai_outputs"
        ai_dir.mkdir(parents=True, exist_ok=True)

        if image_prompt:
            (ai_dir / "image_prompt.txt").write_text(image_prompt, encoding="utf-8")
        if manager_script:
            (ai_dir / "manager_script.txt").write_text(manager_script, encoding="utf-8")
        if has_image:
            src = Path(str(image_path))
            shutil.copy2(src, ai_dir / "summary_image.png")
    except Exception:
        pass


def build_complete_report(
    report_json_path: Path,
    output_root: Path | None = None,
    make_summary: bool = True,
    make_plans: bool = False,
    flat_output: bool = True,
) -> Path:
    """生成完整报告目录。

    flat_output=True(默认): 直接结果放报告根目录, 副产物进 _assets/:
      根目录: backend_report.json + (摘要图 summary.png) + (4张 plan_N.png)
      _assets/: summary 子树 / plans 的 html+plan_data / ai_outputs
      (flat 模式不生成 index.html 导航页, 因为根目录已是干净的直接结果)
    flat_output=False: 老的分层结构(summary/ plans/ index.html 全在根)。
    """
    report_json_path = Path(report_json_path)
    report = json.loads(report_json_path.read_text(encoding="utf-8"))
    output_root = Path(output_root or OUTPUTS_DIR)
    output_root.mkdir(parents=True, exist_ok=True)
    out_dir = report_folder(report, output_root)

    backend_report_path = out_dir / "backend_report.json"
    shutil.copy2(report_json_path, backend_report_path)

    if flat_output:
        _build_flat(out_dir, report, report_json_path, make_summary, make_plans)
    else:
        if make_summary:
            h5_adapter.generate_summary_from_report_dict(report, out_dir / "summary", report_json_path.name)
        if make_plans:
            _plans().generate_plans_into(report, out_dir / "plans")
        write_index(out_dir, report, make_summary=make_summary, make_plans=make_plans)
        _export_ai_outputs(out_dir, report)

    record_history(out_dir, report)
    return out_dir


def _build_flat(out_dir: Path, report: dict, report_json_path: Path,
                make_summary: bool, make_plans: bool) -> None:
    """flat 输出: 直接结果进根目录, 副产物进 _assets/, 再生成 index.html 预览页。"""
    assets_dir = out_dir / "_assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    # 摘要图: 子树写到 _assets/summary, 再把 summary.png 复制到根目录
    if make_summary:
        summary_subdir = assets_dir / "summary"
        h5_adapter.generate_summary_from_report_dict(report, summary_subdir, report_json_path.name)
        root_png = summary_subdir / "summary.png"
        if root_png.exists():
            shutil.copy2(root_png, out_dir / "summary.png")

    # 四方案图: png 直接写根目录, html/plan_data 写 _assets/plans
    if make_plans:
        _plans().generate_plans_into(report, assets_dir / "plans", png_output_dir=out_dir)

    # AI 产物: 进 _assets/ai_outputs
    _export_ai_outputs(assets_dir, report)

    # 生成 flat 模式的 index.html 预览页
    _write_flat_index(out_dir, report, make_summary=make_summary, make_plans=make_plans)


def _write_flat_index(out_dir: Path, report: dict,
                       make_summary: bool, make_plans: bool) -> Path:
    """flat 模式的 index.html: 链接根目录的直接产物, 不存在的文件不展示。

    与 write_index() 的区别:
    - 链接根目录 summary.png / plan_N.png 而非 summary/ plans/ 子目录
    - 检测 editable_report.html / editable_report.docx / FMDS网页完整版报告.docx 是否存在
    - 只展示实际存在的文件, 避免坏链接
    """
    client = clean_text(report.get("client_id"), "客户")
    date = clean_text(report.get("report_date"), "")

    # 动态构建链接列表: (label, href, exists)
    links: list[tuple[str, str, bool]] = []
    links.append(("backend_report.json", "backend_report.json", True))

    if make_summary and (out_dir / "summary.png").exists():
        links.append(("摘要图 summary.png", "summary.png", True))

    if make_plans:
        for i in range(1, 5):
            png = f"plan_{i}.png"
            if (out_dir / png).exists():
                title = _plans().PLAN_FOLDER_NAMES.get(i, f"方案{i}")
                links.append((f"{title} {png}", png, True))

    for label, href in [
        ("可编辑报告 HTML", "editable_report.html"),
        ("可编辑报告 docx", "editable_report.docx"),
        ("FMDS网页完整版报告.docx", "FMDS网页完整版报告.docx"),
    ]:
        if (out_dir / href).exists():
            links.append((label, href, True))

    # 构建链接 HTML
    link_items = "\n".join(
        f'    <li><a href="{html.escape(href)}" target="_blank">{html.escape(label)}</a></li>'
        for label, href, _ in links
    )

    # 摘要图展示
    summary_section = ""
    if make_summary and (out_dir / "summary.png").exists():
        summary_section = f'''
    <section class="section">
      <div class="section-head"><h2>基金组合诊断摘要</h2></div>
      <img class="summary-img" src="summary.png" alt="基金组合诊断摘要">
    </section>'''

    # 四方案图展示
    plans_section = ""
    if make_plans:
        cards = []
        for i in range(1, 5):
            png = f"plan_{i}.png"
            if (out_dir / png).exists():
                title = _plans().PLAN_FOLDER_NAMES.get(i, f"方案{i}")
                cards.append(f'''
        <article class="plan-card">
          <h3>{esc(title)}</h3>
          <img src="{png}" alt="{esc(title)}">
        </article>''')
        if cards:
            plans_section = f'''
    <section class="section">
      <div class="section-head"><h2>四套配置方案</h2></div>
      <div class="plan-grid">{chr(10).join(cards)}
      </div>
    </section>'''

    index = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(client)} 完整诊断报告</title>
  <style>
    body {{
      margin: 0;
      background: #eef2f7;
      color: #10233f;
      font-family: "Microsoft YaHei", Arial, sans-serif;
    }}
    .wrap {{
      max-width: 1280px;
      margin: 0 auto;
      padding: 24px;
    }}
    header {{
      padding: 22px 26px;
      background: #073b82;
      color: #fff;
      border-bottom: 5px solid #e7bd54;
    }}
    h1 {{
      margin: 0;
      font-size: 30px;
      line-height: 1.2;
      font-weight: 900;
    }}
    header p {{
      margin: 10px 0 0;
      font-size: 15px;
      font-weight: 800;
      opacity: .92;
    }}
    .section {{
      margin-top: 22px;
      background: #fff;
      border: 1px solid #d8e1ef;
      padding: 16px;
      box-shadow: 0 12px 34px rgba(16, 35, 63, .08);
    }}
    .section-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
    }}
    h2 {{
      margin: 0;
      font-size: 20px;
      font-weight: 900;
    }}
    a {{
      color: #1559ad;
      text-decoration: none;
      font-weight: 900;
      margin-left: 14px;
    }}
    .summary-img {{
      display: block;
      width: 100%;
      height: auto;
      border: 1px solid #e2e8f2;
      background: #fff;
    }}
    .plan-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
    }}
    .plan-card {{
      border: 1px solid #d8e1ef;
      padding: 12px;
      background: #fff;
    }}
    .plan-card h3 {{
      margin: 0 0 10px;
      font-size: 16px;
    }}
    .plan-card img {{
      display: block;
      width: 100%;
      height: auto;
      border: 1px solid #e2e8f2;
    }}
    .file-list {{
      margin-top: 18px;
      background: #fff;
      border: 1px solid #d8e1ef;
      padding: 16px;
      box-shadow: 0 12px 34px rgba(16, 35, 63, .08);
    }}
    .file-list h2 {{
      margin: 0 0 12px;
      font-size: 18px;
      font-weight: 900;
    }}
    .file-list ul {{
      list-style: none;
      padding: 0;
      margin: 0;
    }}
    .file-list li {{
      padding: 6px 0;
      border-bottom: 1px solid #eef2f7;
      font-size: 14px;
    }}
    .file-list li:last-child {{
      border-bottom: none;
    }}
    @media (max-width: 900px) {{
      .plan-grid {{ grid-template-columns: 1fr; }}
      .section-head {{ align-items: flex-start; flex-direction: column; }}
    }}
  </style>
</head>
<body>
  <main class="wrap">
    <header>
      <h1>{esc(client)} 基金诊断完整报告</h1>
      <p>诊断日期：{esc(date or "--")}</p>
    </header>
    {summary_section}
    {plans_section}
    <section class="file-list">
      <h2>报告文件清单</h2>
      <ul>
{link_items}
      </ul>
    </section>
  </main>
</body>
</html>
"""
    path = out_dir / "index.html"
    path.write_text(index, encoding="utf-8")
    return path


def write_index(out_dir: Path, report: dict, make_summary: bool, make_plans: bool) -> Path:
    client = clean_text(report.get("client_id"), "客户")
    date = clean_text(report.get("report_date"), "")
    summary_section = ""
    if make_summary:
        summary_section = """
        <section class="section">
          <div class="section-head">
            <h2>基金组合诊断摘要</h2>
            <p><a href="summary/summary.html" target="_blank">打开 HTML</a><a href="summary/summary.png" target="_blank">打开 PNG</a><a href="summary/summary_data.json" target="_blank">查看数据</a></p>
          </div>
          <img class="summary-img" src="summary/summary.png" alt="基金组合诊断摘要">
        </section>
        """

    plans_section = ""
    if make_plans:
        cards = []
        for plan_id, title in _plans().PLAN_FOLDER_NAMES.items():
            cards.append(
                f"""
                <article class="plan-card">
                  <h3>{esc(title)}</h3>
                  <img src="plans/png/plan_{plan_id}.png" alt="{esc(title)}">
                  <p><a href="plans/html/plan_{plan_id}.html" target="_blank">HTML</a><a href="plans/png/plan_{plan_id}.png" target="_blank">PNG</a><a href="plans/plan_data/plan_{plan_id}.json" target="_blank">数据</a></p>
                </article>
                """
            )
        plans_section = f"""
        <section class="section">
          <div class="section-head">
            <h2>四套配置方案</h2>
          </div>
          <div class="plan-grid">{''.join(cards)}</div>
        </section>
        """

    index = f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>{esc(client)} 完整诊断报告</title>
  <style>
    body {{
      margin: 0;
      background: #eef2f7;
      color: #10233f;
      font-family: "Microsoft YaHei", Arial, sans-serif;
    }}
    .wrap {{
      max-width: 1280px;
      margin: 0 auto;
      padding: 24px;
    }}
    header {{
      padding: 22px 26px;
      background: #073b82;
      color: #fff;
      border-bottom: 5px solid #e7bd54;
    }}
    h1 {{
      margin: 0;
      font-size: 30px;
      line-height: 1.2;
      font-weight: 900;
    }}
    header p {{
      margin: 10px 0 0;
      font-size: 15px;
      font-weight: 800;
      opacity: .92;
    }}
    .section {{
      margin-top: 22px;
      background: #fff;
      border: 1px solid #d8e1ef;
      padding: 16px;
      box-shadow: 0 12px 34px rgba(16, 35, 63, .08);
    }}
    .section-head {{
      display: flex;
      align-items: center;
      justify-content: space-between;
      gap: 12px;
      margin-bottom: 12px;
    }}
    h2 {{
      margin: 0;
      font-size: 20px;
      font-weight: 900;
    }}
    a {{
      color: #1559ad;
      text-decoration: none;
      font-weight: 900;
      margin-left: 14px;
    }}
    .summary-img {{
      display: block;
      width: 100%;
      height: auto;
      border: 1px solid #e2e8f2;
      background: #fff;
    }}
    .plan-grid {{
      display: grid;
      grid-template-columns: repeat(2, minmax(0, 1fr));
      gap: 16px;
    }}
    .plan-card {{
      border: 1px solid #d8e1ef;
      padding: 12px;
      background: #fff;
    }}
    .plan-card h3 {{
      margin: 0 0 10px;
      font-size: 16px;
    }}
    .plan-card img {{
      display: block;
      width: 100%;
      height: auto;
      border: 1px solid #e2e8f2;
    }}
    .plan-card p {{
      margin: 10px 0 0;
      font-size: 13px;
    }}
    .meta-links {{
      margin-top: 18px;
      color: #53627a;
      font-size: 13px;
      font-weight: 800;
    }}
    @media (max-width: 900px) {{
      .plan-grid {{ grid-template-columns: 1fr; }}
      .section-head {{ align-items: flex-start; flex-direction: column; }}
    }}
  </style>
</head>
<body>
  <main class="wrap">
    <header>
      <h1>{esc(client)} 基金诊断完整报告</h1>
      <p>诊断日期：{esc(date or "--")}　输出内容：{esc("摘要图 + 四方案图" if make_summary and make_plans else "摘要图" if make_summary else "四方案图")}</p>
    </header>
    {summary_section}
    {plans_section}
    <p class="meta-links">源数据：<a href="backend_report.json" target="_blank">backend_report.json</a></p>
  </main>
</body>
</html>
"""
    path = out_dir / "index.html"
    path.write_text(index, encoding="utf-8")
    return path
