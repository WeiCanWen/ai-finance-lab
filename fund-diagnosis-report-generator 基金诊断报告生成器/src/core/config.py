# -*- coding: utf-8 -*-
"""统一配置入口。

把原先散落在多处代码常量、os.environ 调用、fund_report_gui_config.json 里的
配置项收敛到一个地方, 作为单一真相源:

  优先级: 环境变量 > 项目根 .env 文件 > 本文件默认值

设计为轻量: 不引入 python-dotenv 依赖, 自己解析 .env(只取 KEY=VALUE 简单形式)。
各模块按需 from config import settings 读取, 旧有的 fund_report_gui_config.json
继续由后端 GUI 维护, 不破坏现有行为。
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

import paths

ROOT = paths.PROJECT_ROOT
ENV_FILE = ROOT / ".env"


def _load_dotenv(path: Path) -> dict[str, str]:
    """简易 .env 解析: 只支持 KEY=VALUE, 忽略注释和空行。"""
    result: dict[str, str] = {}
    if not path.exists():
        return result
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line or line.startswith("#") or "=" not in line:
                continue
            key, _, value = line.partition("=")
            key = key.strip()
            value = value.strip().strip('"').strip("'")
            if key:
                result[key] = value
    except Exception:
        pass
    return result


_DOTENV = _load_dotenv(ENV_FILE)


def _env(key: str, default: str = "") -> str:
    """取值优先级: 进程环境变量 > .env 文件 > 默认值。"""
    if key in os.environ:
        return os.environ[key]
    return _DOTENV.get(key, default)


@dataclass
class Settings:
    # ---- OpenAI 兼容文字接口 ----
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY"))
    openai_base_url: str = field(default_factory=lambda: _env("OPENAI_BASE_URL", "https://api.openai.com/v1"))
    openai_model: str = field(default_factory=lambda: _env("OPENAI_MODEL", "gpt-4.1-mini"))

    # ---- OpenAI 兼容图片接口(留空则共用文字接口) ----
    image_api_key: str = field(default_factory=lambda: _env("OPENAI_IMAGE_API_KEY"))
    image_base_url: str = field(default_factory=lambda: _env("OPENAI_IMAGE_BASE_URL"))
    image_model: str = field(default_factory=lambda: _env("OPENAI_IMAGE_MODEL", "gpt-image-1.5"))
    image_size: str = field(default_factory=lambda: _env("OPENAI_IMAGE_SIZE", "1536x1024"))

    # ---- FMDS ----
    fmds_token: str = field(default_factory=lambda: _env("FMDS_TOKEN"))
    fmds_base: str = field(default_factory=lambda: _env("FMDS_BASE", "https://fmds.ytfjr.com"))

    # ---- 截图浏览器(留空则自动探测) ----
    plan_image_browser: str = field(default_factory=lambda: _env("PLAN_IMAGE_BROWSER"))
    thorium_browser: str = field(default_factory=lambda: _env("THORIUM_BROWSER"))
    fmds_browser: str = field(default_factory=lambda: _env("FMDS_BROWSER"))


settings = Settings()


# ── 脱敏工具 ────────────────────────────────────────────────────────────


def mask_token(token: str | None, show_prefix: int = 4, show_suffix: int = 4) -> str:
    """Token 脱敏：前4后4明文，中间用 *** 代替。

    >>> mask_token("abcdef1234567890abcdef1234567890")
    'abcd***7890'
    >>> mask_token("")
    ''
    >>> mask_token(None)
    ''
    >>> mask_token("short")
    '***'  # 太短不展示任何明文
    """
    if not token:
        return ""
    s = str(token).strip()
    if len(s) <= show_prefix + show_suffix:
        return "***"
    return f"{s[:show_prefix]}***{s[-show_suffix:]}"


def mask_db_url(url: str | None) -> str:
    """数据库 URL 脱敏：隐藏密码部分。

    >>> mask_db_url("mysql+pymysql://user:secret@host:3306/db")
    'mysql+pymysql://user:***@host:3306/db'
    >>> mask_db_url("")
    ''
    >>> mask_db_url(None)
    ''
    >>> mask_db_url("sqlite:///:memory:")
    'sqlite:///:memory:'
    """
    if not url:
        return ""
    s = str(url).strip()
    # 匹配 scheme://user:password@host 模式
    import re
    pattern = r"(://[^:]+:)([^@]+)(@)"
    return re.sub(pattern, r"\1***\3", s)


def mask_api_key(key: str | None) -> str:
    """API Key 脱敏：与 mask_token 相同逻辑。"""
    return mask_token(key)


def write_env_example() -> Path:
    """在项目根生成 .env.example 模板, 方便新用户填写(不覆盖已有 .env)。"""
    example = ROOT / ".env.example"
    if example.exists():
        return example
    example.write_text(
        "# 复制本文件为 .env 并填写真实值。.env 不会被提交, 安全存放密钥。\n"
        "# 进程环境变量优先级高于本文件。\n\n"
        "# OpenAI 兼容文字接口\n"
        "OPENAI_API_KEY=\n"
        "OPENAI_BASE_URL=https://api.openai.com/v1\n"
        "OPENAI_MODEL=gpt-4.1-mini\n\n"
        "# OpenAI 兼容图片接口(留空则共用文字接口)\n"
        "OPENAI_IMAGE_API_KEY=\n"
        "OPENAI_IMAGE_BASE_URL=\n"
        "OPENAI_IMAGE_MODEL=gpt-image-1.5\n"
        "OPENAI_IMAGE_SIZE=1536x1024\n\n"
        "# FMDS 组合诊断\n"
        "FMDS_TOKEN=\n"
        "FMDS_BASE=https://fmds.ytfjr.com\n\n"
        "# 截图浏览器(留空则自动探测 playwright chromium / Edge / Chrome)\n"
        "PLAN_IMAGE_BROWSER=\n"
        "THORIUM_BROWSER=\n"
        "FMDS_BROWSER=\n",
        encoding="utf-8",
    )
    return example
