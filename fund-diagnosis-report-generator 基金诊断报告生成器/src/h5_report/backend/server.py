from __future__ import annotations

import argparse
import cgi
import json
import mimetypes
import os
import shutil
import subprocess
import tempfile
import sys
import traceback
from http import HTTPStatus
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from ai_parser import ai_docx_to_source
from docx_parser import extract_docx, heuristic_docx_to_source
from normalizer import load_json_file, make_report_id, normalize_from_source, save_report


ROOT = Path(__file__).resolve().parents[1]
FRONTEND_DIR = ROOT / "frontend"
DATA_DIR = ROOT / "data"
UPLOAD_DIR = DATA_DIR / "uploads"
REPORT_DIR = DATA_DIR / "reports"
EXPORT_DIR = ROOT / "exports"
EXPORT_SCRIPT = ROOT / "scripts" / "export_report.js"


class AppHandler(SimpleHTTPRequestHandler):
    server_version = "FundDiagnosisH5/0.1"

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/health":
            self.send_json({"ok": True})
            return
        if parsed.path.startswith("/api/report/"):
            report_id = parsed.path.rsplit("/", 1)[-1]
            self.send_report(report_id)
            return
        if parsed.path.startswith("/exports/"):
            self.send_file(EXPORT_DIR / parsed.path.removeprefix("/exports/"))
            return
        self.serve_frontend(parsed.path)

    def do_POST(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path == "/api/upload":
            self.handle_upload()
            return
        if parsed.path.startswith("/api/report/") and parsed.path.endswith("/export"):
            report_id = parsed.path.split("/")[-2]
            self.handle_export(report_id)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def do_PUT(self) -> None:
        parsed = urlparse(self.path)
        if parsed.path.startswith("/api/report/"):
            report_id = parsed.path.rsplit("/", 1)[-1]
            length = int(self.headers.get("Content-Length", "0"))
            try:
                report = json.loads(self.rfile.read(length).decode("utf-8"))
                report["id"] = report_id
                save_report(REPORT_DIR / f"{report_id}.json", report)
                self.send_json({"ok": True, "report": report})
            except Exception as exc:
                self.send_json({"ok": False, "error": str(exc)}, status=400)
            return
        self.send_error(HTTPStatus.NOT_FOUND, "Not found")

    def handle_upload(self) -> None:
        try:
            form = cgi.FieldStorage(fp=self.rfile, headers=self.headers, environ={"REQUEST_METHOD": "POST"})
            file_item = form["file"] if "file" in form else None
            if file_item is None or not getattr(file_item, "filename", ""):
                self.send_json({"ok": False, "error": "请选择 JSON 或 DOCX 文件。"}, status=400)
                return
            original_name = Path(file_item.filename).name
            content = file_item.file.read()
            report_id = make_report_id(original_name, content)
            UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
            upload_path = UPLOAD_DIR / f"{report_id}_{original_name}"
            upload_path.write_bytes(content)
            report = parse_upload(upload_path, report_id, original_name)
            save_report(REPORT_DIR / f"{report_id}.json", report)
            self.send_json({"ok": True, "reportId": report_id, "report": report})
        except Exception:
            self.send_json({"ok": False, "error": traceback.format_exc()}, status=500)

    def send_report(self, report_id: str) -> None:
        path = REPORT_DIR / f"{report_id}.json"
        if not path.exists():
            self.send_json({"ok": False, "error": "报告不存在。"}, status=404)
            return
        self.send_json({"ok": True, "report": json.loads(path.read_text(encoding="utf-8"))})

    def handle_export(self, report_id: str) -> None:
        path = REPORT_DIR / f"{report_id}.json"
        if not path.exists():
            self.send_json({"ok": False, "error": "报告不存在。"}, status=404)
            return
        EXPORT_DIR.mkdir(parents=True, exist_ok=True)
        output = EXPORT_DIR / f"{report_id}.png"
        port = self.server.server_port
        try:
            report = json.loads(path.read_text(encoding="utf-8"))
            export_with_browser(
                f"http://127.0.0.1:{port}/?report={report_id}&export=1",
                output,
                summary_height(report),
            )
            self.send_json({"ok": True, "url": f"/exports/{output.name}", "path": str(output)})
        except Exception as exc:
            self.send_json({"ok": False, "error": str(exc)}, status=500)

    def serve_frontend(self, request_path: str) -> None:
        relative = "index.html" if request_path in {"", "/"} else request_path.lstrip("/")
        path = FRONTEND_DIR / relative
        if not path.exists() or not path.is_file():
            path = FRONTEND_DIR / "index.html"
        self.send_file(path)

    def send_file(self, path: Path) -> None:
        if not path.exists() or not path.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return
        content_type = mimetypes.guess_type(str(path))[0] or "application/octet-stream"
        data = path.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, payload: dict, status: int = 200) -> None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)

    def log_message(self, format: str, *args) -> None:
        print("%s - %s" % (self.address_string(), format % args))


def parse_upload(path: Path, report_id: str, original_name: str) -> dict:
    suffix = path.suffix.lower()
    if suffix == ".json":
        source = load_json_file(path)
        return normalize_from_source(source, report_id, "json", original_name)
    if suffix == ".docx":
        extracted = extract_docx(path)
        source = ai_docx_to_source(extracted) or heuristic_docx_to_source(extracted)
        return normalize_from_source(source, report_id, "docx", original_name)
    raise ValueError("仅支持 .json 或 .docx 文件。")


def summary_height(report: dict) -> int:
    actions = report.get("fundActions") or []
    visible_count = len(actions)
    extra_waffle_rows = max(0, (len(actions) + 14) // 15 - 1)
    return 990 + visible_count * 190 + extra_waffle_rows * 40


def export_with_browser(url: str, output: Path, image_height: int = 990) -> None:
    browser = find_browser()
    if not browser:
        raise RuntimeError("找不到可用于截图的浏览器，请安装 Edge/Chrome/Thorium，或设置 PLAN_IMAGE_BROWSER 指向浏览器 exe。")
    output.parent.mkdir(parents=True, exist_ok=True)
    profile_dir = Path(tempfile.mkdtemp(prefix="fund_diagnosis_browser_"))
    raw_output = output
    browser_height = image_height
    if "thorium" in Path(browser).name.lower():
        browser_height = image_height + 133
        raw_output = output.with_name(output.stem + "_raw.png")
    command = [
        browser,
        "--headless=new",
        "--disable-gpu",
        "--hide-scrollbars",
        "--allow-file-access-from-files",
        "--force-device-scale-factor=1",
        f"--user-data-dir={profile_dir}",
        "--window-size=1080,%d" % browser_height,
        f"--screenshot={raw_output}",
        url,
    ]
    try:
        result = subprocess.run(command, cwd=str(ROOT), capture_output=True, text=True, timeout=60)
        if result.returncode != 0:
            raise RuntimeError(result.stderr or result.stdout or "浏览器截图失败。")
        if raw_output != output:
            try:
                from PIL import Image

                with Image.open(raw_output) as image:
                    image.crop((0, 0, 1080, image_height)).save(output)
                raw_output.unlink(missing_ok=True)
            except Exception:
                shutil.move(str(raw_output), str(output))
        if not output.exists():
            raise RuntimeError("浏览器截图未生成文件。")
    finally:
        shutil.rmtree(profile_dir, ignore_errors=True)


def find_browser() -> str | None:
    env_browser = os.environ.get("PLAN_IMAGE_BROWSER")
    if env_browser and Path(env_browser).exists():
        return env_browser
    local = os.environ.get("LOCALAPPDATA")
    thorium_paths = [
        os.path.join(local, "Thorium", "Application", "thorium.exe") if local else "",
        os.path.join(str(Path.home()), "AppData", "Local", "Thorium", "Application", "thorium.exe"),
    ]
    candidates = [
        os.environ.get("THORIUM_BROWSER"),
    ] + [p for p in thorium_paths if p] + [
        shutil.which("msedge"),
        shutil.which("msedge.exe"),
        shutil.which("chrome"),
        shutil.which("chrome.exe"),
        shutil.which("thorium"),
        shutil.which("thorium.exe"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    edge_webview_roots = [
        Path(r"C:\Program Files (x86)\Microsoft\EdgeWebView\Application"),
        Path(r"C:\Program Files\Microsoft\EdgeWebView\Application"),
    ]
    for root in edge_webview_roots:
        if root.exists():
            candidates.extend(str(path) for path in sorted(root.glob(r"*\msedge.exe"), reverse=True))
    for candidate in candidates:
        if candidate and Path(candidate).exists():
            return str(candidate)
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=8765)
    args = parser.parse_args()
    for directory in [UPLOAD_DIR, REPORT_DIR, EXPORT_DIR]:
        directory.mkdir(parents=True, exist_ok=True)
    os.chdir(str(ROOT))
    server = ThreadingHTTPServer(("127.0.0.1", args.port), AppHandler)
    print(f"Fund diagnosis H5 server: http://127.0.0.1:{args.port}/")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopping server.")
        server.server_close()
        sys.exit(0)


if __name__ == "__main__":
    main()
