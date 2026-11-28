"""基于历史训练区间的单资产日线基线生成器。"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .models import MarketDataError, validate_ohlcv


@dataclass(frozen=True)
class GeneratorConfig(object):
    """单资产生成器配置。

    Attributes:
        cutoff: 拟合数据允许包含的最后日期。
        seed: 随机数种子，用于可重现生成。
        tick_size: 合成 OHLC 价格的最小变动单位。
        price_floor: 合成价格下限。
        initial_price: 生成路径的起始收盘价。
        annualization: 年化交易日数。
    """

    cutoff: str | pd.Timestamp
    seed: int = 0
    tick_size: float = 0.01
    price_floor: float = 0.01
    initial_price: float = 100.0
    annualization: int = 252


class UnivariateMarketGenerator(object):
    """拟合稳健 AR(1)-GARCH(1,1) 近似并生成日线 OHLCV。"""

    def __init__(self, config: GeneratorConfig) -> None:
        """创建生成器。

        Args:
            config: 截止日期、种子及价格约束配置。
        """
        self.config = config
        self.cutoff = pd.Timestamp(config.cutoff)
        if self.cutoff.tzinfo is not None:
            self.cutoff = self.cutoff.tz_convert(None)
        if config.seed < 0:
            raise ValueError("seed 不得为负数")
        if config.tick_size <= 0 or config.price_floor <= 0:
            raise ValueError("tick_size 和 price_floor 必须大于零")
        if config.initial_price < config.price_floor:
            raise ValueError("initial_price 不得低于 price_floor")
        if config.annualization <= 0:
            raise ValueError("annualization 必须为正数")
        self._fitted = False

    def fit(self, data: pd.DataFrame) -> UnivariateMarketGenerator:
        """仅用 cutoff 当日及之前的行情估计生成参数。

        Args:
            data: OHLCV 历史数据；cutoff 后的行会被排除。

        Returns:
            已拟合的生成器实例。

        Raises:
            MarketDataError: cutoff 前有效样本不足或收益率退化。
        """
        validated = validate_ohlcv(data)
        training = validated.loc[validated["date"] <= self.cutoff]
        if len(training) < 20:
            raise MarketDataError("cutoff 之前至少需要 20 根行情用于拟合")

        log_returns = np.log(training["close"].to_numpy(dtype=float))
        returns = np.diff(log_returns)
        if returns.size < 19 or not np.isfinite(returns).all():
            raise MarketDataError("训练收益不足或包含非有限值")

        self._mu = float(np.median(returns))
        centered = returns - self._mu
        lagged = centered[:-1]
        current = centered[1:]
        denominator = float(np.dot(lagged, lagged))
        self._phi = (
            float(np.dot(lagged, current) / denominator) if denominator > 0 else 0.0
        )
        self._phi = float(np.clip(self._phi, -0.95, 0.95))
        innovations = current - self._phi * lagged
        if innovations.size == 0:
            innovations = centered
        self._innovation_scale = float(
            np.median(np.abs(innovations - np.median(innovations))) * 1.4826
        )
        if self._innovation_scale <= np.finfo(float).eps:
            self._innovation_scale = float(np.std(innovations, ddof=1))
        if not np.isfinite(self._innovation_scale) or self._innovation_scale <= 0:
            raise MarketDataError("訓練收益波動不足，無法拟合生成器")

        squared = np.square(centered)
        volatility_lag = squared[:-1]
        volatility_current = squared[1:]
        volatility_denominator = float(np.dot(volatility_lag, volatility_lag))
        persistence = (
            float(np.dot(volatility_lag, volatility_current) / volatility_denominator)
            if volatility_denominator > 0
            else 0.0
        )
        self._garch_alpha = float(np.clip(persistence * 0.15, 0.02, 0.12))
        self._garch_beta = float(np.clip(0.94 - self._garch_alpha, 0.75, 0.94))
        if self._garch_alpha + self._garch_beta >= 0.995:
            self._garch_beta = 0.995 - self._garch_alpha

        self._range_ratio = float(
            np.median(
                (training["high"] - training["low"]).to_numpy(dtype=float)
                / training["close"].to_numpy(dtype=float)
            )
        )
        self._volume_median = float(np.median(training["volume"].to_numpy(dtype=float)))
        self._volume_scale = float(
            np.median(
                np.abs(
                    training["volume"].to_numpy(dtype=float) - self._volume_median
                )
            )
        )
        if "turnover" in training.columns:
            self._turnover_ratio = float(
                np.median(
                    training["turnover"].to_numpy(dtype=float)
                    / training["close"].to_numpy(dtype=float)
                )
            )
        else:
            self._turnover_ratio = 1.0
        self._last_return = float(centered[-1])
        self._last_variance = float(max(np.var(centered), self._innovation_scale**2))
        self._fitted = True
        return self

    def generate(self, path_count: int, steps: int) -> list[pd.DataFrame]:
        """生成若干条不对应真实标的的合成日线。

        Args:
            path_count: 路径条数，必须为正数。
            steps: 每条路径的日线长度，必须为正数。

        Returns:
            包含合成 OHLCV、波动率 regime、停牌和可交易标记的路径。

        Raises:
            RuntimeError: 尚未拟合。
            ValueError: 路径数或长度非法。
        """
        if not self._fitted:
            raise RuntimeError("生成前必须先调用 fit()")
        if path_count <= 0 or steps <= 0:
            raise ValueError("path_count 和 steps 必须为正数")

        random = np.random.default_rng(self.config.seed)
        paths: list[pd.DataFrame] = []
        dates = pd.bdate_range(self.cutoff + pd.Timedelta(days=1), periods=steps)
        for path_index in range(path_count):
            returns = np.empty(steps, dtype=float)
            variances = np.empty(steps, dtype=float)
            previous_return = self._last_return
            previous_variance = self._last_variance
            for step_index in range(steps):
                variance = (
                    self._innovation_scale**2
                    + self._garch_alpha * previous_return**2
                    + self._garch_beta * previous_variance
                )
                variance = max(variance, np.finfo(float).tiny)
                innovation = random.standard_t(df=7) / np.sqrt(7 / 5)
                current_return = (
                    self._mu
                    + self._phi * previous_return
                    + np.sqrt(variance) * innovation
                )
                returns[step_index] = current_return
                variances[step_index] = variance
                previous_return = current_return - self._mu
                previous_variance = variance

            closes = np.maximum(
                self.config.price_floor,
                self.config.initial_price
                * np.exp(np.cumsum(returns)),
            )
            opens = np.r_[self.config.initial_price, closes[:-1]]
            daily_range = np.maximum(
                self.config.tick_size,
                closes
                * self._range_ratio
                * np.sqrt(variances)
                / max(self._innovation_scale, np.finfo(float).eps),
            )
            high = np.maximum(opens, closes) + daily_range / 2
            low = np.maximum(
                self.config.price_floor,
                np.minimum(opens, closes) - daily_range / 2,
            )
            opens = self._round_to_tick(opens)
            high = np.maximum(self._round_to_tick(high), np.maximum(opens, closes))
            low = np.minimum(self._round_to_tick(low), np.minimum(opens, closes))
            low = np.maximum(low, self.config.price_floor)

            volume = self._volume_median * np.exp(
                np.clip(
                    0.25 * np.abs(returns) / max(self._innovation_scale, 1e-8)
                    + random.normal(0.0, 0.2, steps),
                    -3.0,
                    3.0,
                )
            )
            if self._volume_scale > 0:
                volume += random.normal(0.0, self._volume_scale * 0.1, steps)
            volume = np.maximum(0.0, np.rint(volume))
            halted = volume == 0
            volatility_cutoff = float(np.quantile(np.sqrt(variances), 0.8))
            regime = np.where(np.sqrt(variances) >= volatility_cutoff, "crisis", "range")

            paths.append(
                pd.DataFrame(
                    {
                        "date": dates,
                        "open": opens,
                        "high": high,
                        "low": low,
                        "close": self._round_to_tick(closes),
                        "volume": volume,
                        "turnover": volume
                        * closes
                        * max(self._turnover_ratio, 0.0),
                        "return": returns,
                        "volatility": np.sqrt(variances),
                        "regime": regime,
                        "halted": halted,
                        "tradable": ~halted,
                        "scenario_id": f"base-{path_index:04d}",
                    }
                )
            )
        return paths

    def _round_to_tick(self, values: np.ndarray) -> np.ndarray:
        """将价格向最近 tick 取整。"""
        rounded = np.rint(values / self.config.tick_size) * self.config.tick_size
        return np.maximum(self.config.price_floor, rounded)
