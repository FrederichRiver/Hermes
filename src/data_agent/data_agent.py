"""DataAgent：按事件调度数据任务，并将结果写入数据表。"""

# JSON 用于读取任务注册配置；线程模块用于配置热重载和停止信号。
import json
import threading
# 这些类型描述事件回调、数据库映射、配置路径及任务类的动态类型。
from collections.abc import Callable
from pathlib import Path
from typing import Any

# 日志统一使用项目的日志配置；EventMeta/RedisEventBus/EventEngine/TaskMeta 构成事件调度链。
from basic_utils.logging import get_logger
from event_engine.event import EventMeta
from event_engine.event_bus import RedisEventBus
from event_engine.event_engine import EventEngine
from event_engine.task import TaskMeta

# tasks 模块提供 JSON 配置允许引用的任务类。
from . import tasks
# 表名常量和表操作类分别提供表标识及具体的数据写入实现。
from .constants import STOCK_LIST_TABLE as STOCK_LIST_TABLE_NAME
from .mysql_meta import MySQLDB
from .stock_tables import TableStockDailyBarEntity, TableStockListEntity


# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)
# 任务清单每 600 秒重读一次；启动时另会立即加载一次。
_TASK_REGISTRY_POLL_INTERVAL_SECONDS = 600


class DataAgent:
    """消费 Redis 事件、按配置运行任务，并处理任务结果的持久化。"""

    # WebsiteAgent 兼容完成事件及 DataAgent 任务结果的事件类型。
    STOCK_LIST_EVENT = "data.task.finished"
    STOCK_LIST_RESULT_EVENT = "data.stocklist.finish"
    # 兼容的 SSE 股票列表任务与来源标识。
    STOCK_LIST_TASK = "symbol_list"
    STOCK_LIST_SOURCE = "sse"
    # Redis 路由 JSON 引用的稳定 handler 键。
    STOCK_LIST_HANDLER_KEY = "persist_sse_stock_results"
    TASK_FINISHED_HANDLER_KEY = "persist_task_finished"
    TASK_TRIGGER_HANDLER_KEY = "run_registered_tasks"
    # 默认股票数据库、表名以及历史日线数据来源约定。
    STOCK_LIST_TABLE = STOCK_LIST_TABLE_NAME
    HISTORICAL_KLINE_TASK = "historical_kline"
    SINA_SOURCE = "sina"
    STOCK_DAILY_TABLE = "stock_daily"
    # 任务产生的结果事件保留一小时。
    EVENT_EXPIRATION_SECONDS = 60 * 60

    def __init__(
        self,
        event_bus: RedisEventBus,
        *,
        database_config_path: str | Path | None = None,
        task_registry_path: str | Path | None = None,
    ) -> None:
        """读取数据库配置、校验依赖、准备数据库表，并登记事件处理器。

        Args:
            event_bus: 接收 Redis Stream 事件并发布任务结果的事件总线。
            database_config_path: 数据库名配置 JSON 文件路径，默认读取 src/data-agent-databases.json。
            task_registry_path: trigger 与任务类配对配置的 JSON 文件路径。
        """
        # 先验证注入对象，避免后续初始化期间因接口不匹配产生隐晦错误。
        if not callable(getattr(event_bus, "subscribe", None)):
            raise TypeError("event_bus must provide subscribe(event_type, handler).")

        # 初始化局部状态：准备本函数执行所需的变量。
        self.event_bus = event_bus
        self.database_config_path = self._resolve_path(
            database_config_path, "data-agent-databases.json"
        )
        self.task_registry_path = self._resolve_path(
            task_registry_path, "data-agent-tasks.json"
        )
        self.stock_db_name, self.mysql_dbs = self._connect_databases(
            self.database_config_path
        )
        self._prepare_stock_tables()
        self._init_runtime_state()
        self.register_default_handlers()

    def _prepare_stock_tables(self) -> None:
        """为股票库登记 DataAgent 所需的表操作对象；调用方已登记时沿用原对象。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        stock_db = self.mysql_dbs[self.stock_db_name]
        # 根据条件分支处理后续逻辑。
        if self.STOCK_LIST_TABLE not in stock_db.tables:
            stock_db.register_table(
                self.STOCK_LIST_TABLE,
                TableStockListEntity(stock_db),
            )
        stock_table = stock_db.table(self.STOCK_LIST_TABLE)
        # 根据条件分支处理后续逻辑。
        if not callable(getattr(stock_table, "upsert_sse_stocks", None)):
            raise TypeError(
                f"Table {self.STOCK_LIST_TABLE!r} must provide upsert_sse_stocks()."
            )
        # 根据条件分支处理后续逻辑。
        if self.STOCK_DAILY_TABLE not in stock_db.tables:
            stock_db.register_table(
                self.STOCK_DAILY_TABLE,
                TableStockDailyBarEntity(stock_db),
            )
        daily_table = stock_db.table(self.STOCK_DAILY_TABLE)
        # 根据条件分支处理后续逻辑。
        if not callable(getattr(daily_table, "upsert_sina_bars", None)):
            raise TypeError(
                f"Table {self.STOCK_DAILY_TABLE!r} must provide upsert_sina_bars()."
            )

    def _init_runtime_state(self) -> None:
        """初始化任务注册表、任务引擎、重载线程控制对象与运行状态。"""
        # event_handler 保存事件类型到回调的映射；task_registry 保存触发器到任务实例的映射。
        self.event_handler: dict[str, Callable[[EventMeta], None]] = {}
        self.task_registry: dict[str, tuple[TaskMeta, ...]] = {}
        self._task_pair: frozenset[tuple[str, str]] = frozenset()
        # EventEngine 执行已注册任务，并将任务返回值包装成结果事件发布。
        self._task_engine = EventEngine(
            bus=self.event_bus,
            event_expiration_seconds=self.EVENT_EXPIRATION_SECONDS,
        )
        # 锁保护任务清单切换；停止事件用于结束后台重载线程。
        self._task_registry_lock = threading.RLock()
        self._task_registry_stop = threading.Event()
        self._task_registry_thread: threading.Thread | None = None
        # 只有启动后才处理事件，关闭时会先将状态置为 False。
        self.status = False

    def register_default_handlers(self) -> None:
        """登记 WebsiteAgent 完成事件与 TaskMeta 结果事件两条数据接收路径。"""
        self._register_bus_handlers()

    @staticmethod
    def _resolve_path(path: str | Path | None, default_name: str) -> Path:
        """返回调用方指定的路径；未指定时使用 src 目录下的默认配置文件。"""
        # 根据条件分支处理后续逻辑。
        if path is not None:
            return Path(path)
        return Path(__file__).parents[1] / default_name

    def _connect_databases(self, config_path: Path) -> tuple[str, dict[str, MySQLDB]]:
        """按配置创建并连接全部数据库；任一失败时关闭已建立的连接。

        数据库名来自 JSON，连接凭据由 MySQLMeta 从环境变量读取。
        """
        # 初始化局部状态：准备本函数执行所需的变量。
        stock_db_name, database_name_list = self._load_database_config(config_path)
        mysql_db: dict[str, MySQLDB] = {}
        # 捕获并处理本代码段可能出现的异常。
        try:
            # 通过循环遍历或重复处理相关数据。
            for database_name in database_name_list:
                database = MySQLDB(
                    host=None,
                    port=None,
                    user=None,                    password=None,
                    database=database_name,
                )
                database.connect()
                mysql_db[database_name] = database
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception:
            # 通过循环遍历或重复处理相关数据。
            for database in mysql_db.values():
                database.close()
            raise
        return stock_db_name, mysql_db

    def _load_database_config(self, config_path: Path) -> tuple[str, tuple[str, ...]]:

        """读取数据库名配置，返回股票库名与需要连接的数据库名列表。"""
        # 捕获并处理本代码段可能出现的异常。
        try:
            config = json.loads(config_path.read_text(encoding="utf-8"))
        # 针对异常类型执行恢复、记录或清理操作。
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"Invalid DataAgent database config {config_path}.") from error
        # 根据条件分支处理后续逻辑。
        if not isinstance(config, dict):
            raise ValueError(f"{config_path} must contain a JSON object.")

        # 初始化局部状态：准备本函数执行所需的变量。
        stock_db_name = config.get("stock_db_name")
        database_name_list = config.get("mysql_dbs")
        # 根据条件分支处理后续逻辑。
        if not isinstance(stock_db_name, str) or not stock_db_name.strip():
            raise ValueError("stock_db_name must be a non-empty string.")
        # 根据条件分支处理后续逻辑。
        if not isinstance(database_name_list, list) or not database_name_list:
            raise ValueError("mysql_dbs must be a non-empty list of database names.")
        # 根据条件分支处理后续逻辑。
        if any(not isinstance(name, str) or not name.strip() for name in database_name_list):
            raise ValueError("mysql_dbs must contain only non-empty strings.")
        # 根据条件分支处理后续逻辑。
        if len(set(database_name_list)) != len(database_name_list):
            raise ValueError("mysql_dbs must not contain duplicate database names.")
        # 根据条件分支处理后续逻辑。
        if stock_db_name not in database_name_list:
            raise ValueError(
                f"Stock database {stock_db_name!r} is not present in mysql_dbs."
            )
        return stock_db_name, tuple(database_name_list)

    def register_event(
        self,
        event_type: str,
        handler: Callable[[EventMeta], None],
    ) -> None:
        """登记事件类型对应的回调，供本地通配分发使用。"""
        # 校验事件键与回调，避免空键、非函数或覆盖既有处理器。
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("event_type must be a non-empty string.")
        # 根据条件分支处理后续逻辑。
        if not callable(handler):
            raise TypeError("handler must be callable.")
        # 根据条件分支处理后续逻辑。
        if event_type in self.event_handler:
            raise ValueError(f"Event handler already registered for {event_type!r}.")
        # 初始化局部状态：准备本函数执行所需的变量。
        self.event_handler[event_type] = handler

    def _register_bus_handlers(self) -> None:
        """把稳定的 handler 键绑定到实现函数，供 Redis 路由配置引用。"""
        # RedisEventBus 使用 data-event.json 将事件类型映射到这些键。
        register_handler = getattr(self.event_bus, "register_handler", None)
        # 根据条件分支处理后续逻辑。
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

        # 内存事件总线没有 JSON 路由注册接口，改用通配订阅进行本地分发。
        self.event_bus.subscribe("*", self._dispatch_event)

    def _dispatch_event(self, event: EventMeta) -> None:
        """本地事件总线的分发入口：先执行专用处理器，再尝试触发任务。"""
        # 根据条件分支处理后续逻辑。
        if not self.status:
            return
        # 内存事件总线不使用 JSON handler 键，直接按事件类型查找回调。
        handler = self.event_handler.get(event.event_type)
        # 根据条件分支处理后续逻辑。
        if handler is not None:
            handler(event)
        self._dispatch_registered_tasks(event)

    def _on_task_finished(self, event: EventMeta) -> None:
        """处理 WebsiteAgent 股票列表完成事件和新浪历史日线事件。

        Args:
            event: 携带 task_type、source 及任务结果的完成事件。
        """
        # 关闭期间忽略新回调，防止数据库连接清理后仍有写入。
        if not self.status:
            return
        # 此处理器兼容原始 WebsiteAgent 结果格式。
        event_data = event.event_data
        # 根据条件分支处理后续逻辑。
        if not isinstance(event_data, dict):
            raise ValueError("data.task.finished requires dictionary event_data.")
        task_type = event_data.get("task_type")
        source = event_data.get("source")
        # WebsiteAgent 的兼容格式直接携带 SSE 原始 rows，写入股票列表表。
        if task_type == self.STOCK_LIST_TASK and source == self.STOCK_LIST_SOURCE:
            row = event_data.get("rows")
            # 根据条件分支处理后续逻辑。
            if not isinstance(row, list):
                raise ValueError("SSE symbol-list completion requires a rows list.")

            stock_db = self.mysql_dbs[self.stock_db_name]
            stock_table = stock_db.table(self.STOCK_LIST_TABLE)
            stock_table.upsert_sse_stocks(row)
            return
        # 仅处理指定来源的历史日线任务，其余完成事件不属于此处理器职责。
        if task_type != self.HISTORICAL_KLINE_TASK or source != self.SINA_SOURCE:
            return
        row = event_data.get("rows")
        # 根据条件分支处理后续逻辑。
        if not isinstance(row, list):
            raise ValueError("Sina historical K-line completion requires a rows list.")

        stock_db = self.mysql_dbs[self.stock_db_name]
        daily_table = stock_db.table(self.STOCK_DAILY_TABLE)
        affected_row = daily_table.upsert_sina_bars(row)
        logger.info(
            f"Received {len(row)} Sina daily bars; upserted {affected_row} rows."
        )

    def _on_stock_data_get_finished(self, event: EventMeta) -> None:
        """校验并保存 TaskMeta 发布的规范化 SSE 股票列表。

        Args:
            event: ``data.stocklist.finish`` 结果事件，含表名和股票列表。
        """
        # 关闭期间拒绝处理，避免代理关闭后继续访问数据库。
        if not self.status:
            return
        # 验证载荷顶层格式、目标表名和股票列表类型。
        event_data = event.event_data
        # 根据条件分支处理后续逻辑。
        if not isinstance(event_data, dict):
            raise ValueError(
                f"{self.STOCK_LIST_RESULT_EVENT} requires dictionary event_data."
            )
        table_name = event_data.get("table_name")
        # 根据条件分支处理后续逻辑。
        if table_name != self.STOCK_LIST_TABLE:
            raise ValueError(
                f"{self.STOCK_LIST_RESULT_EVENT} requires "
                f"table_name={self.STOCK_LIST_TABLE!r}."
            )
        result_stock = event_data.get("stock_list")
        # 根据条件分支处理后续逻辑。
        if not isinstance(result_stock, list):
            raise ValueError(
                f"{self.STOCK_LIST_RESULT_EVENT} requires a stock_list list."
            )

        # 将任务结果字段映射为表操作对象所需的行字段；具体校验由表层负责。
        result_row: list[dict[str, object]] = []
        # 通过循环遍历或重复处理相关数据。
        for stock in result_stock:
            # 根据条件分支处理后续逻辑。
            if not isinstance(stock, dict):
                raise ValueError(
                    f"Each {self.STOCK_LIST_RESULT_EVENT} stock must be an object."
                )
            result_row.append(
                {
                    "code": stock.get("code"),
                    "name": stock.get("name"),
                    "exchange": "SH",
                    "list_date": stock.get("publish_date"),
                }
            )

        # 通过登记的表操作对象写入，不在事件层拼接 SQL。
        stock_db = self.mysql_dbs[self.stock_db_name]
        stock_table = stock_db.table(table_name)
        affected_row = stock_table.upsert_sse_stocks(result_row)
        logger.info(
            f"Received {len(result_row)} SSE stock records from "
            f"{self.STOCK_LIST_RESULT_EVENT}; "
            f"upserted {affected_row} rows."
        )

    def _read_task_triggers(
        self,
    ) -> tuple[dict[str, list[str]], list[tuple[str, str]]]:
        """读取并验证任务配置，返回按任务分组的 trigger 与去重后的配对列表。

        Raises:
            OSError: 配置文件不可读时抛出。
            ValueError: 配置结构、事件类型或任务类定义不合法时抛出。
        """
        # 初始化局部状态：准备本函数执行所需的变量。
        registry_data = json.loads(self.task_registry_path.read_text(encoding="utf-8"))
        # 根据条件分支处理后续逻辑。
        if not isinstance(registry_data, list):
            raise ValueError("DataAgent task registry must be a JSON array.")

        # 按任务类收集触发器，同时记录唯一配对，避免配置重复触发同一任务。
        task_trigger: dict[str, list[str]] = {}
        unique_pair: list[tuple[str, str]] = []
        seen_pair: set[tuple[str, str]] = set()
        # 通过循环遍历或重复处理相关数据。
        for index, entry in enumerate(registry_data):
            # 根据条件分支处理后续逻辑。
            if not isinstance(entry, dict):
                raise ValueError(f"Task registry entry {index} must be an object.")
            trigger = entry.get("trigger")
            task_name = entry.get("task")
            # 根据条件分支处理后续逻辑。
            if not isinstance(trigger, str) or not trigger.strip():
                raise ValueError(
                    f"Task registry entry {index} requires a non-empty trigger."
                )
            # 根据条件分支处理后续逻辑。
            if not isinstance(task_name, str) or not task_name.strip():
                raise ValueError(
                    f"Task registry entry {index} requires a non-empty task name."
                )
            # 事件名必须符合统一格式；任务只能来自 data_agent.tasks 的导出类。
            EventMeta.validate_event_type(trigger)
            task_class: Any = getattr(tasks, task_name, None)
            # 根据条件分支处理后续逻辑。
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
            # 根据条件分支处理后续逻辑。
            if pair in seen_pair:
                continue
            seen_pair.add(pair)
            unique_pair.append(pair)
            task_trigger.setdefault(task_name, []).append(trigger)
        return task_trigger, unique_pair

    def reload_task(self) -> None:
        """重新加载 trigger 与 TaskMeta 子类的配对配置。

        Raises:
            OSError: 配置文件不可读时抛出。
            ValueError: 配置结构、事件类型或任务类定义不合法时抛出。
        """
        # 先完整读取并验证任务与 trigger 数据，失败时不覆盖当前有效任务清单。
        task_trigger, unique_pair = self._read_task_triggers()
        seen_pair = set(unique_pair)

        # 使用新引擎构建完整任务映射，完成后再整体替换当前运行配置。
        engine = EventEngine(
            bus=self.event_bus,
            event_expiration_seconds=self.EVENT_EXPIRATION_SECONDS,
        )
        task_by_name: dict[str, TaskMeta] = {}
        # 通过循环遍历或重复处理相关数据。
        for task_name, trigger_list in task_trigger.items():
            task_class = getattr(tasks, task_name)
            task_instance = task_class(trigger_list)
            # EventEngine 在收到匹配 trigger 的事件时调用任务的 run()。
            engine.register_task(task_instance)
            task_by_name[task_name] = task_instance

        trigger_task: dict[str, list[TaskMeta]] = {}
        # 通过循环遍历或重复处理相关数据。
        for trigger, task_name in unique_pair:
            trigger_task.setdefault(trigger, []).append(task_by_name[task_name])

        # 使用上下文管理器安全管理资源与生命周期。
        with self._task_registry_lock:
            # 持锁原子切换，避免事件消费者读到新旧配置混合的中间状态。
            previous_pair = self._task_pair
            updated_pair = frozenset(seen_pair)
            self._task_engine = engine
            self.task_registry = {
                trigger: tuple(task)
                for trigger, task in trigger_task.items()
            }
            self._task_pair = updated_pair

        added_pair = updated_pair - previous_pair
        removed_pair = previous_pair - updated_pair
        # 根据条件分支处理后续逻辑。
        if added_pair or removed_pair:
            # 通过循环遍历或重复处理相关数据。
            for trigger, task_name in sorted(added_pair):
                logger.info(
                    f"Updated DataAgent task registry: added task "
                    f"{task_name!r} for trigger {trigger!r}."
                )
            # 通过循环遍历或重复处理相关数据。
            for trigger, task_name in sorted(removed_pair):
                logger.info(
                    f"Updated DataAgent task registry: removed task "
                    f"{task_name!r} for trigger {trigger!r}."
                )
        else:
            logger.info(
                f"DataAgent task registry unchanged; "
                f"{len(updated_pair)} task pair(s) loaded from "
                f"{self.task_registry_path}."
            )

    def _dispatch_registered_tasks(self, event: EventMeta) -> None:
        """若事件类型命中任务清单，则交由 EventEngine 执行对应任务。"""
        # 根据条件分支处理后续逻辑。
        if not self.status:
            return
        # 锁内仅检查映射并取得引擎引用，任务运行放在锁外避免阻塞配置重载。
        with self._task_registry_lock:
            # 根据条件分支处理后续逻辑。
            if event.event_type not in self.task_registry:
                return
            engine = self._task_engine
        # 通过 EventEngine 匹配 trigger 并调用 TaskMeta.run()，随后发布任务结果。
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
        """后台定期重载任务配置；配置错误时保留最近一次有效映射。"""
        # 通过循环遍历或重复处理相关数据。
        while not self._task_registry_stop.wait(
            _TASK_REGISTRY_POLL_INTERVAL_SECONDS
        ):
            # 根据条件分支处理后续逻辑。
            if not self.status:
                return
            # 捕获并处理本代码段可能出现的异常。
            try:
                self.reload_task()
            # 针对异常类型执行恢复、记录或清理操作。
            except (OSError, json.JSONDecodeError, TypeError, ValueError):
                logger.exception(
                    f"Failed to reload DataAgent task registry "
                    f"{self.task_registry_path}; retaining the last valid mapping."
                )

    def start(self) -> None:
        """立即加载任务配置，然后启动 Redis 消费和配置重载线程。"""
        # 根据条件分支处理后续逻辑。
        if self.status:
            return

        # 启动前同步加载，保证事件消费者开始工作前任务映射已就绪。
        self.reload_task()
        # 捕获并处理本代码段可能出现的异常。
        try:
            # RedisEventBus.start() 会启动 Stream 消费者及其路由配置重载线程。
            self.event_bus.start()
            self.status = True
            # DataAgent 自己的任务配置线程每 600 秒刷新任务映射。
            self._task_registry_stop.clear()
            self._task_registry_thread = threading.Thread(
                target=self._poll_task_registry,
                name="hermes-data-agent-task-registry",
                daemon=True,
            )
            self._task_registry_thread.start()
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception:
            # 部分启动失败时尽力停止已启动线程，恢复未运行状态后继续抛错。
            logger.exception("Failed to start DataAgent workers.")
            # 根据条件分支处理后续逻辑。
            if self._task_registry_thread is not None:
                self._task_registry_stop.set()
                self._task_registry_thread.join(timeout=2)
                self._task_registry_thread = None
            # 捕获并处理本代码段可能出现的异常。
            try:
                # 根据条件分支处理后续逻辑。
                if self.status:
                    self.event_bus.stop()
            finally:
                self.status = False
            raise

    def close(self) -> None:
        """停止事件处理与配置重载线程，再关闭代理管理的数据库连接。"""
        # 先禁止回调写入，再停止后台工作，避免关闭过程中出现新任务。
        self.status = False
        cleanup_error: list[Exception] = []
        self._task_registry_stop.set()
        # 根据条件分支处理后续逻辑。
        if self._task_registry_thread is not None:
            self._task_registry_thread.join(timeout=2)
            # 根据条件分支处理后续逻辑。
            if self._task_registry_thread.is_alive():
                error = RuntimeError("DataAgent task registry worker did not stop.")
                logger.error(str(error))
                cleanup_error.append(error)

        # 停止 Redis Stream 消费，防止关闭连接后继续接收事件。
        try:
            self.event_bus.stop()
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception as error:
            logger.exception("Failed to stop the DataAgent event consumer.")
            cleanup_error.append(error)

        # 同一数据库对象可能以多个键登记，按对象身份确保只关闭一次。
        closed_database_id: set[int] = set()
        # 通过循环遍历或重复处理相关数据。
        for database in self.mysql_dbs.values():
            # 根据条件分支处理后续逻辑。
            if id(database) not in closed_database_id:
                # 捕获并处理本代码段可能出现的异常。
                try:
                    database.close()
                # 针对异常类型执行恢复、记录或清理操作。
                except Exception as error:
                    logger.exception("Failed to close a DataAgent database.")
                    cleanup_error.append(error)
                closed_database_id.add(id(database))
        # 根据条件分支处理后续逻辑。
        if cleanup_error:
            # 汇总清理错误并保留首个异常作为原因，避免失败被静默忽略。
            raise RuntimeError("DataAgent cleanup completed with errors.") from (
                cleanup_error[0]
            )


__all__ = ["DataAgent"]
