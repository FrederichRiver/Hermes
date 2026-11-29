"""Compatibility imports for the consolidated WebsiteAgent module."""

# 导入模块运行所需的依赖与公共类型。
from website_agent.website.agent import (
    BaseSite,
    CircuitState,
    FetchTask,
    WebsiteAgent,
)

# 模块级状态初始化：集中声明配置、常量或缓存。
__all__ = ["BaseSite", "CircuitState", "FetchTask", "WebsiteAgent"]
