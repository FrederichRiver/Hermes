"""Redis Stream event transport."""

# 导入模块运行所需的依赖与公共类型。
import json
import threading
from collections import defaultdict
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from basic_utils.logging import get_logger

from .event import EventMeta
from .event_format_error import EventFormatError

# 根据条件分支处理后续逻辑。
if TYPE_CHECKING:
    # 仅在类型检查时导入 redis，避免运行期对 redis 包的硬依赖
    # （实际的 redis 客户端由调用方创建后注入）。
    from redis import Redis


# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)

# 默认发布流名称；实例化时可通过 stream_name 覆盖。
_STREAM_NAME = "ChannelA"

# 全局集合键：记录所有"启用过期索引"的流名，供过期清理脚本遍历。
_EXPIRATION_STREAMS_KEY = "hermes:event-expiration-streams"

# 原子追加脚本：当事件带 expires_at 时，必须让"写入条目"和"登记过期索引"
# 在同一原子操作中完成，否则进程在两条命令之间崩溃会留下永远无法清理的
# 过期条目。三步语义：
#   1. XADD 把事件字段写入目标流，返回自动生成的 entry_id；
#   2. ZADD 把 entry_id 以过期时间戳（毫秒）为 score 记入该流的过期索引；
#   3. SADD 把流名登记到全局集合，让清理线程知道要扫描哪些流。
_APPEND_WITH_EXPIRY_SCRIPT = """
local entry_id = redis.call('XADD', KEYS[1], '*', unpack(ARGV, 2))
redis.call('ZADD', KEYS[2], ARGV[1], entry_id)
redis.call('SADD', KEYS[3], KEYS[1])
return entry_id
"""

# 过期清理脚本：遍历已注册的流，删除到期条目并清除过期索引。
_DELETE_EXPIRED_SCRIPT = """
local deleted_total = 0
local stream_names = redis.call('SMEMBERS', KEYS[1])
for _, stream_name in ipairs(stream_names) do
    local index_key = stream_name .. ':expiration-index'
    local entry_ids = redis.call(
        'ZRANGEBYSCORE', index_key, '-inf', ARGV[1], 'LIMIT', 0, ARGV[2]
    )
    if #entry_ids > 0 then
        deleted_total = deleted_total + redis.call(
            'XDEL', stream_name, unpack(entry_ids)
        )
        redis.call('ZREM', index_key, unpack(entry_ids))
    end
end
return deleted_total
"""

# 过期清理线程的轮询间隔（秒）与单批删除上限：批量上限用于避免一次 Lua
# 调用在大积压时长时间阻塞 Redis 主线程。
_EXPIRATION_POLL_INTERVAL_SECONDS = 1
_EXPIRATION_BATCH_SIZE = 100

# 以下类型别名描述 redis-py 在 decode_responses=False 时返回的混合形态：
# 键和值可能是 str 或 bytes；写入侧还允许 int/float（由 redis-py 序列化）。
StreamFields = Mapping[str, str | bytes | int | float]
StreamMessageFields = Mapping[str | bytes, str | bytes | int | float]
StreamEntries = list[
    tuple[str | bytes, list[tuple[str | bytes, StreamMessageFields]]]
]


class RedisEventBus:
    """Redis Stream event bus with a JSON-backed module registration table.

    Redis Stream 事件总线，带 JSON 文件的模块级注册表。

    一个实例同时承担两种角色：

    - **生产者**：通过 ``publish_stream``/``xadd`` 把事件写入
      ``stream_name`` 对应的 Redis Stream；
    - **消费者**：``start()`` 之后从 ``consumer_stream_name`` 用消费组读取
      事件，按注册表（JSON 文件映射 event_type → handler_key）派发给
      ``register_handler`` 声明的处理函数。

    消费使用 NOACK，不为消费失败自动重试；格式非法的事件进入死信流。
    """

    # 单次 XREADGROUP 拉取的最大条目数与阻塞读取的等待毫秒数。
    _READ_BATCH_SIZE = 100
    _READ_BLOCK_MILLISECONDS = 1000

    def __init__(
        self,
        redis_client: "Redis",
        *,
        stream_name: str = _STREAM_NAME,
        consumer_stream_name: str | None = None,
        consumer_group: str | None = None,
        registration_file: str | Path | None = None,
        poll_interval: float = 60,
    ) -> None:
        """Initialize a Redis event bus and its optional Stream consumer config.

        Args:
            redis_client: Configured Redis client owned by this bus.
            stream_name: Redis Stream used when publishing events.
            consumer_stream_name: Redis Stream consumed by ``start``; defaults
                to ``stream_name``.
            consumer_group: Module-specific consumer group. Required by ``start()``.
            registration_file: UTF-8 JSON mapping event types to handler keys;
                ``"*"`` optionally routes every event to a shared handler.
            poll_interval: Registration-file polling interval in seconds.

        Raises:
            ValueError: If the polling interval is invalid.
        """
        # 初始化按职责拆成三组：流命名、注册/路由状态、后台线程状态。
        self._initialize_stream_config(stream_name, consumer_stream_name)
        self._initialize_registration_config(
            redis_client,
            consumer_group,
            registration_file,
            poll_interval,
        )
        self._initialize_worker_state()

    def _initialize_stream_config(
        self,
        stream_name: str,
        consumer_stream_name: str | None,
    ) -> None:
        """Set up the publishing, consuming, and dead-letter Stream names."""
        # 初始化局部状态：准备本函数执行所需的变量。
        self.stream_name = stream_name
        # 消费流默认与发布流相同；分离二者可让本模块"发 A 流、收 B 流"。
        self.consumer_stream_name = (
            consumer_stream_name if consumer_stream_name is not None else stream_name
        )
        # 死信流跟随消费流命名，保证每个消费流都有独立的死信去向。
        self.dead_letter_stream = f"{self.consumer_stream_name}:dead-letter"

    def _initialize_registration_config(
        self,
        redis_client: "Redis",
        consumer_group: str | None,
        reg_file: str | Path | None,
        poll_interval: float,
    ) -> None:
        """Set up Redis and event-handler registration state."""
        # 初始化局部状态：准备本函数执行所需的变量。
        self._redis = redis_client
        self._consumer_group = consumer_group
        self._registration_file = (
            Path(reg_file) if reg_file is not None else None
        )
        self._poll_interval = poll_interval
        # 路由机制由两张表配合：
        # - _declared_handlers：代码侧通过 register_handler 声明
        #   "handler_key -> 可调用对象"，即"我能处理什么"；
        # - _registry：JSON 注册文件加载的 "event_type -> handler_key"，
        #   即"哪类事件交给谁"，可热更新。
        # 派发时先查路由表得到 handler_key，再到声明表取可调用对象。
        self._handlers: dict[str, list[Callable[[EventMeta], None]]] = defaultdict(list)
        self._declared_handlers: dict[str, Callable[[EventMeta], None]] = {}
        self._registry: dict[str, str] = {}
        # 注册表会被轮询线程重写、被消费线程读取，故用可重入锁保护。
        self._registry_lock = threading.RLock()

    def _initialize_worker_state(self) -> None:
        """Create the thread and stop-event state used by bus workers."""
        # Stream 消费线程与注册表轮询线程：由 start() 创建，stop() 回收。
        self._stream_thread: threading.Thread | None = None
        self._registry_thread: threading.Thread | None = None
        self._stream_stop = threading.Event()
        # 过期清理线程：独立于 start()，在首次写入带 expires_at 的事件时
        # 也会惰性启动（见 _ensure_expiration_worker）。
        self._expiration_stop = threading.Event()
        self._expiration_lock = threading.Lock()
        self._expiration_thread: threading.Thread | None = None

    def close(self) -> None:
        """Stop all bus workers and close the underlying Redis client."""
        # 停止顺序：先停消费/注册表线程（stop），再停过期清理线程，
        # 最后关闭 Redis 连接——保证线程退出前连接仍可用。
        try:
            self.stop()
        finally:
            self._expiration_stop.set()
            # 根据条件分支处理后续逻辑。
            if self._expiration_thread is not None:
                self._expiration_thread.join(timeout=2)
                # 根据条件分支处理后续逻辑。
                if self._expiration_thread.is_alive():
                    logger.error(
                        f"Event bus expiration worker for {self.stream_name!r} "
                        "did not stop in time."
                    )
            self._redis.close()

    def publish_stream(self, event: EventMeta) -> str | bytes:
        """Append an event envelope to this module's configured Stream."""
        return self.xadd(self.stream_name, event.to_envelope())

    def xadd(
        self,
        stream_name: str,
        fields: StreamFields,
    ) -> str | bytes:
        """Append fields to a Redis Stream and return the generated entry ID.

        Events containing ``expires_at`` are atomically indexed for expiration
        cleanup along with the Stream append.
        """
        # 初始化局部状态：准备本函数执行所需的变量。
        expires_at = self._expiration_timestamp(fields)
        # 根据条件分支处理后续逻辑。
        if expires_at is None:
            # 无过期需求：普通 XADD，一次命令完成。
            return self._redis.xadd(stream_name, fields)

        # 有过期需求：先确保清理线程在运行，再走原子脚本写入。
        self._ensure_expiration_worker()
        # Lua 脚本参数布局：ARGV[1] 为过期时间戳，其后是扁平化的字段键值对
        # （unpack(ARGV, 2) 从第 2 个参数开始作为 XADD 的字段列表）。
        script_args: list[str | bytes | int | float] = [str(expires_at)]
        # 通过循环遍历或重复处理相关数据。
        for field_name, value in fields.items():
            script_args.extend((field_name, value))
        entry_id = self._redis.eval(
            _APPEND_WITH_EXPIRY_SCRIPT,
            3,
            stream_name,
            self._expiration_index_key(stream_name),
            _EXPIRATION_STREAMS_KEY,
            *script_args,
        )
        # 根据条件分支处理后续逻辑。
        if not isinstance(entry_id, (str, bytes)):
            # eval 返回值类型异常说明 Redis 端行为超出预期，必须显式失败，
            # 否则调用方会拿到无法用于后续追踪的 entry_id。
            raise RuntimeError(
                "Redis returned an invalid Stream entry ID after atomic append."
            )
        return entry_id

    def register_handler(
        self,
        handler_key: str,
        handler: Callable[[EventMeta], None],
    ) -> None:
        """Declare a callable that a JSON event registration may reference.

        Args:
            handler_key: Stable key referenced by the registration JSON.
            handler: Function called for matching events.

        Raises:
            TypeError: If the handler is not callable.
            ValueError: If the key is empty or already registered.
        """
        # 根据条件分支处理后续逻辑。
        if not isinstance(handler_key, str) or not handler_key.strip():
            raise ValueError("handler_key must be a non-empty string.")
        # 根据条件分支处理后续逻辑。
        if not callable(handler):
            raise TypeError("handler must be callable.")
        # 使用上下文管理器安全管理资源与生命周期。
        with self._registry_lock:
            # 重复声明直接报错而非覆盖：handler_key 是注册 JSON 与代码之间
            # 的契约，静默覆盖会让配置指向意外的实现。
            if handler_key in self._declared_handlers:
                raise ValueError(f"Handler key {handler_key!r} is already registered.")
            self._declared_handlers[handler_key] = handler

    def start(self) -> None:
        """Start the Stream consumer and periodic JSON registration reload.

        Raises:
            RuntimeError: If the consumer group or registration file is missing.
        """
        # 根据条件分支处理后续逻辑。
        if not self._consumer_group:
            raise RuntimeError("consumer_group must be set before starting the bus.")
        # 根据条件分支处理后续逻辑。
        if self._registration_file is None:
            raise RuntimeError("registration_file must be set before starting the bus.")
        self._ensure_expiration_worker()
        # 幂等：消费线程已在运行时重复调用 start() 直接返回。
        if (
            self._stream_thread is not None
            and self._stream_thread.is_alive()
        ):
            return

        # 先加载一次注册表，保证消费线程启动时路由已就绪。
        self._reload_registry()
        # 捕获并处理本代码段可能出现的异常。
        try:
            # id="0" + mkstream=True：组从流的最早条目开始消费，流不存在时
            # 自动创建，避免启动顺序依赖。
            self._redis.xgroup_create(
                self.consumer_stream_name,
                self._consumer_group,
                id="0",
                mkstream=True,
            )
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception as error:
            # BUSYGROUP 表示组已存在（重启场景），属正常情况，降级为 debug。
            if "BUSYGROUP" not in str(error):
                raise
            logger.debug(
                f"Redis consumer group {self._consumer_group!r} already exists."
            )

        self._stream_stop.clear()
        # 初始化局部状态：准备本函数执行所需的变量。
        self._registry_thread = threading.Thread(
            target=self._poll_registry,
            name=f"hermes-registry-{self._consumer_group}",
            daemon=True,
        )
        self._stream_thread = threading.Thread(
            target=self._consume_stream,
            name=f"hermes-stream-{self._consumer_group}",
            daemon=True,
        )
        # 任一线程启动失败都要回滚：置停止位并回收已启动的线程，
        # 避免留下"半启动"状态。
        started_threads: list[threading.Thread] = []
        # 捕获并处理本代码段可能出现的异常。
        try:
            # 通过循环遍历或重复处理相关数据。
            for thread in (self._registry_thread, self._stream_thread):
                thread.start()
                started_threads.append(thread)
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception:
            self._stream_stop.set()
            # 通过循环遍历或重复处理相关数据。
            for thread in started_threads:
                thread.join(timeout=2)
            self._stream_thread = None
            self._registry_thread = None
            raise

    def stop(self) -> None:
        """Stop the Stream consumer and registry poller."""
        self._stream_stop.set()
        # 初始化局部状态：准备本函数执行所需的变量。
        current_thread = threading.current_thread()
        # 通过循环遍历或重复处理相关数据。
        for thread in (self._stream_thread, self._registry_thread):
            # 跳过当前线程：允许消费线程在自己的 handler 里调用 stop()
            # 而不至于 join 自己造成死锁。
            if thread is not None and thread is not current_thread:
                thread.join(timeout=2)
                # 根据条件分支处理后续逻辑。
                if thread.is_alive():
                    logger.error(
                        f"Event bus worker {thread.name!r} did not stop in time."
                    )
        # 只有线程确实退出后才清空引用，保证 is_alive 语义可信。
        if self._stream_thread is not None and not self._stream_thread.is_alive():
            self._stream_thread = None
        # 根据条件分支处理后续逻辑。
        if (
            self._registry_thread is not None
            and not self._registry_thread.is_alive()
        ):
            self._registry_thread = None

    def _ensure_expiration_worker(self) -> None:
        # 双检模式：锁内再次确认线程存活，避免并发首次写入时重复起线程。
        with self._expiration_lock:
            # 根据条件分支处理后续逻辑。
            if (
                self._expiration_thread is not None
                and self._expiration_thread.is_alive()
            ):
                return
            self._expiration_stop.clear()
            self._expiration_thread = threading.Thread(
                target=self._clean_expired_entries,
                name=f"hermes-expiry-{self.stream_name}",
                daemon=True,
            )
            self._expiration_thread.start()

    def _clean_expired_entries(self) -> None:
        # 注意：清理是全局语义——脚本遍历全局集合里所有注册的流，
        # 任何一个 bus 实例的清理线程都会清理所有流，而非只清自己的。
        while not self._expiration_stop.wait(
            _EXPIRATION_POLL_INTERVAL_SECONDS
        ):
            # 捕获并处理本代码段可能出现的异常。
            try:
                deleted_total = 0
                # 内层循环按批删除，直到某批删除数不足 BATCH（说明已清空）
                # 或收到停止信号，避免大积压时单次脚本执行过久。
                while not self._expiration_stop.is_set():
                    deleted = self._redis.eval(
                        _DELETE_EXPIRED_SCRIPT,
                        1,
                        _EXPIRATION_STREAMS_KEY,
                        self._now_ms(),
                        _EXPIRATION_BATCH_SIZE,
                    )
                    # 根据条件分支处理后续逻辑。
                    if not isinstance(deleted, int):
                        raise RuntimeError(
                            "Redis returned an invalid expired-entry count."
                        )
                    deleted_total += deleted
                    # 根据条件分支处理后续逻辑。
                    if deleted < _EXPIRATION_BATCH_SIZE:
                        break
                # 根据条件分支处理后续逻辑。
                if deleted_total > 0:
                    logger.debug(
                        f"Deleted {deleted_total} expired event(s) from "
                        "registered event streams."
                    )
            # 针对异常类型执行恢复、记录或清理操作。
            except Exception:
                # 清理失败不致命：记录后等下一轮重试；线程停止中则不再刷日志。
                if not self._expiration_stop.is_set():
                    logger.exception(
                        f"Failed to delete expired events from "
                        f"Stream {self.consumer_stream_name!r}; retrying."
                    )

    def _reload_registry(self) -> None:
        """Replace event routes after validating exact and optional wildcard keys."""
        # 根据条件分支处理后续逻辑。
        if self._registration_file is None:
            return
        # 捕获并处理本代码段可能出现的异常。
        try:
            registration_data = json.loads(
                self._registration_file.read_text(encoding="utf-8")
            )
            # 根据条件分支处理后续逻辑。
            if not isinstance(registration_data, dict):
                raise ValueError("Event registration JSON must be an object.")

            registry: dict[str, str] = {}
            # 通过循环遍历或重复处理相关数据。
            for event_type, handler_key in registration_data.items():
                # "*" 是合法的通配路由键，跳过三段式事件名校验。
                if event_type != "*":
                    EventMeta.validate_event_type(event_type)
                # 根据条件分支处理后续逻辑。
                if not isinstance(handler_key, str) or not handler_key.strip():
                    raise ValueError(
                        f"Handler key for event {event_type!r} must be a "
                        "non-empty string."
                    )
                registry[event_type] = handler_key
        # 针对异常类型执行恢复、记录或清理操作。
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            # 加载或校验失败时保留旧注册表：宁可沿用旧路由继续服务，
            # 也不能因一次坏配置让派发完全中断。
            logger.exception(
                f"Failed to load event registration file {self._registration_file}."
            )
            return

        # 使用上下文管理器安全管理资源与生命周期。
        with self._registry_lock:
            # 整体替换而非增量合并，保证删除的路由也能生效。
            self._registry = registry

    def _poll_registry(self) -> None:
        """Periodically reload event registrations until the bus stops."""
        # 通过循环遍历或重复处理相关数据。
        while not self._stream_stop.wait(self._poll_interval):
            self._reload_registry()

    def _consume_stream(self) -> None:
        """Read and dispatch new events from this consumer group."""
        if self._consumer_group is None:
            return
        while not self._stream_stop.is_set():
            try:
                entries = self._read_group_entries()
                for entry_id, fields in entries:
                    if self._stream_stop.is_set():
                        return
                    self._dispatch_stream_entry(entry_id, fields)
            except Exception:
                if not self._stream_stop.is_set():
                    logger.exception(
                        f"Redis Stream consumer for group "
                        f"{self._consumer_group!r} failed; retrying."
                    )
                    self._stream_stop.wait(1)

    def _read_group_entries(self) -> list[tuple[str | bytes, StreamMessageFields]]:
        """Read new entries without creating pending entries."""
        if self._consumer_group is None:
            return []
        batches = self._redis.xreadgroup(
            self._consumer_group,
            self._consumer_group,
            {self.consumer_stream_name: ">"},
            count=self._READ_BATCH_SIZE,
            block=self._READ_BLOCK_MILLISECONDS,
            noack=True,
        )
        return [
            (entry_id, fields)
            for _, stream_entries in batches or []
            for entry_id, fields in stream_entries
        ]

    def _dispatch_stream_entry(
        self,
        entry_id: str | bytes,
        fields: StreamMessageFields,
    ) -> None:
        """Dispatch one Stream entry."""
        try:
            event = EventMeta.from_envelope(self._decode_stream_fields(fields))
        except (UnicodeDecodeError, TypeError, EventFormatError) as error:
            self._write_dead_letter(entry_id, fields, error)
            logger.error(
                f"Invalid EventMeta in Redis Stream entry {entry_id!r}; "
                f"copied to {self.dead_letter_stream!r}; "
                f"format_error={type(error).__name__}."
            )
            return

        if event.expires_at is not None and event.expires_at <= self._now_ms():
            logger.info(
                f"Skipped expired event {event.event_id!r} from "
                f"Stream {self.consumer_stream_name!r}."
            )
            return

        with self._registry_lock:
            handler_keys = list(
                dict.fromkeys(
                    key
                    for key in (
                        self._registry.get(event.event_type),
                        self._registry.get("*"),
                    )
                    if key is not None
                )
            )
            handlers = [
                (handler_key, self._declared_handlers.get(handler_key))
                for handler_key in handler_keys
            ]

        if not handlers:
            return

        for handler_key, handler in handlers:
            if handler is None:
                logger.error(
                    f"No declared handler for key {handler_key!r} registered for "
                    f"event_type={event.event_type!r}."
                )
                continue
            try:
                handler(event)
            except Exception:
                logger.exception(
                    f"Event handler {handler_key!r} failed for "
                    f"event_type={event.event_type!r}; NOACK mode will not retry."
                )

    def _write_dead_letter(
        self,
        entry_id: str | bytes,
        fields: StreamMessageFields,
        error: Exception,
    ) -> None:
        """Copy an invalid event to the dead-letter stream before acknowledging."""
        # 保留原始字段（键统一规范为 str），并附加定位信息：
        # original_stream_id 指向原始条目，error 记录失败类型。
        dead_letter_fields: dict[str, str | bytes | int | float] = {}
        # 通过循环遍历或重复处理相关数据。
        for field_key, value in fields.items():
            normalized_key = (
                field_key.decode("utf-8", errors="replace")
                if isinstance(field_key, bytes)
                else field_key
            )
            dead_letter_fields[normalized_key] = value
        dead_letter_fields["original_stream_id"] = self._decode_stream_value(entry_id)
        dead_letter_fields["error"] = type(error).__name__
        # 捕获并处理本代码段可能出现的异常。
        try:
            self._redis.xadd(self.dead_letter_stream, dead_letter_fields)
        # 针对异常类型执行恢复、记录或清理操作。
        except Exception:
            logger.exception(
                f"Failed to copy invalid Stream entry {entry_id!r} to dead-letter."
            )
            raise

    @staticmethod
    def _expiration_index_key(stream_name: str) -> str:
        """Build the sorted-set key used to schedule Stream entry expiration."""
        # 每个流的过期索引是独立的 ZSET：member 为 entry_id，score 为过期毫秒。
        return f"{stream_name}:expiration-index"

    @staticmethod
    def _expiration_timestamp(
        fields: Mapping[str | bytes, str | bytes | int | float],
    ) -> int | None:
        """Read and validate an optional UTC expiration timestamp from Stream fields."""
        # 字段键可能是 bytes（redis-py decode_responses=False），需先解码再比较。
        raw_expiration = next(
            (
                value
                for key, value in fields.items()
                if RedisEventBus._decode_stream_key(key) == "expires_at"
            ),
            None,
        )
        # 根据条件分支处理后续逻辑。
        if raw_expiration is None:
            return None
        # 捕获并处理本代码段可能出现的异常。
        try:
            expires_at = int(RedisEventBus._decode_stream_value(raw_expiration))
        # 针对异常类型执行恢复、记录或清理操作。
        except (TypeError, ValueError) as error:
            raise ValueError(
                "expires_at must be a valid millisecond Unix timestamp."
            ) from error
        # 上限 10^13 毫秒约为公元 2286 年：超出此范围基本可判定为
        # 误传了秒级/微秒级时间戳或脏数据。
        if expires_at <= 0 or expires_at > 10_000_000_000_000:
            raise ValueError("expires_at must be a valid millisecond Unix timestamp.")
        return expires_at

    @staticmethod
    def _now_ms() -> int:
        """Return the current UTC time as a Unix timestamp in milliseconds."""
        return int(datetime.now(timezone.utc).timestamp() * 1000)

    @staticmethod
    def _decode_stream_fields(fields: StreamMessageFields) -> dict[str, str]:
        """Decode Redis Stream field names and values to the EventMeta wire format."""
        # 归一化为全 str 字典，与 EventMeta.from_envelope 期望的信封格式对齐。
        return {
            RedisEventBus._decode_stream_key(key): RedisEventBus._decode_stream_value(value)
            for key, value in fields.items()
        }

    @staticmethod
    def _decode_stream_key(value: str | bytes) -> str:
        """Decode one Redis Stream field name."""
        return value.decode("utf-8") if isinstance(value, bytes) else value

    @staticmethod
    def _decode_stream_value(value: str | bytes | int | float) -> str:
        """Decode or stringify one Redis Stream field value."""
        # bytes 走 UTF-8 解码；int/float 等数值类型字符串化，
        # 保证信封中所有值均为字符串。
        return value.decode("utf-8") if isinstance(value, bytes) else str(value)
