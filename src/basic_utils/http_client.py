"""http_client 模块：实现 http_client 相关的业务功能、数据处理与公共接口。"""
# 导入模块运行所需的依赖与公共类型。
import time
import json
from typing import Optional, Dict, Any

from .logging import get_logger

# 捕获并处理本代码段可能出现的异常。
try:
    import httpx
    _HAS_HTTPX = True
# 针对异常类型执行恢复、记录或清理操作。
except Exception:
    import urllib.request as _urllib_request
    import urllib.error as _urllib_error
    import urllib.parse as _urllib_parse
    _HAS_HTTPX = False

# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)


class SimpleHttpClient:
    """Small synchronous HTTP client with retries, backoff and throttling.

    Uses `httpx` if available, otherwise falls back to the stdlib `urllib`.
    Provides `get` and `get_json` helpers.
    """

    def __init__(self, timeout: float = 10.0, retries: int = 3, backoff: float = 1.0,
                 headers: Optional[Dict[str, str]] = None, min_interval: float = 0.0):
        """__init__：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        self.timeout = timeout
        self.retries = max(1, int(retries))
        self.backoff = float(backoff)
        self.headers = headers or {"User-Agent": "HermesDataAgent/1.0"}
        self.min_interval = float(min_interval)
        self._last_request = 0.0

    def _throttle(self):
        """_throttle：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if self.min_interval <= 0:
            return
        # 初始化局部状态：准备本函数执行所需的变量。
        now = time.time()
        elapsed = now - self._last_request
        # 根据条件分支处理后续逻辑。
        if elapsed < self.min_interval:
            time.sleep(self.min_interval - elapsed)

    def get(self, url: str, params: Optional[Dict[str, Any]] = None,
            headers: Optional[Dict[str, str]] = None, timeout: Optional[float] = None) -> str:
        """get：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        merged_headers = dict(self.headers)
        # 根据条件分支处理后续逻辑。
        if headers:
            merged_headers.update(headers)
        timeout = timeout or self.timeout

        last_exc = None
        # 通过循环遍历或重复处理相关数据。
        for attempt in range(self.retries):
            self._throttle()
            # 捕获并处理本代码段可能出现的异常。
            try:
                # 根据条件分支处理后续逻辑。
                if _HAS_HTTPX:
                    # 使用上下文管理器安全管理资源与生命周期。
                    with httpx.Client(timeout=timeout) as client:
                        resp = client.get(url, params=params, headers=merged_headers)
                        resp.raise_for_status()
                        text = resp.text
                else:
                    req_url = url
                    # 根据条件分支处理后续逻辑。
                    if params:
                        query = _urllib_parse.urlencode(params)
                        connector = '&' if '?' in url else '?'
                        req_url = f"{url}{connector}{query}"
                    req = _urllib_request.Request(req_url, headers=merged_headers)
                    # 使用上下文管理器安全管理资源与生命周期。
                    with _urllib_request.urlopen(req, timeout=timeout) as resp:
                        raw = resp.read()
                        text = raw.decode('utf-8', errors='replace')
                self._last_request = time.time()
                return text
            # 针对异常类型执行恢复、记录或清理操作。
            except Exception as e:
                last_exc = e
                wait = self.backoff * (2 ** attempt)
                logger.warning(
                    f"HTTP GET failed (attempt {attempt + 1}/{self.retries}) "
                    f"{url}: {e}; retrying in {wait:.1f}s"
                )
                time.sleep(wait)
        logger.error(f"HTTP GET giving up after {self.retries} attempts: {url}")
        raise last_exc

    def get_json(self, url: str, params: Optional[Dict[str, Any]] = None,
                 headers: Optional[Dict[str, str]] = None, timeout: Optional[float] = None) -> Any:
        """Fetch URL and attempt to parse JSON from the response.

        Returns parsed JSON (dict/list) or raises an exception on failure.
        """
        # 初始化局部状态：准备本函数执行所需的变量。
        text = self.get(url, params=params, headers=headers, timeout=timeout)
        # 捕获并处理本代码段可能出现的异常。
        try:
            return json.loads(text)
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception:
            # try httpx json decode if available
            if _HAS_HTTPX:
                # 捕获并处理本代码段可能出现的异常。
                try:
                    # 使用上下文管理器安全管理资源与生命周期。
                    with httpx.Client(timeout=timeout or self.timeout) as client:
                        resp = client.get(url, params=params, headers=headers)
                        resp.raise_for_status()
                        return resp.json()
                # 针对异常类型执行恢复、记录或清理操作。
                except Exception:
                    pass
            logger.debug("Response not JSON, raising JSON parse error")
            raise
