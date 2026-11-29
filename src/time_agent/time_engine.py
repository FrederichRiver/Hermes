"""time_engine 模块：实现 time_engine 相关的业务功能、数据处理与公共接口。"""
# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from .time_core import DEFAULT_TIMEZONE


class TimeEngine:
    """Tracks time-zone normalized scheduling behavior for event dispatch."""

    def __init__(self, timezone_name: str = DEFAULT_TIMEZONE) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        self.timezone_name = timezone_name
        self._timezone = ZoneInfo(timezone_name)

    @staticmethod
    def now_utc() -> datetime:
        """now_utc：执行对应的业务操作并返回处理结果。"""
        return datetime.now(timezone.utc)

    @staticmethod
    def to_utc(value: datetime) -> datetime:
        """to_utc：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def local_now(self) -> datetime:
        """local_now：执行对应的业务操作并返回处理结果。"""
        return self.now_utc().astimezone(self._timezone)

    def next_interval(self, *, seconds: int = 0, minutes: int = 0, hours: int = 0) -> datetime:
        """next_interval：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        delta = timedelta(seconds=seconds, minutes=minutes, hours=hours)
        return self.now_utc() + delta

    def next_tick(self, *, seconds: int = 1) -> datetime:
        """next_tick：执行对应的业务操作并返回处理结果。"""
        return self.now_utc() + timedelta(seconds=seconds)

    def normalize_time(self, value: Optional[datetime]) -> datetime:
        """normalize_time：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if value is None:
            return self.now_utc()
        return self.to_utc(value)
