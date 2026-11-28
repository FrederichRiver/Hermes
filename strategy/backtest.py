"""日线长仓回测，信号收盘生成并于下一交易日开盘成交。"""

from dataclasses import dataclass

import numpy as np
import pandas as pd

from .models import MarketDataError, validate_ohlcv


@dataclass(frozen=True)
class BacktestConfig(object):
    """回测成本、容量和年化参数。

    Attributes:
        commission_rate: 按成交名义金额比例计的手续费。
        slippage_bps: 每次成交的单边滑点基点。
        impact_bps: 相对成交量参与率每增加一个单位的冲击成本基点。
        max_participation: 单次成交量占当日市场成交量上限。
        annualization: 年化交易日数。
        initial_capital: 初始资金。
    """

    commission_rate: float = 0.0003
    slippage_bps: float = 5.0
    impact_bps: float = 10.0
    max_participation: float = 0.05
    annualization: int = 252
    initial_capital: float = 1.0


@dataclass(frozen=True)
class BacktestResult(object):
    """逐日回测结果及汇总指标。

    Attributes:
        equity_curve: 净值、仓位、成交和成本逐日明细。
        metrics: CAGR、波动率、风险调整收益、回撤和换手等指标。
    """

    equity_curve: pd.DataFrame
    metrics: dict[str, float]


def run_backtest(
    data: pd.DataFrame,
    signal: pd.Series,
    config: BacktestConfig | None = None,
) -> BacktestResult:
    """执行长仓/空仓日线回测，不允许同日信号同日成交。

    Args:
        data: 已复权口径一致的日线 OHLCV 数据。
        signal: 每日收盘后产生的目标仓位，范围为 0 至 1。
        config: 手续费、滑点、冲击、容量和年化设置。

    Returns:
        逐日净值曲线和汇总指标。

    Raises:
        MarketDataError: 信号索引不匹配、仓位无效或配置非法。
    """
    market = validate_ohlcv(data)
    settings = config or BacktestConfig()
    if len(signal) != len(market):
        raise MarketDataError("signal 长度必须与行情行数一致")
    if not signal.index.equals(data.index):
        raise MarketDataError("signal 索引必须与原始行情索引一致")
    target_position = pd.to_numeric(signal, errors="coerce").to_numpy(dtype=float)
    if not np.isfinite(target_position).all() or (target_position < 0).any():
        raise MarketDataError("仓位信号必须为有限非负数")
    if (target_position > 1).any():
        raise MarketDataError("当前长仓回测的仓位上限为 1")
    if settings.commission_rate < 0 or settings.slippage_bps < 0:
        raise MarketDataError("手续费和滑点不得为负数")
    if settings.impact_bps < 0:
        raise MarketDataError("冲击成本不得为负数")
    if not 0 < settings.max_participation <= 1:
        raise MarketDataError("max_participation 必须在 (0, 1] 范围内")
    if settings.annualization <= 0 or settings.initial_capital <= 0:
        raise MarketDataError("annualization 和 initial_capital 必须为正数")

    count = len(market)
    positions = np.zeros(count, dtype=float)
    fills = np.zeros(count, dtype=float)
    execution_prices = np.full(count, np.nan)
    commissions = np.zeros(count, dtype=float)
    slippage_costs = np.zeros(count, dtype=float)
    impact_costs = np.zeros(count, dtype=float)
    market_open = market["open"].to_numpy(dtype=float)
    market_close = market["close"].to_numpy(dtype=float)
    volume = market["volume"].to_numpy(dtype=float)
    turnover_column = (
        market["turnover"].to_numpy(dtype=float)
        if "turnover" in market.columns
        else market_close * volume
    )

    previous_position = 0.0
    daily_returns = np.zeros(count, dtype=float)
    for index in range(count):
        desired_position = target_position[index - 1] if index > 0 else 0.0
        price_return = (
            market_close[index] / market_open[index] - 1
            if market_open[index] > 0
            else 0.0
        )
        position_after_open = previous_position
        if index > 0 and volume[index] > 0:
            requested_trade = desired_position - previous_position
            max_quantity = volume[index] * settings.max_participation
            requested_quantity = (
                abs(requested_trade) * max(turnover_column[index], 0.0)
                / market_open[index]
            )
            filled_quantity = min(requested_quantity, max_quantity)
            filled_fraction = (
                filled_quantity / requested_quantity if requested_quantity > 0 else 0.0
            )
            executed_trade = requested_trade * filled_fraction
            fills[index] = executed_trade
            position_after_open = previous_position + executed_trade
            if filled_quantity > 0:
                participation = filled_quantity / volume[index]
                one_way_cost_rate = (
                    settings.slippage_bps / 10_000
                    + settings.impact_bps / 10_000 * participation
                )
                execution_price = market_open[index] * (
                    1 + np.sign(executed_trade) * one_way_cost_rate
                )
                traded_notional = filled_quantity * market_open[index]
                execution_prices[index] = execution_price
                commissions[index] = traded_notional * settings.commission_rate
                slippage_costs[index] = (
                    traded_notional * settings.slippage_bps / 10_000
                )
                impact_costs[index] = (
                    traded_notional * settings.impact_bps / 10_000 * participation
                )

        trading_cost = (
            commissions[index] + slippage_costs[index] + impact_costs[index]
        ) / settings.initial_capital
        daily_returns[index] = position_after_open * price_return - trading_cost
        positions[index] = position_after_open
        previous_position = position_after_open

    equity = settings.initial_capital * np.cumprod(1 + daily_returns)
    if (equity <= 0).any() or not np.isfinite(equity).all():
        raise MarketDataError("回测净值发生非正数或非有限值")
    drawdown = equity / np.maximum.accumulate(equity) - 1
    elapsed_years = max(count / settings.annualization, 1 / settings.annualization)
    total_return = float(equity[-1] / settings.initial_capital - 1)
    cagr = float((equity[-1] / settings.initial_capital) ** (1 / elapsed_years) - 1)
    volatility = float(np.std(daily_returns, ddof=1) * np.sqrt(settings.annualization))
    downside = daily_returns[daily_returns < 0]
    downside_volatility = (
        float(np.sqrt(np.mean(np.square(downside))) * np.sqrt(settings.annualization))
        if downside.size
        else 0.0
    )
    sharpe = (
        float(np.mean(daily_returns) / np.std(daily_returns, ddof=1) * np.sqrt(settings.annualization))
        if count > 1 and np.std(daily_returns, ddof=1) > 0
        else 0.0
    )
    sortino = (
        float(np.mean(daily_returns) * settings.annualization / downside_volatility)
        if downside_volatility > 0
        else 0.0
    )
    max_drawdown = float(np.min(drawdown))
    turnover = float(np.sum(np.abs(fills)))
    gross_returns = positions * np.r_[
        0.0,
        market_close[1:] / market_open[1:] - 1,
    ]
    metrics = {
        "total_return": total_return,
        "cagr": cagr,
        "volatility": volatility,
        "sharpe": sharpe,
        "sortino": sortino,
        "max_drawdown": max_drawdown,
        "calmar": cagr / abs(max_drawdown) if max_drawdown < 0 else 0.0,
        "turnover": turnover,
        "gross_return": float(np.prod(1 + gross_returns) - 1),
        "net_return": total_return,
        "cost_drag": float(np.sum(commissions + slippage_costs + impact_costs)),
        "capacity_participation": settings.max_participation,
    }
    curve = pd.DataFrame(
        {
            "date": market["date"],
            "signal": target_position,
            "position": positions,
            "fill": fills,
            "exec_price": execution_prices,
            "commission_cost": commissions,
            "slippage_cost": slippage_costs,
            "impact_cost": impact_costs,
            "gross_return": gross_returns,
            "net_return": daily_returns,
            "equity": equity,
            "drawdown": drawdown,
        }
    )
    return BacktestResult(equity_curve=curve, metrics=metrics)
