"""Redis Stream event transport with legacy Pub/Sub and List compatibility."""

import json
import math
import threading
from collections import defaultdict
from collections.abc import Callable, Mapping
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING

from basic_utils.logging import get_logger

from .event import EventMeta
from .event_format_error import EventFormatError

if TYPE_CHECKING:
    from redis import Redis
    from redis.client import PubSub


logger = get_logger(__name__)
_STREAM_NAME = "ChannelA"
_DEAD_LETTER_STREAM = f"{_STREAM_NAME}:dead-letter"
_EXPIRATION_STREAMS_KEY = "hermes:event-expiration-streams"
_APPEND_WITH_EXPIRY_SCRIPT = """
local entry_id = redis.call('XADD', KEYS[1], '*', unpack(ARGV, 2))
redis.call('ZADD', KEYS[2], ARGV[1], entry_id)
redis.call('SADD', KEYS[3], KEYS[1])
return entry_id
"""
_DELETE_EXPIRED_SCRIPT = """
local deleted_total = 0
local stream_names = redis.call('SMEMBERS', KEYS[1])
for _, stream_name in ipairs(stream_names) do
    local index_key = stream_name .. ':expiration-index'
    local entry_ids = redis.call(
        'ZRANGEBYSCORE', index_key, '-inf', ARGV[1], 'LIMIT', 0, ARGV[2]
    )
    if #entry_ids > 0 then
        local groups = redis.pcall('XINFO', 'GROUPS', stream_name)
        if type(groups) == 'table' and groups.err == nil then
            for _, group_info in ipairs(groups) do
                local group_name = nil
                for index = 1, #group_info, 2 do
                    if group_info[index] == 'name' then
                        group_name = group_info[index + 1]
                        break
                    end
                end
                if group_name ~= nil then
                    redis.pcall('XACK', stream_name, group_name, unpack(entry_ids))
                end
            end
        end
        deleted_total = deleted_total + redis.call(
            'XDEL', stream_name, unpack(entry_ids)
        )
        redis.call('ZREM', index_key, unpack(entry_ids))
    end
end
return deleted_total
"""
_EXPIRATION_POLL_INTERVAL_SECONDS = 1
_EXPIRATION_BATCH_SIZE = 100

StreamFields = Mapping[str, str | bytes | int | float]
StreamMessageFields = Mapping[str | bytes, str | bytes | int | float]
StreamEntries = list[
    tuple[str | bytes, list[tuple[str | bytes, StreamMessageFields]]]
]


class RedisEventBus:
    """Redis Stream event bus with a JSON-backed module registration table."""

    STREAM_NAME = _STREAM_NAME
    DEAD_LETTER_STREAM = _DEAD_LETTER_STREAM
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
        self.stream_name = stream_name
        self.consumer_stream_name = (
            consumer_stream_name if consumer_stream_name is not None else stream_name
        )
        self.dead_letter_stream = f"{self.consumer_stream_name}:dead-letter"
        self.STREAM_NAME = self.stream_name
        self.DEAD_LETTER_STREAM = self.dead_letter_stream

    def _initialize_registration_config(
        self,
        redis_client: "Redis",
        consumer_group: str | None,
        reg_file: str | Path | None,
        poll_interval: float,
    ) -> None:
        """Set up Redis and event-handler registration state."""
        self._redis = redis_client
        self._consumer_group = consumer_group
        self._registration_file = (
            Path(reg_file) if reg_file is not None else None
        )
        self._poll_interval = poll_interval
        self._handlers: dict[str, list[Callable[[EventMeta], None]]] = defaultdict(list)
        self._declared_handlers: dict[str, Callable[[EventMeta], None]] = {}
        self._registry: dict[str, str] = {}
        self._registry_lock = threading.RLock()

    def _initialize_worker_state(self) -> None:
        """Create the thread and stop-event state used by bus workers."""
        self._listener_thread: threading.Thread | None = None
        self._listener_stop = threading.Event()
        self._pubsub: "PubSub | None" = None
        self._stream_thread: threading.Thread | None = None
        self._registry_thread: threading.Thread | None = None
        self._stream_stop = threading.Event()
        self._expiration_stop = threading.Event()
        self._expiration_lock = threading.Lock()
        self._expiration_thread: threading.Thread | None = None

    def close(self) -> None:
        """Stop all bus workers and close the underlying Redis client."""
        try:
            self.stop()
        finally:
            self._expiration_stop.set()
            if self._expiration_thread is not None:
                self._expiration_thread.join(timeout=2)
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
        expires_at = self._expiration_timestamp(fields)
        if expires_at is None:
            return self._redis.xadd(stream_name, fields)

        self._ensure_expiration_worker()
        script_args: list[str | bytes | int | float] = [str(expires_at)]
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
        if not isinstance(entry_id, (str, bytes)):
            raise RuntimeError(
                "Redis returned an invalid Stream entry ID after atomic append."
            )
        return entry_id

    def enqueue(self, queue_name: str, event: EventMeta) -> None:
        """不推荐：通过 Redis List 持久化任务，仅为旧代码兼容保留。"""
        self._redis.lpush(self._queue_key(queue_name), event.to_json())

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
        if not isinstance(handler_key, str) or not handler_key.strip():
            raise ValueError("handler_key must be a non-empty string.")
        if not callable(handler):
            raise TypeError("handler must be callable.")
        with self._registry_lock:
            if handler_key in self._declared_handlers:
                raise ValueError(f"Handler key {handler_key!r} is already registered.")
            self._declared_handlers[handler_key] = handler

    def start(self) -> None:
        """Start the Stream consumer and periodic JSON registration reload.

        Raises:
            RuntimeError: If the consumer group or registration file is missing.
        """
        if not self._consumer_group:
            raise RuntimeError("consumer_group must be set before starting the bus.")
        if self._registration_file is None:
            raise RuntimeError("registration_file must be set before starting the bus.")
        self._ensure_expiration_worker()
        if (
            self._stream_thread is not None
            and self._stream_thread.is_alive()
        ):
            return

        self._reload_registry()
        try:
            self._redis.xgroup_create(
                self.consumer_stream_name,
                self._consumer_group,
                id="0",
                mkstream=True,
            )
        except Exception as error:
            if "BUSYGROUP" not in str(error):
                raise
            logger.debug(
                f"Redis consumer group {self._consumer_group!r} already exists."
            )

        self._stream_stop.clear()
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
        started_threads: list[threading.Thread] = []
        try:
            for thread in (self._registry_thread, self._stream_thread):
                thread.start()
                started_threads.append(thread)
        except Exception:
            self._stream_stop.set()
            for thread in started_threads:
                thread.join(timeout=2)
            self._stream_thread = None
            self._registry_thread = None
            raise

    def stop(self) -> None:
        """Stop the Stream consumer, registry poller, and legacy listener."""
        self._stream_stop.set()
        current_thread = threading.current_thread()
        for thread in (self._stream_thread, self._registry_thread):
            if thread is not None and thread is not current_thread:
                thread.join(timeout=2)
                if thread.is_alive():
                    logger.error(
                        f"Event bus worker {thread.name!r} did not stop in time."
                    )
        if self._stream_thread is not None and not self._stream_thread.is_alive():
            self._stream_thread = None
        if (
            self._registry_thread is not None
            and not self._registry_thread.is_alive()
        ):
            self._registry_thread = None
        self.stop_listener()

    def _ensure_expiration_worker(self) -> None:
        with self._expiration_lock:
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
        while not self._expiration_stop.wait(
            _EXPIRATION_POLL_INTERVAL_SECONDS
        ):
            try:
                deleted_total = 0
                while not self._expiration_stop.is_set():
                    deleted = self._redis.eval(
                        _DELETE_EXPIRED_SCRIPT,
                        1,
                        _EXPIRATION_STREAMS_KEY,
                        self._now_ms(),
                        _EXPIRATION_BATCH_SIZE,
                    )
                    if not isinstance(deleted, int):
                        raise RuntimeError(
                            "Redis returned an invalid expired-entry count."
                        )
                    deleted_total += deleted
                    if deleted < _EXPIRATION_BATCH_SIZE:
                        break
                if deleted_total > 0:
                    logger.debug(
                        f"Deleted {deleted_total} expired event(s) from "
                        "registered event streams."
                    )
            except Exception:
                if not self._expiration_stop.is_set():
                    logger.exception(
                        f"Failed to delete expired events from "
                        f"Stream {self.consumer_stream_name!r}; retrying."
                    )

    def _reload_registry(self) -> None:
        """Replace event routes after validating exact and optional wildcard keys."""
        if self._registration_file is None:
            return
        try:
            registration_data = json.loads(
                self._registration_file.read_text(encoding="utf-8")
            )
            if not isinstance(registration_data, dict):
                raise ValueError("Event registration JSON must be an object.")

            registry: dict[str, str] = {}
            for event_type, handler_key in registration_data.items():
                if event_type != "*":
                    EventMeta.validate_event_type(event_type)
                if not isinstance(handler_key, str) or not handler_key.strip():
                    raise ValueError(
                        f"Handler key for event {event_type!r} must be a "
                        "non-empty string."
                    )
                registry[event_type] = handler_key
        except (OSError, json.JSONDecodeError, TypeError, ValueError):
            logger.exception(
                f"Failed to load event registration file {self._registration_file}."
            )
            return

        with self._registry_lock:
            self._registry = registry

    def _poll_registry(self) -> None:
        """Periodically reload event registrations until the bus stops."""
        while not self._stream_stop.wait(self._poll_interval):
            self._reload_registry()

    def _consume_stream(self) -> None:
        """Read, dispatch, and acknowledge events from this module's group."""
        if self._consumer_group is None:
            return
        while not self._stream_stop.is_set():
            try:
                entries = self._read_group_entries("0")
                entries.extend(self._read_group_entries(">"))

                has_failed_handler = False
                for entry_id, fields in entries:
                    if self._stream_stop.is_set():
                        return
                    if self._dispatch_stream_entry(entry_id, fields):
                        acknowledged = self._redis.xack(
                            self.consumer_stream_name,
                            self._consumer_group,
                            entry_id,
                        )
                        if acknowledged == 0:
                            logger.warning(
                                f"Redis did not acknowledge Stream entry {entry_id!r}."
                            )
                    else:
                        has_failed_handler = True

                if has_failed_handler:
                    self._stream_stop.wait(1)
            except Exception:
                if not self._stream_stop.is_set():
                    logger.exception(
                        f"Redis Stream consumer for group "
                        f"{self._consumer_group!r} failed; retrying."
                    )
                    self._stream_stop.wait(1)

    def _read_group_entries(
        self,
        last_id: str,
    ) -> list[tuple[str | bytes, StreamMessageFields]]:
        """Read pending or new entries for this consumer group."""
        if self._consumer_group is None:
            return []
        batches = self._redis.xreadgroup(
            self._consumer_group,
            self._consumer_group,
            {self.consumer_stream_name: last_id},
            count=self._READ_BATCH_SIZE,
            block=self._READ_BLOCK_MILLISECONDS if last_id == ">" else None,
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
    ) -> bool:
        """Dispatch one entry and return whether it may be acknowledged."""
        try:
            event = EventMeta.from_envelope(self._decode_stream_fields(fields))
        except (UnicodeDecodeError, TypeError, EventFormatError) as error:
            self._write_dead_letter(entry_id, fields, error)
            logger.error(
                f"Invalid EventMeta in Redis Stream entry {entry_id!r}; "
                f"copied to {self.dead_letter_stream!r}; "
                f"format_error={type(error).__name__}."
            )
            return True

        if event.expires_at is not None and event.expires_at <= self._now_ms():
            logger.info(
                f"Skipped expired event {event.event_id!r} from "
                f"Stream {self.consumer_stream_name!r}."
            )
            return True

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
            return True

        may_acknowledge = True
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
                    f"event_type={event.event_type!r}; entry remains pending."
                )
                may_acknowledge = False
        return may_acknowledge

    def _write_dead_letter(
        self,
        entry_id: str | bytes,
        fields: StreamMessageFields,
        error: Exception,
    ) -> None:
        """Copy an invalid event to the dead-letter stream before acknowledging."""
        dead_letter_fields: dict[str, str | bytes | int | float] = {}
        for field_key, value in fields.items():
            normalized_key = (
                field_key.decode("utf-8", errors="replace")
                if isinstance(field_key, bytes)
                else field_key
            )
            dead_letter_fields[normalized_key] = value
        dead_letter_fields["original_stream_id"] = self._decode_stream_value(entry_id)
        dead_letter_fields["error"] = type(error).__name__
        try:
            self._redis.xadd(self.dead_letter_stream, dead_letter_fields)
        except Exception:
            logger.exception(
                f"Failed to copy invalid Stream entry {entry_id!r} to dead-letter."
            )
            raise

    def _listen(self) -> None:
        """Consume Redis message events until the listener is stopped."""
        if self._pubsub is None:
            return
        try:
            for message in self._pubsub.listen():
                if self._listener_stop.is_set():
                    return
                if message.get("type") != "message":
                    continue
                payload = message.get("data")
                if not isinstance(payload, (str, bytes)):
                    logger.warning("Ignored Redis event with non-text payload.")
                    continue
                self.dispatch(payload)
        except Exception:
            if not self._listener_stop.is_set():
                logger.exception("Redis event listener stopped unexpectedly.")

    @staticmethod
    def _queue_key(queue_name: str) -> str:
        """Return a validated Redis task queue key."""
        if not isinstance(queue_name, str) or not queue_name.strip():
            raise ValueError("queue_name must be a non-empty string.")
        return f"queue:{queue_name.strip()}"

    @staticmethod
    def _expiration_index_key(stream_name: str) -> str:
        """Build the sorted-set key used to schedule Stream entry expiration."""
        return f"{stream_name}:expiration-index"

    @staticmethod
    def _expiration_timestamp(
        fields: Mapping[str | bytes, str | bytes | int | float],
    ) -> int | None:
        """Read and validate an optional UTC expiration timestamp from Stream fields."""
        raw_expiration = next(
            (
                value
                for key, value in fields.items()
                if RedisEventBus._decode_stream_key(key) == "expires_at"
            ),
            None,
        )
        if raw_expiration is None:
            return None
        try:
            expires_at = int(RedisEventBus._decode_stream_value(raw_expiration))
        except (TypeError, ValueError) as error:
            raise ValueError(
                "expires_at must be a valid millisecond Unix timestamp."
            ) from error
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
        return value.decode("utf-8") if isinstance(value, bytes) else str(value)


