"""Event-driven persistence orchestration for data-engine tables."""

import json
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from basic_utils.logging import get_logger
from event_engine.event import Event
from event_engine.event_bus import EventBus
from event_engine.event_engine import EventEngine
from event_engine.task import TaskMeta

from . import tasks
from .constants import STOCK_LIST_TABLE as STOCK_LIST_TABLE_NAME
from .mysql_meta import MySQLDB
from .stock_tables import TableStockDailyBarEntity, TableStockListEntity


logger = get_logger(__name__)
_TASK_REGISTRY_POLL_INTERVAL_SECONDS = 600


class DataAgent:
    """将 Redis 事件路由至已配置任务和数据库表操作。"""

    STOCK_LIST_EVENT = "data.task.finished"
    STOCK_LIST_RESULT_EVENT = "data.stocklist.finish"
    STOCK_LIST_TASK = "symbol_list"
    STOCK_LIST_SOURCE = "sse"
    STOCK_LIST_HANDLER_KEY = "persist_sse_stock_results"
    TASK_FINISHED_HANDLER_KEY = "persist_task_finished"
    TASK_TRIGGER_HANDLER_KEY = "run_registered_tasks"
    STOCK_DATABASE = "stock_data"
    STOCK_LIST_TABLE = STOCK_LIST_TABLE_NAME
    HISTORICAL_KLINE_TASK = "historical_kline"
    SINA_SOURCE = "sina"
    STOCK_DAILY_TABLE = "stock_daily"
    EVENT_EXPIRATION_SECONDS = 60 * 60

    def __init__(
        self,
        event_bus: EventBus,
        mysql_dbs: Mapping[str, MySQLDB],
        *,
        stock_db_name: str = STOCK_DATABASE,
        task_registry_path: str | Path | None = None,
    ) -> None:
        """初始化数据代理并登记事件处理器。

        Args:
            event_bus: 消费 Redis Stream 事件并发布任务结果的事件总线。
            mysql_dbs: 以数据库名为键的 MySQL 连接映射。
            stock_db_name: 用于股票索引和日线数据的数据库名。
            task_registry_path: trigger 与任务类的 JSON 配置路径。
        """
        if not callable(getattr(event_bus, "subscribe", None)):
            raise TypeError("event_bus must provide subscribe(event_type, handler).")
        if not isinstance(mysql_dbs, Mapping) or not mysql_dbs:
            raise ValueError("mysql_dbs must contain at least one MySQLDB.")
        if stock_db_name not in mysql_dbs:
            raise ValueError(
                f"Stock database {stock_db_name!r} is not present in mysql_dbs."
            )
        if any(not isinstance(database, MySQLDB) for database in mysql_dbs.values()):
            raise TypeError("Every mysql_dbs value must be a MySQLDB instance.")

        self.event_bus = event_bus
        self.mysql_dbs = dict(mysql_dbs)
        self.stock_db_name = stock_db_name
        self.task_registry_path = (
            Path(task_registry_path)
            if task_registry_path is not None
            else Path(__file__).parents[1] / "data-event.json"
        )
        self.event_handlers: dict[str, Callable[[Event], None]] = {}
        self.task_registry: dict[str, tuple[TaskMeta, ...]] = {}
        self._task_pairs: frozenset[tuple[str, str]] = frozenset()
        self._task_engine = EventEngine(
            bus=event_bus,
            event_expiration_seconds=self.EVENT_EXPIRATION_SECONDS,
        )
        self._task_registry_lock = threading.RLock()
        self._task_registry_stop = threading.Event()
        self._task_registry_thread: threading.Thread | None = None
        self.status = False

        stock_db = self.mysql_dbs[stock_db_name]
        if self.STOCK_LIST_TABLE not in stock_db.tables:
            stock_db.register_table(
                self.STOCK_LIST_TABLE,
                TableStockListEntity(stock_db),
            )
        stock_table = stock_db.table(self.STOCK_LIST_TABLE)
        if not callable(getattr(stock_table, "upsert_sse_stocks", None)):
            raise TypeError(
                f"Table {self.STOCK_LIST_TABLE!r} must provide upsert_sse_stocks()."
            )
        if self.STOCK_DAILY_TABLE not in stock_db.tables:
            stock_db.register_table(
                self.STOCK_DAILY_TABLE,
                TableStockDailyBarEntity(stock_db),
            )
        daily_table = stock_db.table(self.STOCK_DAILY_TABLE)
        if not callable(getattr(daily_table, "upsert_sina_bars", None)):
            raise TypeError(
                f"Table {self.STOCK_DAILY_TABLE!r} must provide upsert_sina_bars()."
            )

        self.register_event(self.STOCK_LIST_EVENT, self._on_task_finished)
        self.register_event(
            self.STOCK_LIST_RESULT_EVENT,
            self._on_stock_data_get_finished,
        )
        self._register_bus_handlers()

    def register_event(
        self,
        event_type: str,
        handler: Callable[[Event], None],
    ) -> None:
        """Register an event-specific handler for wildcard event dispatch."""
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type must be a non-empty string.")
        if not callable(handler):
            raise TypeError("handler must be callable.")
        if event_type in self.event_handlers:
            raise ValueError(f"Event handler already registered for {event_type!r}.")
        self.event_handlers[event_type] = handler

    def _register_bus_handlers(self) -> None:
        register_handler = getattr(self.event_bus, "register_handler", None)
        if callable(register_handler):
            register_handler(
                self.STOCK_LIST_HANDLER_KEY,
                self._on_stock_data_get_finished,
            )
            register_handler(
                self.TASK_FINISHED_HANDLER_KEY,
                self._on_task_finished,
            )
            register_handler(
                self.TASK_TRIGGER_HANDLER_KEY,
                self._dispatch_registered_tasks,
            )
            return

        self.event_bus.subscribe("*", self._dispatch_event)

    def _dispatch_event(self, event: Event) -> None:
        if not self.status:
            return
        handler = self.event_handlers.get(event.event_type)
        if handler is not None:
            handler(event)
        self._dispatch_registered_tasks(event)

    def _on_task_finished(self, event: Event) -> None:
        """處理 WebsiteAgent 完成事件及新浪历史日线事件。

        Args:
            event: WebsiteAgent 或新浪数据任务的完成事件。
        """
        if not self.status:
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
            stock_table = stock_db.table(self.STOCK_LIST_TABLE)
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
            event: ``data.stocklist.finish`` 抓取结果事件。
        """
        if not self.status:
            return
        event_data = event.event_data
        if not isinstance(event_data, dict):
            raise ValueError(
                f"{self.STOCK_LIST_RESULT_EVENT} requires dictionary event_data."
            )
        table_name = event_data.get("table_name")
        if table_name != self.STOCK_LIST_TABLE:
            raise ValueError(
                f"{self.STOCK_LIST_RESULT_EVENT} requires "
                f"table_name={self.STOCK_LIST_TABLE!r}."
            )
        result_stocks = event_data.get("stock_list")
        if not isinstance(result_stocks, list):
            raise ValueError(
                f"{self.STOCK_LIST_RESULT_EVENT} requires a stock_list list."
            )

        result_rows: list[dict[str, object]] = []
        for stock in result_stocks:
            if not isinstance(stock, dict):
                raise ValueError(
                    f"Each {self.STOCK_LIST_RESULT_EVENT} stock must be an object."
                )
            result_rows.append(
                {
                    "code": stock.get("code"),
                    "name": stock.get("name"),
                    "exchange": "SH",
                    "list_date": stock.get("publish_date"),
                }
            )

        stock_db = self.mysql_dbs[self.stock_db_name]
        stock_table = stock_db.table(table_name)
        affected_rows = stock_table.upsert_sse_stocks(result_rows)
        logger.info(
            f"Received {len(result_rows)} SSE stock records from "
            f"{self.STOCK_LIST_RESULT_EVENT}; "
            f"upserted {affected_rows} rows."
        )

    def reload_task_registry(self) -> None:
        """重新加载 trigger 与 TaskMeta 类的配对配置。

        Raises:
            OSError: 配置文件无法读取时抛出。
            ValueError: 配置内容或任务类定义不合法时抛出。
        """
        registry_data = json.loads(self.task_registry_path.read_text(encoding="utf-8"))
        if not isinstance(registry_data, list):
            raise ValueError("DataAgent task registry must be a JSON array.")

        task_triggers: dict[str, list[str]] = {}
        unique_pairs: list[tuple[str, str]] = []
        seen_pairs: set[tuple[str, str]] = set()
        for index, entry in enumerate(registry_data):
            if not isinstance(entry, dict):
                raise ValueError(f"Task registry entry {index} must be an object.")
            trigger = entry.get("trigger")
            task_name = entry.get("task")
            if not isinstance(trigger, str) or not trigger.strip():
                raise ValueError(
                    f"Task registry entry {index} requires a non-empty trigger."
                )
            if not isinstance(task_name, str) or not task_name.strip():
                raise ValueError(
                    f"Task registry entry {index} requires a non-empty task name."
                )
            Event.validate_event_type(trigger)
            task_class: Any = getattr(tasks, task_name, None)
            if (
                not isinstance(task_class, type)
                or not issubclass(task_class, TaskMeta)
                or task_class is TaskMeta
            ):
                raise ValueError(
                    f"Task {task_name!r} is not an available TaskMeta class "
                    "in data_agent.tasks."
                )

            pair = (trigger, task_name)
            if pair in seen_pairs:
                continue
            seen_pairs.add(pair)
            unique_pairs.append(pair)
            task_triggers.setdefault(task_name, []).append(trigger)

        engine = EventEngine(
            bus=self.event_bus,
            event_expiration_seconds=self.EVENT_EXPIRATION_SECONDS,
        )
        tasks_by_name: dict[str, TaskMeta] = {}
        for task_name, triggers in task_triggers.items():
            task_class = getattr(tasks, task_name)
            task_instance = task_class(triggers)
            engine.register_task(task_instance)
            tasks_by_name[task_name] = task_instance

        trigger_tasks: dict[str, list[TaskMeta]] = {}
        for trigger, task_name in unique_pairs:
            trigger_tasks.setdefault(trigger, []).append(tasks_by_name[task_name])

        with self._task_registry_lock:
            self._task_engine = engine
            self.task_registry = {
                trigger: tuple(task_list)
                for trigger, task_list in trigger_tasks.items()
            }
            self._task_pairs = frozenset(seen_pairs)
        logger.info(
            f"Loaded {len(unique_pairs)} unique DataAgent trigger/task pairs "
            f"from {self.task_registry_path}."
        )

    def _dispatch_registered_tasks(self, event: Event) -> None:
        if not self.status:
            return
        with self._task_registry_lock:
            if event.event_type not in self.task_registry:
                return
            engine = self._task_engine
        engine.emit(
            event.event_type,
            event.event_data,
            source=event.source,
            metadata=(
                {"trace_id": event.trace_id}
                if event.trace_id is not None
                else None
            ),
        )

    def _poll_task_registry(self) -> None:
        while not self._task_registry_stop.wait(
            _TASK_REGISTRY_POLL_INTERVAL_SECONDS
        ):
            if not self.status:
                return
            try:
                self.reload_task_registry()
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                logger.exception(
                    f"Failed to reload DataAgent task registry "
                    f"{self.task_registry_path}; retaining the last valid mapping."
                )

    def start(self) -> None:
        """启动 Redis Stream 消费和定时任务配置重载。"""
        if self.status:
            return

        self.reload_task_registry()
        try:
            self.event_bus.start()
            self.status = True
            self._task_registry_stop.clear()
            self._task_registry_thread = threading.Thread(
                target=self._poll_task_registry,
                name="hermes-data-agent-task-registry",
                daemon=True,
            )
            self._task_registry_thread.start()
        except Exception:
            logger.exception("Failed to start DataAgent workers.")
            if self._task_registry_thread is not None:
                self._task_registry_stop.set()
                self._task_registry_thread.join(timeout=2)
                self._task_registry_thread = None
            try:
                if self.status:
                    self.event_bus.stop()
            finally:
                self.status = False
            raise

    def close(self) -> None:
        """停止事件消费与配置重载，并关闭所管理的数据库连接。"""
        self.status = False
        cleanup_errors: list[Exception] = []
        self._task_registry_stop.set()
        if self._task_registry_thread is not None:
            self._task_registry_thread.join(timeout=2)
            if self._task_registry_thread.is_alive():
                error = RuntimeError("DataAgent task registry worker did not stop.")
                logger.error(str(error))
                cleanup_errors.append(error)

        try:
            self.event_bus.stop()
        except Exception as error:
            logger.exception("Failed to stop the DataAgent event consumer.")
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
            raise RuntimeError("DataAgent cleanup completed with errors.") from (
                cleanup_errors[0]
            )


__all__ = ["DataAgent"]
