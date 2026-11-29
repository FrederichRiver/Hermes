"""parser 模块：实现 parser 相关的业务功能、数据处理与公共接口。"""
# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

import json
from typing import Any

from bs4 import BeautifulSoup
from requests import Response


class DataEngineError(RuntimeError):
    """Raised when a response payload cannot be parsed into the Hermes row model."""


class HtmlParser:
    """Static HTML/JSON parser utilities for website scrapers."""

    @staticmethod
    def _detect_encoding(raw: bytes) -> str:
        """_detect_encoding：执行对应的业务操作并返回处理结果。"""
        # 通过循环遍历或重复处理相关数据。
        for candidate in ("utf-8", "gbk", "gb2312", "gb18030", "latin-1"):
            # 捕获并处理本代码段可能出现的异常。
            try:
                raw.decode(candidate)
                return candidate
            # 针对异常类型执行恢复、记录或清理操作。
            except UnicodeDecodeError:
                continue
        return "utf-8"

    @staticmethod
    def to_text(resp: Response) -> str:
        """to_text：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        raw = resp.content or b""
        encoding = resp.encoding or HtmlParser._detect_encoding(raw)
        # 捕获并处理本代码段可能出现的异常。
        try:
            return raw.decode(encoding)
        # 针对异常类型执行恢复、记录或清理操作。
        except UnicodeDecodeError:
            return raw.decode("utf-8", errors="replace")

    @staticmethod
    def select(html: str, selector: str) -> list[str]:
        """select：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        soup = BeautifulSoup(html, "html.parser")
        return [node.get_text(" ", strip=True) for node in soup.select(selector)]

    @staticmethod
    def parse_json(text: str) -> dict[str, Any]:
        """parse_json：执行对应的业务操作并返回处理结果。"""
        # 捕获并处理本代码段可能出现的异常。
        try:
            payload = json.loads(text)
        # 针对异常类型执行恢复、记录或清理操作。
        except json.JSONDecodeError as exc:  # pragma: no cover - error path
            raise DataEngineError(f"Invalid JSON payload: {text[:120]!r}") from exc
        # 根据条件分支处理后续逻辑。
        if not isinstance(payload, dict):
            raise DataEngineError("JSON payload must be a dictionary.")
        return payload

    @staticmethod
    def clean_number(s: str) -> float:
        """clean_number：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        value = str(s or "").strip()
        # 根据条件分支处理后续逻辑。
        if not value:
            return 0.0
        value = value.replace(",", "")
        unit_map = {"亿": 1e8, "万": 1e4, "千": 1e3, "百": 1e2}
        multiplier = 1.0
        # 通过循环遍历或重复处理相关数据。
        for suffix, factor in unit_map.items():
            # 根据条件分支处理后续逻辑。
            if value.endswith(suffix):
                multiplier = factor
                value = value[: -len(suffix)]
                break
        # 捕获并处理本代码段可能出现的异常。
        try:
            return float(value) * multiplier
        # 针对异常类型执行恢复、记录或清理操作。
        except ValueError:
            return float(value.replace("%", "")) if value else 0.0


# 模块级状态初始化：集中声明配置、常量或缓存。
__all__ = ["HtmlParser", "DataEngineError"]
