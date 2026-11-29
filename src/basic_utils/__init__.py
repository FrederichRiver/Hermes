"""Shared application support for HTTP, logging, and market data parsing."""

# 导入模块运行所需的依赖与公共类型。
from . import http_client, logging, parser
from .http_client import SimpleHttpClient
from .logging import configure_logging, get_logger
from .parser import (
    extract_codes_from_text,
    normalize_code,
    parse_sse_html,
    parse_sse_json,
    parse_sse_stock_info_json,
    parse_szse_html,
    parse_szse_json,
)

# 模块级状态初始化：集中声明配置、常量或缓存。
__all__ = [
    "SimpleHttpClient",
    "configure_logging",
    "extract_codes_from_text",
    "get_logger",
    "http_client",
    "logging",
    "normalize_code",
    "parse_sse_html",
    "parse_sse_json",
    "parse_sse_stock_info_json",
    "parse_szse_html",
    "parse_szse_json",
    "parser",
]
