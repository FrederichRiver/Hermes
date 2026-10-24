"""基于 TaskMeta 的 SSE 股票代码抓取任务。"""

from typing import Any

from event_engine.event import Event
from event_engine.event_engine import EventEngine
from event_engine.task import TaskMeta
from website_agent.website.site_sse import SiteSSE

from ..constants import SSE_STOCK_LIST_TRIGGER_EVENT


class SSEStockCodeTask(TaskMeta):
    """抓取 SSE 股票列表并发布规范化结果事件。"""

    TRIGGER_EVENT_TYPE = SSE_STOCK_LIST_TRIGGER_EVENT
    RESULT_EVENT_TYPE = "data.get.finish"
    RESULT_SOURCE = "data_agent.sse_stock_code_task"

    def __init__(self, event_engine: EventEngine) -> None:
        """为已配置的 UTC 时间点创建并登记任务。

        Args:
            event_engine: 用于登记触发器并发布任务完成事件的事件引擎。
        """
        super().__init__(event_engine, [self.TRIGGER_EVENT_TYPE])

    def run(self, event: Event) -> dict[str, Any]:
        """抓取 SSE 股票列表并以 ``data.get.finish`` 事件发布结果。

        Args:
            event: 与任务配置时间点匹配的 TimeAgent 事件。

        Returns:
            含 ``stocks`` 字段的结果字典；每条股票记录包含 ``code``、
            ``name`` 和 ``publish_date``。
        """
        with SiteSSE() as site:
            result_records = site.fetch_stock_code()

        result_stocks: list[dict[str, str | None]] = []
        for record in result_records:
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

        result_payload = {"stocks": result_stocks}
        result_event = Event.create(
            self.RESULT_EVENT_TYPE,
            self.RESULT_SOURCE,
            result_payload,
            trace_id=event.trace_id,
        )
        self.event_engine.bus.publish_stream(result_event)
        return result_payload


__all__ = ["SSEStockCodeTask"]
