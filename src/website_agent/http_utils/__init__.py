"""Shared HTTP utilities for the Hermes WebsiteAgent."""

# 导入模块运行所需的依赖与公共类型。
from .client import HttpClient, HttpFatalError, HttpRetryableError
from .parser import DataEngineError, HtmlParser
from .robots import RobotsChecker
from .user_agent import (
    BSE_USER_AGENT,
    DATA_AGENT_USER_AGENT,
    DEFAULT_USER_AGENT,
    DEFAULT_USER_AGENTS,
    MARKET_PRICE_USER_AGENT,
    SSE_USER_AGENT,
    STOCK_DATA_USER_AGENT,
    STOCK_INDEX_USER_AGENT,
    SZSE_USER_AGENT,
)

# 模块级状态初始化：集中声明配置、常量或缓存。
__all__ = [
    "BSE_USER_AGENT",
    "DATA_AGENT_USER_AGENT",
    "DEFAULT_USER_AGENT",
    "DEFAULT_USER_AGENTS",
    "HttpClient",
    "HttpFatalError",
    "HttpRetryableError",
    "DataEngineError",
    "HtmlParser",
    "MARKET_PRICE_USER_AGENT",
    "RobotsChecker",
    "SSE_USER_AGENT",
    "STOCK_DATA_USER_AGENT",
    "STOCK_INDEX_USER_AGENT",
    "SZSE_USER_AGENT",
]
