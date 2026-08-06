from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import paths

ROOT = paths.PROJECT_ROOT
H5_DIR = paths.H5_REPORT_DIR
H5_BACKEND_DIR = paths.H5_BACKEND_DIR
H5_FRONTEND_DIR = paths.H5_FRONTEND_DIR
SUMMARY_WIDTH = 1080
SUMMARY_MIN_HEIGHT = 1920

paths.ensure_on_path(H5_BACKEND_DIR)

from normalizer import make_report_id, normalize_from_source  # noqa: E402
from summary_fund_detail_enricher import enrich_report_fund_details  # noqa: E402
from summary_nav_enricher import enrich_report_fund_nav  # noqa: E402


def find_browser() -> str | None:
    shot = _load_shot_module()
    if shot is not None:
        return shot.find_browser_exe()
    candidates = [
        os.environ.get("PLAN_IMAGE_BROWSER"),
        os.environ.get("THORIUM_BROWSER"),
        shutil.which("thorium"),
        shutil.which("thorium.exe"),
        shutil.which("msedge"),
        shutil.which("msedge.exe"),
        shutil.which("chrome"),
        shutil.which("chrome.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return str(candidate)
    return None


def normalize_report(source_report: dict, source_name: str = "backend_report.json") -> dict:
    source_report = enrich_report_fund_details(source_report)
    source_report = enrich_report_fund_nav(source_report)
    payload = json.dumps(source_report, ensure_ascii=False, sort_keys=True)
    report_id = make_report_id(source_name, payload)
    return normalize_from_source(source_report, report_id, "backend_json", source_name)


def build_summary_html(report: dict, output_dir: Path) -> Path:
    output_dir.mkdir(parents=True, exist_ok=True)
    assets_dir = output_dir / "assets"
    assets_dir.mkdir(parents=True, exist_ok=True)

    shutil.copy2(H5_FRONTEND_DIR / "styles.css", assets_dir / "styles.css")
    shutil.copy2(H5_FRONTEND_DIR / "elderly-mobile.css", assets_dir / "elderly-mobile.css")
    shutil.copy2(H5_FRONTEND_DIR / "app.js", assets_dir / "app.js")

    template = (H5_FRONTEND_DIR / "index.html").read_text(encoding="utf-8")
    template = template.replace('href="/styles.css"', 'href="assets/styles.css"')
    template = template.replace('href="/elderly-mobile.css"', 'href="assets/elderly-mobile.css"')
    template = template.replace('src="/app.js"', 'src="assets/app.js"')
    static_script = (
        "<script>\n"
        f"window.STATIC_REPORT = {json.dumps(report, ensure_ascii=False)};\n"
        "</script>\n"
    )
    template = template.replace('<script src="assets/app.js"></script>', static_script + '<script src="assets/app.js"></script>')

    html_path = output_dir / "summary.html"
    html_path.write_text(template, encoding="utf-8")
    return html_path


def summary_height(report: dict) -> int:
    actions = report.get("fundActions") or []
    visible_count = len(actions)
    extra_waffle_rows = max(0, (len(actions) + 14) // 15 - 1)
    return 990 + visible_count * 190 + extra_waffle_rows * 40


def export_summary_png(html_path: Path, output_path: Path, height: int = SUMMARY_MIN_HEIGHT) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    shot = _load_shot_module()
    url = html_path.resolve().as_uri() + "?export=1"
    force_local_renderer = os.environ.get("FUND_FORCE_PIL") == "1"

    # 1) 优先用统一截图工具(Playwright API 优先, 命令行回退, 全程兼容中文路径)。
    if not force_local_renderer and shot is not None and shot.render_html_to_png(html_path, output_path, SUMMARY_WIDTH, height):
        shot.crop_if_needed(output_path, SUMMARY_WIDTH, height)
        return output_path

    # 2) 回退到旧的浏览器可执行文件命令行(支持 Thorium / Edge / Chrome)。
    browser = None if force_local_renderer else find_browser()
    if browser:
        profile_dir = Path(tempfile.mkdtemp(prefix="fund_h5_browser_"))
        temp_png = Path(tempfile.mkdtemp(prefix="fund_h5_png_")) / "summary.png"
        browser_height = height + 133 if "thorium" in Path(browser).name.lower() else height
        command = [
            browser,
            "--headless=new",
            "--disable-gpu",
            "--hide-scrollbars",
            "--allow-file-access-from-files",
            "--force-device-scale-factor=1",
            f"--user-data-dir={profile_dir}",
            f"--window-size={SUMMARY_WIDTH},{browser_height}",
            f"--screenshot={temp_png}",
            url,
        ]
        try:
            result = subprocess.run(command, capture_output=True, text=True, timeout=60)
            if result.returncode == 0 and temp_png.exists() and temp_png.stat().st_size > 0:
                from PIL import Image
                with Image.open(temp_png) as image:
                    if image.size != (SUMMARY_WIDTH, height):
                        image.crop((0, 0, SUMMARY_WIDTH, height)).save(output_path)
                    else:
                        image.save(output_path)
                return output_path
        finally:
            shutil.rmtree(profile_dir, ignore_errors=True)
            shutil.rmtree(temp_png.parent, ignore_errors=True)

    # 3) 最终回退：直接用 Pillow 按同一份标准化数据绘制 PNG。
    # 企业电脑可能通过策略禁止浏览器 headless 子进程；这不应阻断报告生成。
    try:
        summary_data_path = html_path.parent / "summary_data.json"
        summary_data = json.loads(summary_data_path.read_text(encoding="utf-8"))
        from summary_pil_renderer import render_summary_png
        return render_summary_png(summary_data, output_path, SUMMARY_WIDTH, height)
    except Exception as exc:
        raise RuntimeError(f"摘要图本地渲染失败：{exc}") from exc


def _load_shot_module():
    import importlib

    paths.ensure_project_root()
    try:
        return importlib.import_module("_browser_shot")
    except Exception:
        return None


def generate_summary_from_report_dict(report: dict, output_dir: Path, source_name: str = "backend_report.json") -> Path:
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    summary_data = normalize_report(report, source_name)
    (output_dir / "summary_data.json").write_text(
        json.dumps(summary_data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    html_path = build_summary_html(summary_data, output_dir)
    export_summary_png(html_path, output_dir / "summary.png", summary_height(summary_data))
    return output_dir


def generate_summary_from_report_json(report_json_path: Path, output_dir: Path) -> Path:
    report_json_path = Path(report_json_path)
    report = json.loads(report_json_path.read_text(encoding="utf-8"))
    return generate_summary_from_report_dict(report, output_dir, report_json_path.name)
