# Hermes WebUI 设计与数据变量字典

## 概述

本文把用户提供的 Hermes 量化终端设计稿定义为 WebUI 的视觉与交互依据，并约定 Django 模板、Django REST Framework API 与 MySQL 的数据边界。前端继续使用原生 HTML、CSS、JavaScript；后端使用 `webui/apps/core` 提供页面数据 API，数据从数据库读取，不在界面代码中维护业务数据副本。

## 页面范围

| 页面键 | 页面名称 | 主要展示 |
|---|---|---|
| `dashboard` | 交易总览 | 账户统计、净值曲线、自选行情、持仓、信号、风控摘要 |
| `market` | 行情监控 | 指数、市场宽度、行业板块、自选行情明细 |
| `positions` | 持仓管理 | 持仓统计、资产配置、盈亏分布、持仓明细 |
| `strategy` | 策略中心 | 策略统计、策略运行状态和绩效 |
| `backtest` | 回测系统 | 回测配置、绩效指标、净值曲线和成交明细 |
| `data` | 数据中心 | 数据资产统计、数据源、同步任务、质量检查 |
| `risk` | 风控监控 | 综合评分、风险指标、事件和规则 |
| `logs` | 系统日志 | 日志统计、筛选和分页日志列表 |
| `settings` | 系统设置 | 账户、交易、通知、风控、数据源配置 |

页面导航只改变当前可见页面；页面数据通过同源 `/api/v1/workspace/` 聚合接口读取，已有 `/api/v1/` 域接口保持兼容。日志级别、模块和关键字筛选由服务端执行。API 返回 JSON，错误时返回对应 HTTP 错误状态，不将错误伪装成空数据。

## 数据边界

- 已存在的 `Account`、`Position`、`MarketQuote`、`TradingSignal`、`RiskMetric`、`NetValuePoint`、`SystemLog` 模型是账户、持仓、行情、信号、风控、净值和日志数据的来源。
- 设计稿中尚无现存模型的数据域（指数、板块、策略、回测、交易明细、数据源、同步任务、数据质量、风控事件/规则、设置）定义为独立的数据库数据变量；接口读取其持久化数据，不返回静态示例或伪造值。
- 金额以人民币元为基础数值，百分比以百分点数值表示（例如 `12.45` 表示 `12.45%`）；时间统一使用 ISO 8601 或页面格式化后的本地时间字符串。
- 业务数据输出应通过 Django 模板自动转义或 JSON 序列化，不得拼接未转义数据到 HTML。

## WebUI 数据变量定义

以下是页面/API 数据契约。复数变量为对象列表，单数变量为一个对象或汇总值；结构字段名称使用英文，含义以中文说明。新数据表建立时按此字段定义映射。

| 变量名 | 类型 / 字段 | 页面 | 定义 |
|---|---|---|---|
| `active_account` | object: `id`, `name`, `strategy_name`, `total_asset`, `available_cash`, `holding_pnl`, `capital_utilization`, `total_return_pct`, `max_drawdown_pct`, `sharpe_ratio` | 总览、持仓、设置 | 当前选中或默认激活的交易账户及账户指标。金额单位元，比例单位%。 |
| `account_list` | list of `active_account` | 总览、持仓 | 账户筛选器可选账户。 |
| `dashboard_stats` | object: `total_asset`, `available_cash`, `holding_pnl`, `capital_utilization` | 总览 | 顶部统计卡片；各项含 `value`, `change`, `change_type`, `subtitle`。 |
| `dashboard_sparklines` | object: `total_asset`, `available_cash`, `holding_pnl`, `capital_utilization`; each value is a number list | 总览 | 统计卡片迷你趋势图序列。 |
| `net_value_points` | list: `time`, `value`, `benchmark` | 总览 | 基础净值记录；策略和基准净值使用相同时间序列。 |
| `net_value_ranges` | object keyed by `1D`, `1W`, `1M`, `1Y`; each value is a list of `time`, `value`, `benchmark` points | 总览 | 各时间范围独立的数据库净值序列；每个序列至少包含两个点。 |
| `net_value_summary` | object: `cumulative_return_pct`, `annualized_return_pct`, `sharpe_ratio`, `max_drawdown_pct`, `win_rate_pct` | 总览 | 净值曲线对应的绩效摘要。 |
| `market_quotes` | list: `id`, `symbol`, `name`, `price`, `change`, `change_pct`, `volume`, `is_watching`, `has_alert`, `updated_at` | 总览、行情 | 自选行情和明细。 |
| `market_quote_details` | list: `symbol`, `amount`, `turnover_pct`, `amplitude_pct`, `sparkline` | 行情 | 成交额、换手率、振幅和迷你走势；按证券代码与行情记录关联。 |
| `position_list` | list: `id`, `account_id`, `symbol`, `name`, `side`, `quantity`, `avg_price`, `current_price`, `market_value`, `weight_pct`, `unrealized_pnl`, `unrealized_pnl_pct`, `updated_at` | 总览、持仓 | 持仓明细；支持账户过滤和分页。 |
| `position_summary` | object: `market_value`, `unrealized_pnl`, `today_pnl`, `largest_weight_pct`, `winning_count`, `losing_count`, `profit_loss_ratio` | 持仓 | 持仓页汇总卡片与盈亏概况。 |
| `asset_allocation` | list: `label`, `value`, `weight_pct`, `color` | 持仓 | 资产配置图分类；包含现金分类。 |
| `trading_signals` | list: `id`, `time_display`, `type`, `symbol`, `message`, `status`, `strategy_source`, `timestamp` | 总览 | 最近交易信号及状态。 |
| `risk_metrics` | list: `id`, `name`, `current_value`, `limit_value`, `usage_pct`, `status`, `updated_at` | 总览、风控 | 风控指标；状态为 `safe`、`warning` 或 `danger`。 |
| `risk_summary` | object: `overall_score`, `normal_count`, `warning_count`, `danger_count`, `blocked_today`, `active_alerts` | 总览、风控 | 综合风控评分、风险项计数及当日风险事件计数。 |
| `risk_events` | list: `id`, `timestamp`, `level`, `symbol`, `message`, `status` | 风控 | 风控告警、拦截和检查事件。 |
| `risk_rules` | list: `id`, `name`, `scope`, `threshold`, `action`, `is_enabled`, `trigger_count_today` | 风控 | 风控规则配置和当日触发次数。 |
| `market_indices` | list: `symbol`, `name`, `value`, `change`, `change_pct`, `previous_close`, `volume`, `updated_at`, `sparkline` | 行情 | 指数行情卡片、图表元信息和指数迷你走势。 |
| `market_chart_points` | list: `period`, `time`, `price`, `average_price`, `volume` | 行情 | 指数图表数据点；`period` 使用 `分时`、`5日`、`日K`、`周K` 之一，前端按当前选项筛选。 |
| `market_breadth` | object: `total_count`, `advancing_count`, `unchanged_count`, `declining_count` | 行情 | 全市场涨跌分布。 |
| `market_sectors` | list: `name`, `change_pct` | 行情 | 行业板块涨跌排名。 |
| `strategy_summary` | object: `running_count`, `total_count`, `today_signal_count`, `executed_signal_count`, `pending_signal_count`, `cumulative_return_pct`, `benchmark_excess_pct`, `average_sharpe_ratio` | 策略 | 策略中心汇总指标。 |
| `strategy_list` | list: `id`, `name`, `strategy_type`, `is_running`, `cumulative_return_pct`, `sharpe_ratio`, `max_drawdown_pct`, `today_signal_count` | 策略 | 策略卡片及启停状态。 |
| `backtest_config` | object: `strategy_id`, `start_date`, `end_date`, `initial_capital`, `benchmark`, `commission_rate`, `slippage_rate`, `rebalance_frequency` | 回测 | 回测参数；费率以千分数输入。 |
| `backtest_summary` | object: `cumulative_return_pct`, `annualized_return_pct`, `sharpe_ratio`, `max_drawdown_pct`, `win_rate_pct`, `trade_count` | 回测 | 最近回测的绩效指标。 |
| `backtest_net_value_points` | list: `time`, `strategy_value`, `benchmark_value` | 回测 | 回测策略和基准净值序列。 |
| `backtest_trades` | list: `trade_date`, `symbol`, `name`, `side`, `price`, `quantity`, `amount`, `commission`, `pnl` | 回测 | 最近回测成交明细。 |
| `data_summary` | object: `symbol_count`, `kline_count`, `completeness_pct`, `average_sync_delay_seconds` | 数据中心 | 数据覆盖、规模、完整度和平均延迟。 |
| `data_sources` | list: `id`, `name`, `source_type`, `status`, `latency_seconds`, `last_synced_at` | 数据中心 | 数据源连接状态及最近同步信息。 |
| `sync_tasks` | list: `id`, `name`, `status`, `progress_pct`, `processed_count`, `total_count`, `description`, `estimated_remaining_seconds` | 数据中心 | 正在运行、排队或已完成的数据同步任务。 |
| `data_quality_checks` | list: `id`, `name`, `scope`, `sample_count`, `error_count`, `pass_rate_pct`, `status`, `checked_at` | 数据中心 | 数据质量检查结果。 |
| `system_logs` | list: `id`, `timestamp`, `level`, `module`, `error_code`, `message`, `correlation_id`, `context` | 日志 | 可按级别、模块和文本过滤并分页的系统日志。 |
| `log_summary` | object: `total_count`, `recent_hour_count`, `info_count`, `warning_count`, `error_count` | 日志 | 当日及最近时段日志等级统计。 |
| `system_settings` | object: `account_name`, `strategy_name`, `benchmark`, `timezone`, `default_market`, `order_type`, `commission_rate`, `slippage_rate`, `trade_preferences`, `notification_preferences`, `risk_limits`, `data_source_preferences` | 设置 | 设置页可展示和保存的非敏感偏好。`trade_preferences` 包含 `simulation_mode`、`confirm_orders`；`notification_preferences` 包含 `trading_signals`、`risk_alerts`、`daily_report`；`risk_limits` 含单日回撤、单仓、总仓、行业敞口和日交易次数限额；`data_source_preferences` 仅含 `preferred_source`、`market`、`sync_interval_seconds`。凭据和未列入白名单的字段不会返回前端。 |

## 接口约定

现有域接口保持兼容；`GET /api/v1/workspace/` 返回页面所需的组合数据，字段名称与上述变量一致。工作区数据变量使用 `WorkspaceDataset` 数据集记录保存，缺少任何必需记录时返回 404。日志过滤使用 `log_level`、`module`、`search` 查询参数；无效日志级别返回 400。只有已被用户明确授权的写操作才提供 POST/PATCH；当前设计稿中的回测、同步和设置操作仅展示，不伪称已经提交或保存。

## 参考

- UI 设计稿：用户提供的 Hermes 量化终端 HTML 设计。
- 当前 Django 部署和 API 架构：[`webui/DEPLOY.md`](../../webui/DEPLOY.md)。
- 系统模块架构：[`docs/system-framework.md`](../system-framework.md)。
