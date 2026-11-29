"""time_core 模块：实现 time_core 相关的业务功能、数据处理与公共接口。"""
# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any, Dict, Optional
from zoneinfo import ZoneInfo

# 模块级状态初始化：集中声明配置、常量或缓存。
DEFAULT_TIMEZONE = "Asia/Shanghai"


class TimeCore:
    """Simple public clock primitive used by TimeAgent and TimeEngine."""

    def __init__(self, timezone_name: str = DEFAULT_TIMEZONE) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        self.timezone_name = timezone_name
        self._timezone = ZoneInfo(timezone_name)

    @staticmethod
    def utc_now() -> datetime:
        """utc_now：执行对应的业务操作并返回处理结果。"""
        return datetime.now(timezone.utc)

    def now(self) -> datetime:
        """now：执行对应的业务操作并返回处理结果。"""
        return self.utc_now().astimezone(self._timezone)

    def timestamp(self) -> str:
        """timestamp：执行对应的业务操作并返回处理结果。"""
        return self.now().isoformat()

    def is_due(self, now: datetime, due_at: datetime) -> bool:
        """is_due：执行对应的业务操作并返回处理结果。"""
        return now >= due_at

    def build_status(self, **extra: Any) -> Dict[str, Any]:
        """build_status：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        metadata: Dict[str, Any] = {
            "timezone": self.timezone_name,
            "timestamp": self.timestamp(),
        }
        metadata.update(extra)
        return metadata
