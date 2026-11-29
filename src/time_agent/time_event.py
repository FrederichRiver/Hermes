"""time_event 模块：实现 time_event 相关的业务功能、数据处理与公共接口。"""
# 导入模块运行所需的依赖与公共类型。
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime
from typing import Any, Dict, Optional

from event_engine.event_engine import EventMeta

from .time_core import DEFAULT_TIMEZONE


@dataclass
class TimeEvent(EventMeta):
    """Event specialized for clock and schedule driven notifications."""

    # 类级状态声明：定义该类型共享的字段、枚举或常量。
    timezone: str = DEFAULT_TIMEZONE
    occurs_at: Optional[datetime] = None
    recurring: bool = False
    cron: Optional[str] = None

    def __post_init__(self) -> None:
        """__post_init__：执行对应的业务操作并返回处理结果。"""
        super().__post_init__()
        # 根据条件分支处理后续逻辑。
        if self.occurs_at is None:
            self.occurs_at = self.timestamp

    def to_dict(self) -> Dict[str, Any]:
        """to_dict：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        payload = super().to_dict()
        payload.update(
            {
                "timezone": self.timezone,
                "occurs_at": self.occurs_at.isoformat() if self.occurs_at else None,
                "recurring": self.recurring,
                "cron": self.cron,
            }
        )
        return payload
