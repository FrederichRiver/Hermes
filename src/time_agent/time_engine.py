from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Optional
from zoneinfo import ZoneInfo

from .constants import DEFAULT_TIMEZONE


class TimeEngine:
    """Tracks time-zone normalized scheduling behavior for event dispatch."""

    def __init__(self, timezone_name: str = DEFAULT_TIMEZONE) -> None:
        self.timezone_name = timezone_name
        self._timezone = ZoneInfo(timezone_name)

    @staticmethod
    def now_utc() -> datetime:
        return datetime.now(timezone.utc)

    @staticmethod
    def to_utc(value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=timezone.utc)
        return value.astimezone(timezone.utc)

    def local_now(self) -> datetime:
        return self.now_utc().astimezone(self._timezone)

    def next_interval(self, *, seconds: int = 0, minutes: int = 0, hours: int = 0) -> datetime:
        delta = timedelta(seconds=seconds, minutes=minutes, hours=hours)
        return self.now_utc() + delta

    def next_tick(self, *, seconds: int = 1) -> datetime:
        return self.now_utc() + timedelta(seconds=seconds)

    def normalize_time(self, value: Optional[datetime]) -> datetime:
        if value is None:
            return self.now_utc()
        return self.to_utc(value)
