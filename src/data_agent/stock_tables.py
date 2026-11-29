"""stock_tables 模块：实现 stock_tables 相关的业务功能、数据处理与公共接口。"""
# 导入模块运行所需的依赖与公共类型。
from dataclasses import asdict, fields
from collections.abc import Mapping, Sequence
from datetime import date
from decimal import Decimal, InvalidOperation
import math
import re
from typing import Any, Dict, List, Type

from basic_utils.logging import get_logger

from .mysql_meta import MySQLMeta
from .models import StockDailyBar, TableStockList
from .mysql_table import TableStockDaily, TableStockList as TableStockListSchema

# 模块级状态初始化：集中声明配置、常量或缓存。
logger = get_logger(__name__)


class MySQLTableWrapper:
    """Composition-based table wrapper that uses MySQLMeta for DB operations.

    Provides: insert, bulk_insert, select, update, delete. Works from a dataclass model.
    """

    def __init__(self, table_name: str, model: Type[Any], meta: MySQLMeta):
        """__init__：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        self._meta = meta
        self._table_name = table_name
        self._model = model
        # derive columns from dataclass fields (exclude id)
        self._columns = [f.name for f in fields(model) if f.name != "id"]

    @property
    def table_name(self) -> str:
        """table_name：执行对应的业务操作并返回处理结果。"""
        return self._table_name

    @property
    def model(self) -> Type[Any]:
        """model：执行对应的业务操作并返回处理结果。"""
        return self._model

    def _row_to_dict(self, row: Any) -> Dict[str, Any]:
        """_row_to_dict：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        d = asdict(row)
        # remove id if None
        return {k: v for k, v in d.items() if k in self._columns}

    def bulk_insert(self, rows: List[Any]) -> int:
        """bulk_insert：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if not rows:
            return 0
        # 初始化局部状态：准备本函数执行所需的变量。
        cols = ", ".join(f"`{c}`" for c in self._columns)
        placeholders = ", ".join(["%s"] * len(self._columns))
        sql = f"INSERT INTO `{self._table_name}` ({cols}) VALUES ({placeholders})"
        total = 0
        # 使用上下文管理器安全管理资源与生命周期。
        with self._meta.transaction():
            # 通过循环遍历或重复处理相关数据。
            for r in rows:
                d = self._row_to_dict(r)
                params = tuple(d[c] for c in self._columns)
                cnt = self._meta.execute(sql, params, commit=False)
                total += max(0, cnt)
        return total

    def insert(self, row: Any) -> int:
        """insert：执行对应的业务操作并返回处理结果。"""
        return self.bulk_insert([row])

    def select(self, **conds) -> List[Any]:
        """select：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if conds:
            # 通过循环遍历或重复处理相关数据。
            for k in conds.keys():
                # 根据条件分支处理后续逻辑。
                if k not in self._columns:
                    raise ValueError(f"Condition field not in columns: {k}")
            where = " AND ".join(f"`{k}`=%s" for k in conds.keys())
            sql = f"SELECT * FROM `{self._table_name}` WHERE {where}"
            params = tuple(conds[k] for k in conds.keys())
        else:
            sql = f"SELECT * FROM `{self._table_name}`"
            params = ()
        # 初始化局部状态：准备本函数执行所需的变量。
        rows = self._meta.query(sql, params)
        result = []
        # 通过循环遍历或重复处理相关数据。
        for r in rows:
            # Convert dates if necessary left as-is; assume DB driver returns proper types
            result.append(self._model(**r))
        return result

    def update(self, row: Any, **conds) -> int:
        """update：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if not conds:
            raise ValueError("Update requires conds to locate rows")
        # 通过循环遍历或重复处理相关数据。
        for k in conds.keys():
            # 根据条件分支处理后续逻辑。
            if k not in self._columns and k != "id":
                raise ValueError(f"Condition field not allowed: {k}")
        # 初始化局部状态：准备本函数执行所需的变量。
        d = self._row_to_dict(row)
        set_clause = ", ".join(f"`{k}`=%s" for k in d.keys())
        where = " AND ".join(f"`{k}`=%s" for k in conds.keys())
        sql = f"UPDATE `{self._table_name}` SET {set_clause} WHERE {where}"
        params = tuple(d[k] for k in d.keys()) + tuple(conds[k] for k in conds.keys())
        return self._meta.execute(sql, params)

    def delete(self, **conds) -> int:
        """delete：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if not conds:
            raise ValueError("Delete requires conds")
        # 通过循环遍历或重复处理相关数据。
        for k in conds.keys():
            # 根据条件分支处理后续逻辑。
            if k not in self._columns and k != "id":
                raise ValueError(f"Condition field not allowed: {k}")
        # 初始化局部状态：准备本函数执行所需的变量。
        where = " AND ".join(f"`{k}`=%s" for k in conds.keys())
        sql = f"DELETE FROM `{self._table_name}` WHERE {where}"
        params = tuple(conds[k] for k in conds.keys())
        return self._meta.execute(sql, params)


class TableStockListEntity(MySQLTableWrapper):
    """Persist normalized exchange listing JSON in the ``stock_list`` table."""

    def __init__(self, meta: MySQLMeta) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        super().__init__(TableStockListSchema.Meta.db_table, TableStockList, meta)

    def upsert_sse_stocks(
        self,
        records: Sequence[Mapping[str, object]],
        update_date: date | None = None,
    ) -> int:
        """Validate, normalize, and atomically upsert exchange listing records.

        Args:
            records: JSON objects with ``code``, ``name``, and optional
                ``exchange``, ``short_name``, and ``list_date`` fields.
            update_date: Date to store in the ``update_date`` column. Defaults
                to the current local date.

        Returns:
            The total affected row count reported by MySQL.

        Raises:
            ValueError: A record contains invalid listing data.
        """
        # 初始化局部状态：准备本函数执行所需的变量。
        effective_update_date = update_date or date.today()
        normalized_records = [
            self.normalize_sse_record(record, effective_update_date)
            for record in records
        ]
        # 根据条件分支处理后续逻辑。
        if not normalized_records:
            return 0

        columns = self._columns
        placeholders = ", ".join(["%s"] * len(columns))
        column_sql = ", ".join(f"`{column}`" for column in columns)
        update_sql = ", ".join(
            f"`{column}` = VALUES(`{column}`)"
            for column in columns
            if column != "stock_code"
        )
        sql = (
            f"INSERT INTO `{self._table_name}` ({column_sql}) "
            f"VALUES ({placeholders}) "
            f"ON DUPLICATE KEY UPDATE {update_sql}"
        )

        affected_rows = 0
        # 使用上下文管理器安全管理资源与生命周期。
        with self._meta.transaction():
            # 通过循环遍历或重复处理相关数据。
            for row in normalized_records:
                row_values = self._row_to_dict(row)
                params = tuple(row_values[column] for column in columns)
                affected_rows += max(
                    0,
                    self._meta.execute(sql, params, commit=False),
                )
        return affected_rows

    @staticmethod
    def normalize_sse_record(
        record: Mapping[str, object],
        update_date: date,
    ) -> TableStockList:
        """Convert one exchange listing JSON object to the stock-index model."""
        # 根据条件分支处理后续逻辑。
        if not isinstance(record, Mapping):
            raise ValueError("Each stock listing must be a JSON object.")

        # 初始化局部状态：准备本函数执行所需的变量。
        code = record.get("code")
        exchange = record.get("exchange", "SH")
        supported_exchanges = {"SH", "SZ", "BZ", "US", "HK"}
        # 根据条件分支处理后续逻辑。
        if not isinstance(exchange, str) or exchange.strip().upper() not in supported_exchanges:
            raise ValueError(f"Invalid stock exchange: {exchange!r}")
        exchange_code = exchange.strip().upper()
        # 根据条件分支处理后续逻辑。
        if not isinstance(code, str) or not TableStockListEntity._is_valid_code(
            code,
            exchange_code,
        ):
            raise ValueError(f"Invalid {exchange_code} stock code: {code!r}")

        name = record.get("name")
        # 根据条件分支处理后续逻辑。
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"Missing SSE stock name for code {code}.")
        stock_name = name.strip()
        stock_code = f"{exchange_code}{code.upper()}"

        short_name = record.get("short_name", stock_name)
        # 根据条件分支处理后续逻辑。
        if not isinstance(short_name, str) or not short_name.strip():
            short_name = stock_name
        short_name = short_name.strip()

        # 根据条件分支处理后续逻辑。
        if len(short_name) > 10:
            logger.warning(f"Truncating short_name for {stock_code} to 10 characters.")
            short_name = short_name[:10]
        # 根据条件分支处理后续逻辑。
        if len(stock_name) > 20:
            logger.warning(f"Truncating stock_name for {stock_code} to 20 characters.")
            stock_name = stock_name[:20]

        return TableStockList(
            stock_code=stock_code,
            short_name=short_name,
            stock_name=stock_name,
            publish_date=TableStockListEntity._normalize_publish_date(
                record.get("list_date")
            ),
            update_date=update_date,
        )

    @staticmethod
    def _is_valid_code(code: str, exchange: str) -> bool:
        """_is_valid_code：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if exchange in {"SH", "SZ", "BZ"}:
            return re.fullmatch(r"\d{6}", code) is not None
        # 根据条件分支处理后续逻辑。
        if exchange == "US":
            return re.fullmatch(r"[A-Za-z][A-Za-z0-9.-]{0,7}", code) is not None
        return re.fullmatch(r"\d{5}", code) is not None

    @staticmethod
    def _normalize_publish_date(value: object) -> date | None:
        """_normalize_publish_date：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if value is None or value == "":
            return None
        # 根据条件分支处理后续逻辑。
        if not isinstance(value, str):
            raise ValueError(f"Invalid SSE listing date: {value!r}")

        # 捕获并处理本代码段可能出现的异常。
        try:
            return date.fromisoformat(value[:10])
        # 针对异常类型执行恢复、记录或清理操作。
        except ValueError as exc:
            raise ValueError(f"Invalid SSE listing date: {value!r}") from exc


class TableStockDailyBarEntity(MySQLTableWrapper):
    """校验并事务性 upsert ``stock_daily`` 日线记录。"""

    def __init__(self, meta: MySQLMeta) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        super().__init__(TableStockDaily.Meta.db_table, StockDailyBar, meta)

    def upsert_sina_bars(
        self,
        records: Sequence[Mapping[str, object]],
    ) -> int:
        """Validate, normalize, and atomically upsert Sina daily bars."""
        # 根据条件分支处理后续逻辑。
        if isinstance(records, (str, bytes)) or not isinstance(records, Sequence):
            raise ValueError("Sina daily bars must be a sequence of JSON objects.")
        # 初始化局部状态：准备本函数执行所需的变量。
        normalized_records = [
            self.normalize_sina_bar(record)
            for record in records
        ]
        # 根据条件分支处理后续逻辑。
        if not normalized_records:
            return 0

        columns = self._columns
        placeholders = ", ".join(["%s"] * len(columns))
        column_sql = ", ".join(f"`{column}`" for column in columns)
        update_sql = ", ".join(
            f"`{column}` = VALUES(`{column}`)"
            for column in columns
            if column not in {"symbol", "trade_date"}
        )
        sql = (
            f"INSERT INTO `{self._table_name}` ({column_sql}) "
            f"VALUES ({placeholders}) "
            f"ON DUPLICATE KEY UPDATE {update_sql}"
        )

        affected_rows = 0
        # 使用上下文管理器安全管理资源与生命周期。
        with self._meta.transaction():
            # 通过循环遍历或重复处理相关数据。
            for row in normalized_records:
                row_values = self._row_to_dict(row)
                params = tuple(row_values[column] for column in columns)
                affected_rows += max(
                    0,
                    self._meta.execute(sql, params, commit=False),
                )
        return affected_rows

    @staticmethod
    def normalize_sina_bar(record: Mapping[str, object]) -> StockDailyBar:
        """Convert one JSON daily bar into the typed storage row model."""
        # 根据条件分支处理后续逻辑。
        if not isinstance(record, Mapping):
            raise ValueError("Each Sina daily bar must be a JSON object.")

        # 初始化局部状态：准备本函数执行所需的变量。
        symbol = record.get("symbol")
        # 根据条件分支处理后续逻辑。
        if not isinstance(symbol, str) or re.fullmatch(
            r"(SH|SZ)\d{6}",
            symbol.strip().upper(),
        ) is None:
            raise ValueError(f"Invalid Sina stock symbol: {symbol!r}.")
        normalized_symbol = symbol.strip().upper()

        raw_trade_date = record.get("trade_date")
        # 根据条件分支处理后续逻辑。
        if isinstance(raw_trade_date, date):
            trade_date = raw_trade_date
        # 根据条件分支处理后续逻辑。
        elif isinstance(raw_trade_date, str):
            # 根据条件分支处理后续逻辑。
            if re.fullmatch(r"\d{4}-\d{2}-\d{2}", raw_trade_date) is None:
                raise ValueError(
                    f"Invalid trade date for {normalized_symbol}: {raw_trade_date!r}."
                )
            # 捕获并处理本代码段可能出现的异常。
            try:
                trade_date = date.fromisoformat(raw_trade_date)
            # 针对异常类型执行恢复、记录或清理操作。
            except ValueError as exc:
                raise ValueError(
                    f"Invalid trade date for {normalized_symbol}: {raw_trade_date!r}."
                ) from exc
        else:
            raise ValueError(f"Missing trade date for {normalized_symbol}.")

        def decimal_value(field_name: str) -> Decimal:
            """decimal_value：执行对应的业务操作并返回处理结果。"""
            # 初始化局部状态：准备本函数执行所需的变量。
            value = record.get(field_name)
            # 根据条件分支处理后续逻辑。
            if isinstance(value, bool) or value is None:
                raise ValueError(
                    f"Missing or invalid {field_name} for {normalized_symbol}."
                )
            # 捕获并处理本代码段可能出现的异常。
            try:
                result = Decimal(str(value))
            # 针对异常类型执行恢复、记录或清理操作。
            except (InvalidOperation, ValueError) as exc:
                raise ValueError(
                    f"Invalid {field_name} for {normalized_symbol}: {value!r}."
                ) from exc
            # 根据条件分支处理后续逻辑。
            if not result.is_finite():
                raise ValueError(
                    f"Non-finite {field_name} for {normalized_symbol}."
                )
            return result

        open_price = decimal_value("open")
        high_price = decimal_value("high")
        low_price = decimal_value("low")
        close_price = decimal_value("close")
        amount = decimal_value("amount")
        volume_decimal = decimal_value("volume")
        adj_factor = decimal_value("adj_factor")
        # 根据条件分支处理后续逻辑。
        if min(open_price, high_price, low_price, close_price, amount) < 0:
            raise ValueError(f"Negative market value for {normalized_symbol}.")
        # 根据条件分支处理后续逻辑。
        if volume_decimal < 0 or volume_decimal != volume_decimal.to_integral_value():
            raise ValueError(f"Invalid volume for {normalized_symbol}.")
        # 根据条件分支处理后续逻辑。
        if adj_factor <= 0:
            raise ValueError(f"Invalid adjustment factor for {normalized_symbol}.")
        # 根据条件分支处理后续逻辑。
        if (
            low_price > high_price
            or low_price > min(open_price, close_price)
            or high_price < max(open_price, close_price)
        ):
            raise ValueError(f"Inconsistent OHLC values for {normalized_symbol}.")

        numeric_values = (
            open_price,
            high_price,
            low_price,
            close_price,
            amount,
            adj_factor,
        )
        # 根据条件分支处理后续逻辑。
        if any(not math.isfinite(float(value)) for value in numeric_values):
            raise ValueError(f"Out-of-range market value for {normalized_symbol}.")

        return StockDailyBar(
            symbol=normalized_symbol,
            trade_date=trade_date,
            open=float(open_price),
            high=float(high_price),
            low=float(low_price),
            close=float(close_price),
            volume=int(volume_decimal),
            amount=float(amount),
            adj_factor=float(adj_factor),
        )


def make_default_tables(meta: MySQLMeta) -> dict[str, MySQLTableWrapper]:
    """make_default_tables：执行对应的业务操作并返回处理结果。"""
    return {
        "stock_daily": TableStockDailyBarEntity(meta),
        "stock_list": TableStockListEntity(meta),
    }
