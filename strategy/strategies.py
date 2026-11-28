"""不依赖未来数据的日线基线策略信号。"""

import numpy as np
import pandas as pd

from .models import validate_ohlcv


def buy_and_hold_signal(data: pd.DataFrame) -> pd.Series:
    """生成买入持有的长仓信号。

    Args:
        data: 日线 OHLCV 数据。

    Returns:
        收盘信号，首个交易日建立 100% 多头仓位。
    """
    validated = validate_ohlcv(data)
    return pd.Series(1.0, index=validated.index, name="signal")


def moving_average_trend_signal(
    data: pd.DataFrame,
    fast_window: int = 20,
    slow_window: int = 50,
) -> pd.Series:
    """以双移动平均线关系生成 0/1 趋势仓位信号。

    Args:
        data: 日线 OHLCV 数据。
        fast_window: 短期均线窗口。
        slow_window: 长期均线窗口，须大于 fast_window。

    Returns:
        仅使用当日收盘及更早价格计算的信号序列。

    Raises:
        ValueError: 窗口长度非法。
    """
    if fast_window <= 0 or slow_window <= fast_window:
        raise ValueError("窗口必须为正数且 slow_window 大于 fast_window")
    validated = validate_ohlcv(data)
    close = validated["close"]
    fast = close.rolling(fast_window, min_periods=fast_window).mean()
    slow = close.rolling(slow_window, min_periods=slow_window).mean()
    return (fast > slow).fillna(False).astype(float).rename("signal")


def rsi_mean_reversion_signal(
    data: pd.DataFrame,
    window: int = 14,
    entry_threshold: float = 30.0,
    exit_threshold: float = 50.0,
) -> pd.Series:
    """以 RSI 超卖入场、均值回归退出生成长仓信号。

    Args:
        data: 日线 OHLCV 数据。
        window: RSI 计算窗口。
        entry_threshold: 空仓时 RSI 低于该阈值才入场。
        exit_threshold: 持仓时 RSI 高于该阈值后退出。

    Returns:
        状态化的 0/1 信号序列，RSI 仅使用当前和过去收盘价。

    Raises:
        ValueError: 参数范围非法。
    """
    if window <= 0:
        raise ValueError("window 必须为正数")
    if not 0 <= entry_threshold < exit_threshold <= 100:
        raise ValueError("阈值须满足 0 <= entry_threshold < exit_threshold <= 100")

    validated = validate_ohlcv(data)
    change = validated["close"].diff()
    gain = change.clip(lower=0).ewm(alpha=1 / window, min_periods=window).mean()
    loss = -change.clip(upper=0).ewm(alpha=1 / window, min_periods=window).mean()
    relative_strength = gain / loss.replace(0, np.nan)
    rsi = 100 - 100 / (1 + relative_strength)
    rsi = rsi.where(loss.ne(0), 100.0)
    rsi = rsi.where(gain.ne(0), 0.0)

    positions = np.zeros(len(validated), dtype=float)
    holding = False
    for index, value in enumerate(rsi):
        if not np.isfinite(value):
            continue
        if not holding and value <= entry_threshold:
            holding = True
        elif holding and value >= exit_threshold:
            holding = False
        positions[index] = float(holding)
    return pd.Series(positions, index=validated.index, name="signal")
