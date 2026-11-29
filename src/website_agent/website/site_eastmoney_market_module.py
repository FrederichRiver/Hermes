"""Eastmoney gold and foreign-exchange daily price client."""

# 导入模块运行所需的依赖与公共类型。
from collections.abc import Mapping
from datetime import date
import json
import re
from typing import Any

from website_agent.http_utils.client import HttpClient
from website_agent.website.agent import BaseSite


# 模块级状态初始化：集中声明配置、常量或缓存。
EASTMONEY_MARKET_KLINE_API_URL = (
    "https://push2his.eastmoney.com/api/qt/stock/kline/get"
)
_EASTMONEY_MARKET_FIELDS = "f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61"
_GOLD_SECURITY_IDS = {"XAU": "122.XAU"}
_FOREX_SECURITY_IDS = {
    "USDCNH": "133.USDCNH",
    "EURUSD": "133.EURUSD",
    "USDJPY": "133.USDJPY",
}


def parse_eastmoney_market_daily_klines(
    text: str,
    instrument_type: str,
    instrument_code: str,
) -> list[dict[str, str]]:
    """Parse Eastmoney daily K-lines for a gold or foreign-exchange instrument."""
    # 捕获并处理本代码段可能出现的异常。
    try:
        response = json.loads(text)
    # 针对异常类型执行恢复、记录或清理操作。
    except json.JSONDecodeError as exc:
        raise ValueError("Eastmoney response is not valid JSON.") from exc

    # 根据条件分支处理后续逻辑。
    if not isinstance(response, Mapping):
        raise ValueError("Eastmoney response must be a JSON object.")
    # 初始化局部状态：准备本函数执行所需的变量。
    result_data = response.get("data")
    # 根据条件分支处理后续逻辑。
    if not isinstance(result_data, Mapping):
        raise ValueError(f"Eastmoney returned no data for {instrument_code}.")
    result_name = result_data.get("name")
    result_klines = result_data.get("klines")
    # 根据条件分支处理后续逻辑。
    if not isinstance(result_name, str) or not result_name:
        raise ValueError(f"Eastmoney returned no name for {instrument_code}.")
    # 根据条件分支处理后续逻辑。
    if not isinstance(result_klines, list) or not result_klines:
        raise ValueError(f"Eastmoney returned no daily K-line for {instrument_code}.")

    records = []
    # 通过循环遍历或重复处理相关数据。
    for result_kline in result_klines:
        # 根据条件分支处理后续逻辑。
        if not isinstance(result_kline, str):
            raise ValueError(f"Eastmoney returned an invalid K-line for {instrument_code}.")
        values = result_kline.split(",")
        # 根据条件分支处理后续逻辑。
        if len(values) != 11:
            raise ValueError(f"Eastmoney returned an incomplete K-line for {instrument_code}.")
        (
            trade_date,
            open_price,
            close_price,
            high_price,
            low_price,
            volume,
            amount,
            amplitude,
            change_percent,
            price_change,
            turnover_rate,
        ) = values
        # 根据条件分支处理后续逻辑。
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", trade_date):
            raise ValueError(
                f"Eastmoney returned an invalid trade date for {instrument_code}."
            )
        records.append(
            {
                "instrument_type": instrument_type,
                "instrument_code": instrument_code,
                "instrument_name": result_name,
                "trade_date": trade_date,
                "open": open_price,
                "high": high_price,
                "low": low_price,
                "close": close_price,
                "volume": volume,
                "amount": amount,
                "amplitude": amplitude,
                "change_percent": change_percent,
                "price_change": price_change,
                "turnover_rate": turnover_rate,
            }
        )
    return records


class EastmoneyMarketSiteClient(BaseSite):
    """Fetch normalized daily gold and foreign-exchange prices from Eastmoney."""

    # 类级状态声明：定义该类型共享的字段、枚举或常量。
    name = "eastmoney-market"
    priority = 50

    def __init__(
        self,
        config: Any | None = None,
        http_clients: list[HttpClient] | None = None,
        **client_options: Any,
    ) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        super().__init__(config, http_clients, **client_options)

    def supports(self, task_type: str) -> bool:
        """supports：执行对应的业务操作并返回处理结果。"""
        return task_type in {"gold_daily", "forex_daily"}

    def request_url(self, task: Any) -> str:
        """request_url：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if task.task_type not in {"gold_daily", "forex_daily"}:
            raise ValueError(f"Unsupported market task type: {task.task_type!r}")
        return EASTMONEY_MARKET_KLINE_API_URL

    def fetch(self, task: Any) -> list[dict[str, str]]:
        """fetch：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        params = task.params
        start_date = _coerce_task_date(params.get("start_date"), "start_date")
        end_date = _coerce_task_date(params.get("end_date"), "end_date")
        # 根据条件分支处理后续逻辑。
        if task.task_type == "gold_daily":
            return self.fetch_gold_daily_prices(
                symbol=params.get("symbol", "XAU"),
                start_date=start_date,
                end_date=end_date,
            )
        # 根据条件分支处理后续逻辑。
        if task.task_type == "forex_daily":
            return self.fetch_forex_daily_prices(
                currency_pair=params.get("currency_pair", "USDCNH"),
                start_date=start_date,
                end_date=end_date,
            )
        raise ValueError(f"Unsupported market task type: {task.task_type!r}")

    def fetch_gold_daily_prices(
        self,
        symbol: str = "XAU",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, str]]:
        """Fetch gold/US-dollar daily prices for an optional inclusive range."""
        # 初始化局部状态：准备本函数执行所需的变量。
        normalized_symbol = symbol.upper()
        security_id = _GOLD_SECURITY_IDS.get(normalized_symbol)
        # 根据条件分支处理后续逻辑。
        if security_id is None:
            raise ValueError(f"Unsupported Eastmoney gold symbol: {symbol!r}")
        return self._fetch_daily_prices(
            security_id,
            "gold",
            normalized_symbol,
            start_date,
            end_date,
        )

    def fetch_forex_daily_prices(
        self,
        currency_pair: str = "USDCNH",
        start_date: date | None = None,
        end_date: date | None = None,
    ) -> list[dict[str, str]]:
        """Fetch foreign-exchange daily prices for an optional inclusive range."""
        # 初始化局部状态：准备本函数执行所需的变量。
        normalized_pair = currency_pair.upper()
        security_id = _FOREX_SECURITY_IDS.get(normalized_pair)
        # 根据条件分支处理后续逻辑。
        if security_id is None:
            raise ValueError(
                f"Unsupported Eastmoney foreign-exchange pair: {currency_pair!r}"
            )
        return self._fetch_daily_prices(
            security_id,
            "forex",
            normalized_pair,
            start_date,
            end_date,
        )

    def _fetch_daily_prices(
        self,
        security_id: str,
        instrument_type: str,
        instrument_code: str,
        start_date: date | None,
        end_date: date | None,
    ) -> list[dict[str, str]]:
        """Fetch and parse daily prices for a configured Eastmoney security."""
        # 根据条件分支处理后续逻辑。
        if (start_date is None) != (end_date is None):
            raise ValueError("start_date and end_date must be provided together.")
        # 根据条件分支处理后续逻辑。
        if start_date is not None:
            # 根据条件分支处理后续逻辑。
            if not isinstance(start_date, date) or not isinstance(end_date, date):
                raise ValueError("start_date and end_date must be date instances.")
            # 根据条件分支处理后续逻辑。
            if start_date > end_date:
                raise ValueError("start_date must not be after end_date.")

        # 初始化局部状态：准备本函数执行所需的变量。
        parameters = {
            "secid": security_id,
            "fields1": "f1,f2,f3,f4,f5,f6",
            "fields2": _EASTMONEY_MARKET_FIELDS,
            "klt": "101",
            "fqt": "1",
            "end": "20500101",
            "lmt": "1" if start_date is None else "10000",
        }
        # 根据条件分支处理后续逻辑。
        if start_date is not None:
            parameters["beg"] = start_date.strftime("%Y%m%d")
            parameters["end"] = end_date.strftime("%Y%m%d")

        response = self._http_clients[0].get(
            EASTMONEY_MARKET_KLINE_API_URL,
            params=parameters,
        )
        return parse_eastmoney_market_daily_klines(
            response.text,
            instrument_type,
            instrument_code,
        )


def _coerce_task_date(value: Any, name: str) -> date | None:
    """_coerce_task_date：执行对应的业务操作并返回处理结果。"""
    # 根据条件分支处理后续逻辑。
    if value is None or isinstance(value, date):
        return value
    # 根据条件分支处理后续逻辑。
    if isinstance(value, str):
        # 捕获并处理本代码段可能出现的异常。
        try:
            return date.fromisoformat(value)
        # 针对异常类型执行恢复、记录或清理操作。
        except ValueError as exc:
            raise ValueError(f"{name} must be an ISO date.") from exc
    raise ValueError(f"{name} must be a date or ISO date string.")
