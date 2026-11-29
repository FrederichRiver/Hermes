"""TimeAgent module for time-aware event scheduling."""

# 导入模块运行所需的依赖与公共类型。
from .time_event import TimeEvent
from .time_core import DEFAULT_TIMEZONE, TimeCore
from .time_engine import TimeEngine
from .time_agent import TimeAgent
from .time_timer import TimeAgentTimer

# 模块级状态初始化：集中声明配置、常量或缓存。
__all__ = [
    "DEFAULT_TIMEZONE",
    "TimeAgent",
    "TimeAgentTimer",
    "TimeCore",
    "TimeEngine",
    "TimeEvent",
]
