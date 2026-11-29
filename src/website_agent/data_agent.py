"""data_agent 模块：实现 data_agent 相关的业务功能、数据处理与公共接口。"""
# DataAgent 数据Agent基础实现
import os
from typing import List


class DataAgent:
    """DataAgent 类：封装相关状态、行为及生命周期。"""
    def fetch_data(self, source: str, params: dict):
        """从指定数据源抓取数据"""
        pass

    def clean_data(self, raw_data):
        """数据清洗、标准化"""
        pass

    def publish_event(self, event_type: str, data: dict):
        """发布数据事件，驱动其他Agent"""
        pass


# Module-level synchronous scraper functions for scheduler to call
from website_agent.http_utils.client import HttpClient
from website_agent.http_utils.user_agent import DATA_AGENT_USER_AGENT
from basic_utils.logging import get_logger
from basic_utils.parser import (
    extract_codes_from_text,
    parse_sse_html,
    parse_szse_html,
    parse_sse_json,
    parse_szse_json,
)

# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)
# default http client for site scrapers
_client = HttpClient(
    base_headers={"User-Agent": DATA_AGENT_USER_AGENT},
    timeout=15.0,
    max_retry=3,
    backoff=0.5,
)

# Best-effort list pages for exchanges (may need adjustment if site structure changes)
_SSE_LIST_URL = "http://www.sse.com.cn/assortment/stock/list/share/"
_SZSE_LIST_URL = "http://www.szse.cn/market/stock/list/index.html"

# Candidate public API endpoints (best-effort). These may require specific headers
# (e.g., Referer) or query parameters; keep them as candidates and try each.
_SSE_API_ENDPOINTS = [
    "http://query.sse.com.cn/security/stock/getStockListData.json",
    "https://query.sse.com.cn/security/stock/getStockListData.json",
]

_SZSE_API_ENDPOINTS = [
    "http://www.szse.cn/api/report/ShowReport/data?SHOWTYPE=JSON&CATALOGID=1110",
    "https://www.szse.cn/api/report/ShowReport/data?SHOWTYPE=JSON&CATALOGID=1110",
]


def _write_codes_atomic(codes: List[str], output_path: str):
    """_write_codes_atomic：执行对应的业务操作并返回处理结果。"""
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    # 初始化局部状态：准备本函数执行所需的变量。
    tmp = output_path + ".tmp"
    # 使用上下文管理器安全管理资源与生命周期。
    with open(tmp, "w", encoding="utf-8") as f:
        # 通过循环遍历或重复处理相关数据。
        for code in codes:
            f.write(f"{code}\n")
    os.replace(tmp, output_path)


def _fetch_and_write(url: str, prefix: str, output_path: str) -> int:
    """_fetch_and_write：执行对应的业务操作并返回处理结果。"""
    # 捕获并处理本代码段可能出现的异常。
    try:
        text = _client.get_text(url)
        # prefer specialized parsers for known exchanges, fallback to generic regex
        if prefix == "SH":
            codes = parse_sse_html(text)
        # 根据条件分支处理后续逻辑。
        elif prefix == "SZ":
            codes = parse_szse_html(text)
        else:
            codes = extract_codes_from_text(text, prefix)
        # 根据条件分支处理后续逻辑。
        if not codes:
            # fallback to generic regex
            codes = extract_codes_from_text(text, prefix)
        # 根据条件分支处理后续逻辑。
        if not codes:
            logger.warning(f"No codes extracted from {url}")
        else:
            _write_codes_atomic(codes, output_path)
            logger.info(f"Wrote {len(codes)} codes to {output_path}")
        return len(codes)
    # 针对异常类型执行恢复、记录或清理操作。
    except Exception as e:
        logger.exception(f"Failed fetching codes from {url}: {e}")
        raise


def fetch_sse_codes(output_path: str = "src/data/codes/shanghai.txt") -> int:
    """Fetch codes from Shanghai Stock Exchange and save to `output_path`.

    Returns number of codes written.
    """
    # Try API endpoints first
    for api in _SSE_API_ENDPOINTS:
        # 捕获并处理本代码段可能出现的异常。
        try:
            data = _client.get_json(api)
            codes = parse_sse_json(data)
            # 根据条件分支处理后续逻辑。
            if codes:
                _write_codes_atomic(codes, output_path)
                logger.info(f"Wrote {len(codes)} codes to {output_path} via SSE API {api}")
                return len(codes)
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception:
            logger.debug(f"SSE API endpoint failed: {api}")
    # Fallback to HTML scraping
    return _fetch_and_write(_SSE_LIST_URL, "SH", output_path)


def fetch_szse_codes(output_path: str = "src/data/codes/shenzhen.txt") -> int:
    """Fetch codes from Shenzhen Stock Exchange and save to `output_path`.

    Returns number of codes written.
    """
    # Try API endpoints first
    for api in _SZSE_API_ENDPOINTS:
        # 捕获并处理本代码段可能出现的异常。
        try:
            data = _client.get_json(api)
            codes = parse_szse_json(data)
            # 根据条件分支处理后续逻辑。
            if codes:
                _write_codes_atomic(codes, output_path)
                logger.info(f"Wrote {len(codes)} codes to {output_path} via SZSE API {api}")
                return len(codes)
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception:
            logger.debug(f"SZSE API endpoint failed: {api}")
    # Fallback to HTML scraping
    return _fetch_and_write(_SZSE_LIST_URL, "SZ", output_path)
