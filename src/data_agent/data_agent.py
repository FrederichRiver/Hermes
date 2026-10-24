"""Event-driven persistence orchestration for data-engine tables."""

import multiprocessing
import threading
from collections.abc import Callable, Mapping

from event_engine.event import Event
from event_engine.event_bus import EventBus
from basic_utils.logging import get_logger

from .constants import SSE_STOCK_LIST_TRIGGER_EVENT
from .mysql_meta import MySQLDB
from .stock_tables import StockDailyBarEntity, StockIndexEntity


logger = get_logger(__name__)


def _run_sse_stock_code_task(trigger_event_json: str) -> None:
    """在独立子进程中运行一次定时 SSE 股票代码抓取。

    Args:
        trigger_event_json: 触发任务的事件 JSON 字符串。
    """
    from event_engine.event import Event
    from event_engine.event_engine import EventEngine
    from event_service import create_redis_event_bus

    event_bus = create_redis_event_bus(stream_name="data")
    task = None
    try:
        trigger_event = Event.from_json(trigger_event_json)
        event_engine = EventEngine(bus=event_bus)
        from .tasks import SSEStockCodeTask

        task = SSEStockCodeTask(event_engine)
        event_engine.emit(
            trigger_event.event_type,
            trigger_event.event_data,
            source=trigger_event.source,
            metadata=(
                {"trace_id": trigger_event.trace_id}
                if trigger_event.trace_id is not None
                else None
            ),
        )
    except Exception:
        logger.exception("Scheduled SSE stock-code task failed in its child process.")
        raise
    finally:
        try:
            if task is not None:
                task.close()
        finally:
            event_bus.close()


class DataAgent:
    """将数据事件路由至任务进程和数据库表操作。"""

    STOCK_LIST_EVENT = "data.task.finished"
    STOCK_LIST_REQUEST_EVENT = "data.fetch.requested"
    STOCK_LIST_RESULT_EVENT = "data.get.finish"
    STOCK_LIST_TRIGGER_EVENT = SSE_STOCK_LIST_TRIGGER_EVENT
    STOCK_LIST_TASK = "symbol_list"
    STOCK_LIST_SOURCE = "sse"
    STOCK_LIST_HANDLER_KEY = "persist_sse_stock_results"
    TASK_FINISHED_HANDLER_KEY = "persist_task_finished"
    STOCK_LIST_TRIGGER_HANDLER_KEY = "run_sse_stock_code_task"
    STOCK_DATABASE = "stock_data"
    STOCK_INDEX_TABLE = "stock_index"
    HISTORICAL_KLINE_TASK = "historical_kline"
    SINA_SOURCE = "sina"
    STOCK_DAILY_TABLE = "stock_daily"

    def __init__(
        self,
        event_bus: EventBus,
        mysql_dbs: Mapping[str, MySQLDB],
        *,
        stock_db_name: str = STOCK_DATABASE,
        time_event_bus: EventBus | None = None,
    ) -> None:
        """初始化数据代理并登记 Stream 事件处理函数。

        Args:
            event_bus: 消费数据结果 Stream 的事件总线。
            mysql_dbs: 以数据库名为键的 MySQL 连接映射。
            stock_db_name: 用于股票索引和日线数据的数据库名。
            time_event_bus: 可选的时间事件 Stream 总线。
        """
        if not callable(getattr(event_bus, "subscribe", None)):
            raise TypeError("event_bus must provide subscribe(event_type, handler).")
        if time_event_bus is not None and not callable(
            getattr(time_event_bus, "subscribe", None)
        ):
            raise TypeError(
                "time_event_bus must provide subscribe(event_type, handler)."
            )
        if not isinstance(mysql_dbs, Mapping) or not mysql_dbs:
            raise ValueError("mysql_dbs must contain at least one MySQLDB.")
        if stock_db_name not in mysql_dbs:
            raise ValueError(
                f"Stock database {stock_db_name!r} is not present in mysql_dbs."
            )
        if any(not isinstance(database, MySQLDB) for database in mysql_dbs.values()):
            raise TypeError("Every mysql_dbs value must be a MySQLDB instance.")

        self.event_bus = event_bus
        self.time_event_bus = time_event_bus
        self.mysql_dbs = dict(mysql_dbs)
        self.stock_db_name = stock_db_name
        self.event_handlers: dict[str, Callable[[Event], None]] = {}
        self._closed = False
        self._started = False
        self._task_processes: list[multiprocessing.Process] = []
        self._process_lock = threading.Lock()

        stock_db = self.mysql_dbs[stock_db_name]
        if self.STOCK_INDEX_TABLE not in stock_db.tables:
            stock_db.register_table(
                self.STOCK_INDEX_TABLE,
                StockIndexEntity(stock_db),
            )
        stock_table = stock_db.table(self.STOCK_INDEX_TABLE)
        if not callable(getattr(stock_table, "upsert_sse_stocks", None)):
            raise TypeError(
                f"Table {self.STOCK_INDEX_TABLE!r} must provide upsert_sse_stocks()."
            )
        if self.STOCK_DAILY_TABLE not in stock_db.tables:
            stock_db.register_table(
                self.STOCK_DAILY_TABLE,
                StockDailyBarEntity(stock_db),
            )
        daily_table = stock_db.table(self.STOCK_DAILY_TABLE)
        if not callable(getattr(daily_table, "upsert_sina_bars", None)):
            raise TypeError(
                f"Table {self.STOCK_DAILY_TABLE!r} must provide upsert_sina_bars()."
            )

        if callable(getattr(event_bus, "register_handler", None)):
            event_bus.register_handler(
                self.STOCK_LIST_HANDLER_KEY,
                self._on_stock_data_get_finished,
            )
            event_bus.register_handler(
                self.TASK_FINISHED_HANDLER_KEY,
                self._on_task_finished,
            )
        else:
            self.register_event(self.STOCK_LIST_EVENT, self._on_task_finished)
            self.register_event(
                self.STOCK_LIST_REQUEST_EVENT,
                self._on_stock_list_requested,
            )

        if time_event_bus is not None:
            if callable(getattr(time_event_bus, "register_handler", None)):
                time_event_bus.register_handler(
                    self.STOCK_LIST_TRIGGER_HANDLER_KEY,
                    self._on_stock_list_triggered,
                )
            else:
                time_event_bus.subscribe(
                    self.STOCK_LIST_TRIGGER_EVENT,
                    self._on_stock_list_triggered,
                )

    def register_event(
        self,
        event_type: str,
        handler: Callable[[Event], None],
    ) -> None:
        """Register an event handler and subscribe the agent to its event type."""
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type must be a non-empty string.")
        if not callable(handler):
            raise TypeError("handler must be callable.")
        if event_type in self.event_handlers:
            raise ValueError(f"Event handler already registered for {event_type!r}.")

        self.event_handlers[event_type] = handler
        self.event_bus.subscribe(event_type, self._dispatch_event)

    def _dispatch_event(self, event: Event) -> None:
        if self._closed:
            return
        handler = self.event_handlers.get(event.event_type)
        if handler is not None:
            handler(event)

    def _on_task_finished(self, event: Event) -> None:
        """处理兼容的 WebsiteAgent 完成事件及新浪历史日线事件。

        Args:
            event: WebsiteAgent 或新浪数据任务的完成事件。
        """
        if self._closed:
            return
        event_data = event.event_data
        if not isinstance(event_data, dict):
            raise ValueError("data.task.finished requires dictionary event_data.")
        task_type = event_data.get("task_type")
        source = event_data.get("source")
        if task_type == self.STOCK_LIST_TASK and source == self.STOCK_LIST_SOURCE:
            rows = event_data.get("rows")
            if not isinstance(rows, list):
                raise ValueError("SSE symbol-list completion requires a rows list.")

            stock_db = self.mysql_dbs[self.stock_db_name]
            stock_table = stock_db.table(self.STOCK_INDEX_TABLE)
            stock_table.upsert_sse_stocks(rows)
            return
        if task_type != self.HISTORICAL_KLINE_TASK or source != self.SINA_SOURCE:
            return
        rows = event_data.get("rows")
        if not isinstance(rows, list):
            raise ValueError("Sina historical K-line completion requires a rows list.")

        stock_db = self.mysql_dbs[self.stock_db_name]
        daily_table = stock_db.table(self.STOCK_DAILY_TABLE)
        affected_rows = daily_table.upsert_sina_bars(rows)
        logger.info(
            f"Received {len(rows)} Sina daily bars; upserted {affected_rows} rows."
        )

    def _on_stock_data_get_finished(self, event: Event) -> None:
        """保存定时任务发布的规范化股票列表。

        Args:
            event: ``data.get.finish`` 抓取结果事件。
        """
        if self._closed:
            return
        event_data = event.event_data
        if not isinstance(event_data, dict):
            raise ValueError("data.get.finish requires dictionary event_data.")
        result_stocks = event_data.get("stocks")
        if not isinstance(result_stocks, list):
            raise ValueError("data.get.finish requires a stocks list.")

        result_rows: list[dict[str, object]] = []
        for stock in result_stocks:
            if not isinstance(stock, dict):
                raise ValueError("Each data.get.finish stock must be an object.")
            result_rows.append(
                {
                    "code": stock.get("code"),
                    "name": stock.get("name"),
                    "exchange": "SH",
                    "list_date": stock.get("publish_date"),
                }
            )

        stock_db = self.mysql_dbs[self.stock_db_name]
        stock_table = stock_db.table(self.STOCK_INDEX_TABLE)
        affected_rows = stock_table.upsert_sse_stocks(result_rows)
        logger.info(
            f"Received {len(result_rows)} SSE stock records from data.get.finish; "
            f"upserted {affected_rows} rows."
        )

    def _on_stock_list_triggered(self, event: Event) -> None:
        """在指定时间点事件到达后启动股票代码任务子进程。

        Args:
            event: TimeAgent 发布的时间点事件。
        """
        if self._closed or event.event_type != self.STOCK_LIST_TRIGGER_EVENT:
            return
        with self._process_lock:
            active_processes: list[multiprocessing.Process] = []
            for existing_process in self._task_processes:
                if existing_process.is_alive():
                    active_processes.append(existing_process)
                    continue
                existing_process.join()
                if existing_process.exitcode not in (None, 0):
                    logger.error(
                        f"SSE task process {existing_process.pid} exited with "
                        f"code {existing_process.exitcode}."
                    )
            self._task_processes = active_processes
            if self._closed:
                return
            process = multiprocessing.get_context("spawn").Process(
                target=_run_sse_stock_code_task,
                args=(event.to_json(),),
                name="hermes-sse-stock-code-task",
            )
            process.start()
            self._task_processes.append(process)
        logger.info(
            f"Started SSE stock-code task process {process.pid} for "
            f"{event.event_type}."
        )

    def start(self) -> None:
        """Start configured Redis Stream consumers."""
        if self._closed:
            raise RuntimeError("DataAgent is closed.")
        if self._started:
            return

        started_buses: list[EventBus] = []
        try:
            for bus in (self.event_bus, self.time_event_bus):
                start = getattr(bus, "start", None)
                if callable(start):
                    start()
                    started_buses.append(bus)
            self._started = True
        except Exception:
            logger.exception("Failed to start DataAgent Stream consumers.")
            for bus in reversed(started_buses):
                stop = getattr(bus, "stop", None)
                if callable(stop):
                    try:
                        stop()
                    except Exception:
                        logger.exception(
                            "Failed to roll back a partially started Stream consumer."
                        )
            raise

    def _on_stock_list_requested(self, event: Event) -> None:
        event_data = event.event_data
        task = event_data.get("task") if isinstance(event_data, dict) else None
        if not isinstance(task, dict):
            raise ValueError("data.fetch.requested requires a task object.")
        if task.get("task_type") != self.STOCK_LIST_TASK:
            return

        from website_agent.website.site_sse import SiteSSE

        with SiteSSE() as site:
            rows = site.fetch_stock_code()

        stock_db = self.mysql_dbs[self.stock_db_name]
        stock_table = stock_db.table(self.STOCK_INDEX_TABLE)
        affected_rows = stock_table.upsert_sse_stocks(rows)
        logger.info(
            f"Fetched {len(rows)} SSE stock records; upserted {affected_rows} rows."
        )

    def close(self) -> None:
        """停止任务进程并关闭所管理的数据库连接。"""
        if self._closed:
            return
        self._closed = True
        cleanup_errors: list[Exception] = []
        for bus in (self.time_event_bus, self.event_bus):
            stop = getattr(bus, "stop", None)
            if callable(stop):
                try:
                    stop()
                except Exception as error:
                    logger.exception("Failed to stop a DataAgent Stream consumer.")
                    cleanup_errors.append(error)
        with self._process_lock:
            processes, self._task_processes = self._task_processes, []
        for process in processes:
            try:
                process.join(timeout=5)
                if process.is_alive():
                    logger.warning(
                        f"Terminating SSE task process {process.pid} during shutdown."
                    )
                    process.terminate()
                    process.join(timeout=5)
                if process.exitcode not in (None, 0):
                    logger.error(
                        f"SSE task process {process.pid} exited with code "
                        f"{process.exitcode}."
                    )
            except Exception as error:
                logger.exception(
                    f"Failed to stop SSE task process {process.pid}."
                )
                cleanup_errors.append(error)

        closed_databases: set[int] = set()
        for database in self.mysql_dbs.values():
            if id(database) not in closed_databases:
                try:
                    database.close()
                except Exception as error:
                    logger.exception("Failed to close a DataAgent database.")
                    cleanup_errors.append(error)
                closed_databases.add(id(database))
        if cleanup_errors:
            raise RuntimeError(
                "DataAgent cleanup completed with errors."
            ) from cleanup_errors[0]


__all__ = ["DataAgent"]
