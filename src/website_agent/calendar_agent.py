#!/opt/application/venv/bin/python3
"""CalendarAgent — lightweight calendar service.

This module provides a small, dependency-free in-memory CalendarAgent suitable for
tests and as a minimal production starting point.

Features:
- Load market holiday data from JSON files under ``data/calendar/<market>.json``.
- In-memory query API: ``is_trading_day``, ``get_holidays``, ``next_trading_day``,
  ``previous_trading_day``, ``list_special_events``.
- Simple in-process subscriber callbacks for update notifications.

The implementation follows project coding guidelines (typed public API, Google-style
docstrings, structured logging, and safe file updates).
"""
# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

from datetime import date, datetime, timedelta
from pathlib import Path
import json
from typing import Callable, Dict, List, Optional, Tuple, Any

from basic_utils.logging import get_logger


# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)

DATA_DIR = Path(__file__).resolve().parents[1] / "data" / "calendar"

class ApplicationError(Exception):
    """Base application exception for CalendarAgent-related errors."""


class NotFoundError(ApplicationError):
    """Raised when requested market data cannot be found."""


class TransientError(ApplicationError):
    """Raised for transient external errors (e.g. network timeouts)."""

class CalendarAgent:
    """In-memory calendar service backed by JSON files.

    Args:
        data_dir: Optional path to calendar JSON files. Defaults to
            ``src/data/calendar`` inside the repository.
    """

    def __init__(self, data_dir: Optional[Path] = None) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        self.data_dir: Path = Path(data_dir) if data_dir else DATA_DIR
        self.markets: Dict[str, Dict[str, Any]] = {}
        self.subscribers: List[Tuple[Callable[[Dict[str, Any]], None], Dict[str, Any]]] = []

    def load_market(self, market: str) -> None:
        """Load market calendar JSON into memory.

        Raises:
            NotFoundError: If the JSON file does not exist.
            ValueError: If the JSON content is invalid.
        """
        # 初始化局部状态：准备本函数执行所需的变量。
        path = self.data_dir / f"{market}.json"
        # 根据条件分支处理后续逻辑。
        if not path.exists():
            raise NotFoundError(f"Market data for '{market}' not found at {path}")
        # 捕获并处理本代码段可能出现的异常。
        try:
            # 使用上下文管理器安全管理资源与生命周期。
            with path.open("r", encoding="utf-8") as f:
                self.markets[market] = json.load(f)
        # 针对异常类型执行恢复、记录或清理操作。
        except json.JSONDecodeError as exc:
            logger.exception(
                f"Failed to parse calendar JSON for market={market} at {path}"
            )
            raise ValueError("invalid calendar JSON") from exc

    def ensure_market(self, market: str) -> None:
        """Ensure market data is loaded into memory.

        This is a convenience wrapper that lazy-loads JSON data on first use.
        """
        # 根据条件分支处理后续逻辑。
        if market not in self.markets:
            self.load_market(market)

    def is_trading_day(self, market: str, dt: date) -> bool:
        """Return True when ``dt`` is a trading day for ``market``.

        Rules:
        - If the date appears in the market `holidays` map, honor the ``trading`` flag
          when present (``True`` means trading allowed, ``False`` means holiday).
        - Otherwise, default to weekdays (Mon-Fri) as trading days.
        """
        self.ensure_market(market)
        # 初始化局部状态：准备本函数执行所需的变量。
        key = dt.isoformat()
        holidays = self.markets[market].get("holidays", {})
        # 根据条件分支处理后续逻辑。
        if key in holidays:
            trading_flag = holidays[key].get("trading")
            # 根据条件分支处理后续逻辑。
            if isinstance(trading_flag, bool):
                return trading_flag
        return dt.weekday() < 5

    def get_holidays(self, market: str, year: int) -> List[Dict]:
        """get_holidays：执行对应的业务操作并返回处理结果。"""
        self.ensure_market(market)
        # 初始化局部状态：准备本函数执行所需的变量。
        holidays = self.markets[market].get("holidays", {})
        out = []
        # 通过循环遍历或重复处理相关数据。
        for d, meta in holidays.items():
            # 根据条件分支处理后续逻辑。
            if d.startswith(str(year)):
                entry = {"date": d, **meta}
                out.append(entry)
        return sorted(out, key=lambda x: x["date"])

    def _move_trading_day(self, market: str, dt: date, step: int) -> date:
        """Move forward/backward ``n`` trading days from ``dt``.

        Args:
            market: market key.
            dt: starting date (exclusive).
            step: positive for next, negative for previous.

        Returns:
            The target date after moving ``abs(step)`` trading days.
        """
        # 初始化局部状态：准备本函数执行所需的变量。
        direction = 1 if step > 0 else -1
        remaining = abs(step)
        current = dt
        # 通过循环遍历或重复处理相关数据。
        while remaining > 0:
            current = current + timedelta(days=direction)
            # 根据条件分支处理后续逻辑。
            if self.is_trading_day(market, current):
                remaining -= 1
        return current

    def next_trading_day(self, market: str, dt: date, n: int = 1) -> date:
        """next_trading_day：执行对应的业务操作并返回处理结果。"""
        self.ensure_market(market)
        return self._move_trading_day(market, dt, n)

    def previous_trading_day(self, market: str, dt: date, n: int = 1) -> date:
        """previous_trading_day：执行对应的业务操作并返回处理结果。"""
        self.ensure_market(market)
        return self._move_trading_day(market, dt, -n)

    def list_special_events(self, market: str, start: date, end: date) -> List[Dict[str, Any]]:
        """List special calendar events for ``market`` between ``start`` and ``end``.

        Dates are inclusive. Returned entries are dicts containing at least a
        ``date`` ISO string and attached metadata from the source JSON.
        """
        self.ensure_market(market)
        # 初始化局部状态：准备本函数执行所需的变量。
        holidays = self.markets[market].get("holidays", {})
        out: List[Dict[str, Any]] = []
        # 通过循环遍历或重复处理相关数据。
        for d, meta in holidays.items():
            # 捕获并处理本代码段可能出现的异常。
            try:
                parsed = date.fromisoformat(d)
            # 针对异常类型执行恢复、记录或清理操作。
            except ValueError:
                logger.warning(f"Ignoring invalid date format in holidays: {d}")
                continue
            # 根据条件分支处理后续逻辑。
            if start <= parsed <= end:
                out.append({"date": d, **(meta or {})})
        return sorted(out, key=lambda x: x["date"])

    def subscribe(self, callback: Callable[[Dict[str, Any]], None], filters: Optional[Dict[str, Any]] = None) -> None:
        """Register a callback to be notified on calendar updates.

        The callback will receive a single ``event`` dict. ``filters`` is reserved
        for future use and is stored alongside the callback.
        """
        self.subscribers.append((callback, filters or {}))

    def _notify_subscribers(self, event: Dict[str, Any]) -> None:
        """Notify subscribers about an event.

        Exceptions raised by subscribers are logged but do not interrupt the
        notification loop.
        """
        # 通过循环遍历或重复处理相关数据。
        for cb, _flt in self.subscribers:
            # 捕获并处理本代码段可能出现的异常。
            try:
                cb(event)
            # 针对异常类型执行恢复、记录或清理操作。
            except Exception as exc:  # pragma: no cover - defensive logging
                logger.exception(f"Subscriber callback failed: {exc}")

    def update_market_data(self, market: str, data: Dict[str, Any], source: Optional[str] = None) -> None:
        """Atomically update market calendar data and persist to disk.

        The on-disk file is replaced atomically (write to a temp file then
        rename). After successful write the in-memory cache is updated and
        subscribers are notified.
        """
        # 初始化局部状态：准备本函数执行所需的变量。
        path = self.data_dir / f"{market}.json"
        tmp = path.with_suffix(".json.tmp")
        path.parent.mkdir(parents=True, exist_ok=True)
        # 捕获并处理本代码段可能出现的异常。
        try:
            # 使用上下文管理器安全管理资源与生命周期。
            with tmp.open("w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            tmp.replace(path)
        # 针对异常类型执行恢复、记录或清理操作。
        except OSError as exc:
            logger.exception(
                f"Failed to persist calendar data for market={market}: {exc}"
            )
            raise TransientError("failed to persist calendar data") from exc
        # update memory and notify
        self.markets[market] = data
        meta = {"market": market, "source": source, "updated_at": datetime.utcnow().isoformat()}
        self._notify_subscribers({"type": "calendar.updated", "meta": meta})


# 根据条件分支处理后续逻辑。
if __name__ == "__main__":  # pragma: no cover - manual run helper
    ca = CalendarAgent()
    # 捕获并处理本代码段可能出现的异常。
    try:
        ca.load_market("china")
    # 针对异常类型执行恢复、记录或清理操作。
    except NotFoundError:
        logger.info("No sample data found for 'china'. Create data/calendar/china.json to try.")
    # 针对异常类型执行恢复、记录或清理操作。
    except Exception:
        logger.exception("Unexpected error loading sample calendar data")
    else:
        today = date.today()
        logger.info(
            f"today {today} is trading day? {ca.is_trading_day('china', today)}"
        )
