"""基于 TaskMeta 的 SSE 股票代码抓取任务。"""

# 导入模块运行所需的依赖与公共类型。
from typing import Any

from basic_utils.logging import get_logger
from data_agent.constants import STOCK_LIST_TABLE
from event_engine.task import TaskMeta
from website_agent.website.site_sse import SiteSSE


# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)


class TaskSSEStockCode(TaskMeta):
    """抓取并返回规范化的 SSE 股票列表。"""

    def __init__(self, trigger: list[str]) -> None:
        """创建 SSE 股票代码任务。

        Args:
            trigger: 触发 SSE 股票代码抓取的事件类型列表。
        """
        super().__init__("data.stocklist.finish", trigger)

    def run(self, param: dict[str, Any]) -> dict[str, Any]:
        """抓取并规范化 SSE 股票列表。

        Args:
            param: 触发事件的业务参数；此任务当前不需要额外输入。

        Returns:
            含 ``stock_list`` 和 ``table_name`` 的结果数据；每条股票记录
            包含 ``code``、``name`` 和 ``publish_date``，由 EventEngine 包装并发布。
        """
        self.reset_progress()
        logger.info(
            f"Starting SSE stock-list task; trigger_data_keys={list(param)}."
        )
        # 捕获并处理本代码段可能出现的异常。
        try:
            # 使用上下文管理器安全管理资源与生命周期。
            with SiteSSE() as site:
                result_records = site.fetch_stock_code()
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception:
            logger.exception("SSE stock-list task failed while fetching records.")
            raise

        # 初始化局部状态：准备本函数执行所需的变量。
        total_records = len(result_records)
        logger.info(
            f"SSE stock-list fetch completed; received {total_records} record(s)."
        )

        result_stocks: list[dict[str, str | None]] = []
        # 通过循环遍历或重复处理相关数据。
        for index, record in enumerate(result_records):
            # 根据条件分支处理后续逻辑。
            if not isinstance(record, dict):
                raise ValueError("SSE stock records must be dictionaries.")
            code = record.get("code")
            name = record.get("name")
            publish_date = record.get("list_date")
            # 根据条件分支处理后续逻辑。
            if not isinstance(code, str) or not isinstance(name, str):
                raise ValueError(
                    "SSE stock records require string code and name fields."
                )
            # 根据条件分支处理后续逻辑。
            if publish_date is not None and not isinstance(publish_date, str):
                raise ValueError(
                    f"SSE publish date for stock {code!r} must be a string or None."
                )
            result_stocks.append(
                {
                    "code": code,
                    "name": name,
                    "publish_date": publish_date,
                }
            )
            self.progress = (index + 1) * 100 / total_records

        # 根据条件分支处理后续逻辑。
        if not total_records:
            self.progress = 100

        result = {
            "stock_list": result_stocks,
            "table_name": STOCK_LIST_TABLE,
        }
        logger.info(
            f"SSE stock-list task completed; normalized={len(result_stocks)}, "
            f"progress={self.progress}%, result_event={self.event_type!r}."
        )
        return result


__all__ = ["TaskSSEStockCode"]
