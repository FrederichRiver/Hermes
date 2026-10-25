"""基于 TaskMeta 的 SSE 股票代码抓取任务。"""

from typing import Any

from data_agent.constants import STOCK_LIST_TABLE
from event_engine.task import TaskMeta
from website_agent.website.site_sse import SiteSSE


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
        with SiteSSE() as site:
            result_records = site.fetch_stock_code()

        result_stocks: list[dict[str, str | None]] = []
        total_records = len(result_records)
        for index, record in enumerate(result_records):
            if not isinstance(record, dict):
                raise ValueError("SSE stock records must be dictionaries.")
            code = record.get("code")
            name = record.get("name")
            publish_date = record.get("list_date")
            if not isinstance(code, str) or not isinstance(name, str):
                raise ValueError(
                    "SSE stock records require string code and name fields."
                )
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

        if not total_records:
            self.progress = 100

        return {
            "stock_list": result_stocks,
            "table_name": STOCK_LIST_TABLE,
        }


__all__ = ["TaskSSEStockCode"]
