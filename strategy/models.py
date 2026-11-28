"""行情数据验证、时间切分和基础统计指标。"""

from dataclasses import dataclass
from typing import Final

import numpy as np
import pandas as pd

REQUIRED_OHLCV_COLUMNS: Final[tuple[str, ...]] = (
    "date",
    "open",
    "high",
    "low",
    "close",
    "volume",
)
NUMERIC_OHLCV_COLUMNS: Final[tuple[str, ...]] = (
    "open",
    "high",
    "low",
    "close",
    "volume",
)


class MarketDataError(ValueError):
    """行情输入违反研究数据契约时抛出。"""


@dataclass(frozen=True)
class DataSplit(object):
    """按时间顺序划分的训练、验证和测试样本。

    Attributes:
        train: 训练区间行情。
        validation: 验证区间行情。
        test: 测试区间行情。
        cutoff: 训练区间最后一个日期，供拟合器防止未来数据泄漏。
    """

    train: pd.DataFrame
    validation: pd.DataFrame
    test: pd.DataFrame
    cutoff: pd.Timestamp


def validate_ohlcv(data: pd.DataFrame) -> pd.DataFrame:
    """验证并规范化日线 OHLCV 数据。

    Args:
        data: 含有 date、open、high、low、close、volume 列的行情表。

    Returns:
        按 date 升序排列且日期标准化为 UTC-naive 的副本。

    Raises:
        MarketDataError: 缺少列、日期重复/无效，或行情数值不合法。
    """
    missing_columns = [
        column for column in REQUIRED_OHLCV_COLUMNS if column not in data.columns
    ]
    if missing_columns:
        raise MarketDataError(f"行情缺少必需列: {missing_columns}")
    if data.empty:
        raise MarketDataError("行情不能为空")

    result = data.copy()
    dates = pd.to_datetime(result["date"], errors="coerce", utc=True)
    if dates.isna().any():
        raise MarketDataError("date 包含无效值")
    result["date"] = dates.dt.tz_convert(None)
    if result["date"].duplicated().any():
        raise MarketDataError("date 不允许重复")

    for column in NUMERIC_OHLCV_COLUMNS:
        result[column] = pd.to_numeric(result[column], errors="coerce")
    numeric_values = result.loc[:, NUMERIC_OHLCV_COLUMNS].to_numpy(dtype=float)
    if not np.isfinite(numeric_values).all():
        raise MarketDataError("OHLCV 必须为有限数值")
    if (result.loc[:, ("open", "high", "low", "close")] <= 0).any().any():
        raise MarketDataError("OHLC 价格必须大于零")
    if (result["volume"] < 0).any():
        raise MarketDataError("volume 不得为负数")
    if (
        (result["high"] < result[["open", "close", "low"]].max(axis=1)).any()
        or (result["low"] > result[["open", "close", "high"]].min(axis=1)).any()
    ):
        raise MarketDataError("每行 high/low 必须覆盖 open、close 和 low/high")

    if "turnover" in result.columns:
        turnover = pd.to_numeric(result["turnover"], errors="coerce")
        if not np.isfinite(turnover.to_numpy(dtype=float)).all() or (turnover < 0).any():
            raise MarketDataError("turnover 必须为有限非负数")
        result["turnover"] = turnover

    return result.sort_values("date", kind="stable").reset_index(drop=True)


def split_by_time(
    data: pd.DataFrame,
    train_end: str | pd.Timestamp,
    validation_end: str | pd.Timestamp,
) -> DataSplit:
    """按显式日期边界划分训练、验证和测试集。

    Args:
        data: 待划分的日线行情。
        train_end: 训练集包含的最后一个日期。
        validation_end: 验证集包含的最后一个日期，必须晚于 train_end。

    Returns:
        具有非空连续时间段的 DataSplit。

    Raises:
        MarketDataError: 日期边界顺序错误或任一区间为空。
    """
    validated = validate_ohlcv(data)
    train_cutoff = pd.Timestamp(train_end)
    validation_cutoff = pd.Timestamp(validation_end)
    if train_cutoff.tzinfo is not None:
        train_cutoff = train_cutoff.tz_convert(None)
    if validation_cutoff.tzinfo is not None:
        validation_cutoff = validation_cutoff.tz_convert(None)
    if validation_cutoff <= train_cutoff:
        raise MarketDataError("validation_end 必须晚于 train_end")

    train = validated.loc[validated["date"] <= train_cutoff].copy()
    validation = validated.loc[
        (validated["date"] > train_cutoff)
        & (validated["date"] <= validation_cutoff)
    ].copy()
    test = validated.loc[validated["date"] > validation_cutoff].copy()
    if train.empty or validation.empty or test.empty:
        raise MarketDataError("train、validation、test 时间区间均须有数据")
    return DataSplit(
        train=train.reset_index(drop=True),
        validation=validation.reset_index(drop=True),
        test=test.reset_index(drop=True),
        cutoff=train["date"].iloc[-1],
    )
