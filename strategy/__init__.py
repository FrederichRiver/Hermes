"""隔离的日线市场仿真与策略研究工具。"""

from .backtest import BacktestConfig, BacktestResult, run_backtest
from .generator import GeneratorConfig, UnivariateMarketGenerator
from .models import DataSplit, MarketDataError, split_by_time, validate_ohlcv
from .strategies import (
    buy_and_hold_signal,
    moving_average_trend_signal,
    rsi_mean_reversion_signal,
)

__all__ = [
    "BacktestConfig",
    "BacktestResult",
    "DataSplit",
    "GeneratorConfig",
    "MarketDataError",
    "UnivariateMarketGenerator",
    "buy_and_hold_signal",
    "moving_average_trend_signal",
    "rsi_mean_reversion_signal",
    "run_backtest",
    "split_by_time",
    "validate_ohlcv",
]
