from __future__ import annotations

import importlib.util
import sys
import types
from dataclasses import dataclass
from pathlib import Path
from typing import Callable


import paths

ROOT = paths.PROJECT_ROOT
BACKEND_DIR = paths.BACKEND_DIR


def _install_customtkinter_stub() -> None:
    if "customtkinter" in sys.modules:
        return

    class Dummy:
        def __init__(self, *args, **kwargs):
            pass

        def __getattr__(self, name):
            return Dummy

        def __call__(self, *args, **kwargs):
            return Dummy()

    stub = types.ModuleType("customtkinter")
    for name in [
        "CTk",
        "CTkFrame",
        "CTkLabel",
        "CTkButton",
        "CTkEntry",
        "CTkTextbox",
        "CTkCheckBox",
        "CTkTabview",
        "CTkScrollableFrame",
        "CTkFont",
        "StringVar",
        "BooleanVar",
    ]:
        setattr(stub, name, Dummy)
    stub.set_appearance_mode = lambda *args, **kwargs: None
    stub.set_default_color_theme = lambda *args, **kwargs: None
    sys.modules["customtkinter"] = stub


def load_backend():
    _install_customtkinter_stub()
    paths.ensure_on_path(BACKEND_DIR)

    module_path = BACKEND_DIR / "fund_report_gui.py"
    spec = importlib.util.spec_from_file_location("fund_report_gui_backend", module_path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"无法加载后端模块：{module_path}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


@dataclass
class ParseResult:
    json_paths: list[Path]
    summary_path: Path


@dataclass
class AIOptions:
    """主程序传给后端的 AI 生成配置。

    所有字段都有默认值: 默认全 False / 空, 此时 parse_docx_folder_with_ai
    行为与原 parse_docx_folder 完全等价(不调任何 AI), 保证向后兼容零风险。
    主程序从 GUI 输入框读取真实值后传入, 后端 run_batch 即会真正调用 AI。
    """
    # ---- 文字 AI (OpenAI 兼容) ----
    api_key: str = ""
    base_url: str = ""
    model: str = ""
    temperature: float = 0.3
    # ---- 三个生成开关 ----
    generate_image_prompt: bool = False
    generate_script: bool = False
    generate_image_file: bool = False
    # ---- 图片 AI (留空则共用文字 AI) ----
    image_api_key: str = ""
    image_base_url: str = ""
    image_model: str = ""
    image_size: str = "1536x1024"
    # ---- 两个提示词模板 (必须含 {report_json} 占位符) ----
    image_prompt_template: str = ""
    script_prompt_template: str = ""

    @property
    def any_enabled(self) -> bool:
        """是否有任一 AI 生成开关打开。"""
        return self.generate_image_prompt or self.generate_script or self.generate_image_file


def _build_batch_options(backend, input_dir: Path, output_dir: Path, ai: AIOptions | None):
    """根据是否传入 AI 配置构造 BatchOptions。"""
    if ai is None:
        # 老路径: 全部关闭, 纯解析
        return backend.BatchOptions(
            input_dir=Path(input_dir),
            output_dir=Path(output_dir),
            api_key="",
            base_url="",
            model="",
            temperature=0.3,
            generate_image_prompt=False,
            generate_script=False,
            generate_image_file=False,
            image_api_key="",
            image_base_url="",
            image_model="",
            image_size="1536x1024",
            image_prompt_template="{report_json}",
            script_prompt_template="{report_json}",
        )
    # 新路径: 把主程序填的 AI 配置透传给后端
    return backend.BatchOptions(
        input_dir=Path(input_dir),
        output_dir=Path(output_dir),
        api_key=ai.api_key,
        base_url=ai.base_url,
        model=ai.model,
        temperature=ai.temperature,
        generate_image_prompt=ai.generate_image_prompt,
        generate_script=ai.generate_script,
        image_api_key=ai.image_api_key,
        image_base_url=ai.image_base_url,
        image_model=ai.image_model,
        image_size=ai.image_size,
        generate_image_file=ai.generate_image_file,
        image_prompt_template=ai.image_prompt_template or "{report_json}",
        script_prompt_template=ai.script_prompt_template or "{report_json}",
    )


def parse_docx_folder(
    input_dir: Path,
    output_dir: Path,
    log_func: Callable[[str], None] | None = None,
    progress_func: Callable[[int, int], None] | None = None,
    ai_options: AIOptions | None = None,
) -> ParseResult:
    """解析 docx 文件夹, 可选附带 AI 生成。

    - ai_options 为 None 或开关全 False: 纯解析, 行为与历史版本一致。
    - ai_options 传入且开关打开: 后端 run_batch 会真正调用 AI,
      生成的图片提示词/解说话术/图片写入每份报告 JSON 的 ai_outputs 字段。
    """
    backend = load_backend()
    log = log_func or (lambda message: None)
    progress = progress_func or (lambda current, total: None)

    options = _build_batch_options(backend, input_dir, output_dir, ai_options)
    if ai_options and ai_options.any_enabled:
        labels = []
        if ai_options.generate_image_prompt:
            labels.append("图片提示词")
        if ai_options.generate_script:
            labels.append("解说话术")
        if ai_options.generate_image_file:
            labels.append("图片文件")
        log(f"已启用 AI 生成: {', '.join(labels)}")

    results, summary_path = backend.run_batch(options, log, progress)
    json_paths = [
        Path(item["json_path"])
        for item in results
        if item.get("status") in ("ok", "ai_fallback") and item.get("json_path")
    ]
    if not json_paths:
        json_paths = sorted((Path(output_dir) / "json").glob("*.json"))
    return ParseResult(json_paths=json_paths, summary_path=Path(summary_path))


def download_fmds_report(
    token: str,
    fund_list: list[tuple[str, str]],
    output_dir: Path,
    log_func: Callable[[str], None] | None = None,
    full_word_report: bool = True,
) -> Path:
    backend = load_backend()
    log = log_func or (lambda message: None)
    try:
        result = backend.fmds_api_run(
            token,
            fund_list,
            Path(output_dir),
            log,
            full_word_report=full_word_report,
        )
    except Exception as exc:
        message = str(exc)
        if "Expecting value" in message:
            raise RuntimeError(
                "FMDS接口返回内容不是JSON。请先确认Token只填写纯值，不要带\"token\":；"
                "如果仍报错，通常是Token过期、接口临时无响应，或网页返回了登录/错误页面。"
            ) from exc
        raise
    # fmds_api_run 自动导出失败时返回 None(合法的"需手动导出"状态),
    # 不能 Path(None), 否则报莫名其妙的 TypeError。
    if not result:
        # 给手动导出兜底机会: 如果 output_dir 里已经出现了 docx,
        # 说明用户/网页在浏览器打开期间已手动完成下载, 直接用它。
        out_dir = Path(output_dir)
        docx_files = sorted(out_dir.glob("*.docx"), key=lambda p: p.stat().st_mtime, reverse=True)
        if docx_files:
            log(f"自动导出失败，但发现目录里已有 docx，使用最近的一份：{docx_files[0].name}")
            return docx_files[0]
        raise RuntimeError(
            "FMDS自动导出报告失败（浏览器未能自动完成下载）。"
            "诊断已成功提交，请用「2. 解析docx生成」流程，手动把导出的Word报告放到一个文件夹后处理。"
        )
    return Path(result)
