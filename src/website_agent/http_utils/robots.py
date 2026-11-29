"""robots 模块：实现 robots 相关的业务功能、数据处理与公共接口。"""
# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

import urllib.parse
from urllib.robotparser import RobotFileParser

from basic_utils.logging import get_logger


# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)


class RobotsChecker:
    """Simple robots.txt guard with domain-level cache."""

    def __init__(self) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        self._cache: dict[str, RobotFileParser] = {}

    def _load(self, domain: str) -> RobotFileParser:
        """_load：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        parser = self._cache.get(domain)
        # 根据条件分支处理后续逻辑。
        if parser is not None:
            return parser

        robots_url = urllib.parse.urljoin(f"https://{domain}/", "/robots.txt")
        parser = RobotFileParser()
        parser.set_url(robots_url)
        # 捕获并处理本代码段可能出现的异常。
        try:
            parser.read()
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception:  # pragma: no cover - network failure should be conservative
            logger.warning(
                f"robots.txt unavailable or unreadable for {domain}; denying by default."
            )
            parser = RobotFileParser()
            parser.parse([])
        self._cache[domain] = parser
        return parser

    def allowed(self, url: str) -> bool:
        """allowed：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if not url:
            return False
        # 初始化局部状态：准备本函数执行所需的变量。
        parsed = urllib.parse.urlparse(url)
        domain = parsed.netloc or parsed.hostname
        # 根据条件分支处理后续逻辑。
        if not domain:
            return False
        parser = self._load(domain)
        return parser.can_fetch("*", url)


__all__ = ["RobotsChecker"]
