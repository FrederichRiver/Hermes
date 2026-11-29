"""
Django REST Framework Views
为前端 Dashboard 各模块提供 REST API 接口
"""
from django.db.models import Q
from django.http import Http404
from django.shortcuts import render
from django.views import View
from rest_framework import generics, status
from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response
from rest_framework.views import APIView
from .models import (
    Account,
    MarketQuote,
    NetValuePoint,
    Position,
    RiskMetric,
    SystemLog,
    TradingSignal,
    WorkspaceDataset,
)
from .serializers import (
    AccountSerializer, PositionSerializer, MarketQuoteSerializer,
    TradingSignalSerializer, RiskMetricSerializer, NetValuePointSerializer,
    SystemLogSerializer,
)

class DashboardStatsAPI(APIView):
    """
    GET /api/v1/dashboard/stats/
    返回 Dashboard 顶部 4 张统计卡片数据
    """
    def get(self, request):
        # 获取主账户数据
        account = Account.objects.filter(is_active=True).first()
        if not account:
            return Response({
                'total_asset': {'value': '¥ 0.00', 'change': '+0.00%', 'type': 'neutral'},
                'available_cash': {'value': '¥ 0.00', 'change': '-0.00%', 'type': 'neutral'},
                'holding_pnl': {'value': '¥ +0.00', 'change': '+0.00%', 'type': 'neutral'},
                'capital_utilization': {'value': '0.0%', 'change': '0.0%', 'type': 'neutral'},
            })

        # 计算今日变化（简化：从账户字段直接读取）
        total_asset_change = float(account.total_return_pct)
        holding_pnl_change = float(account.holding_pnl) / float(account.total_asset) * 100 if account.total_asset else 0

        stats = {
            'total_asset': {
                'value': f"¥ {float(account.total_asset):,.2f}",
                'change': f"{total_asset_change:+.2f}%",
                'change_type': 'up' if total_asset_change >= 0 else 'down',
                'subtitle': '较昨日',
            },
            'available_cash': {
                'value': f"¥ {float(account.available_cash):,.2f}",
                'change': f"{float(account.available_cash) / float(account.total_asset) * 100:.2f}%",
                'change_type': 'neutral',
                'subtitle': '资金占比',
            },
            'holding_pnl': {
                'value': f"¥ {float(account.holding_pnl):+,.2f}",
                'change': f"{holding_pnl_change:+.2f}%",
                'change_type': 'up' if account.holding_pnl >= 0 else 'down',
                'subtitle': '累计浮动',
            },
            'capital_utilization': {
                'value': f"{float(account.capital_utilization):.1f}%",
                'change': f"{float(account.capital_utilization) - 65:.1f}%",
                'change_type': 'neutral',
                'subtitle': '目标≤80%',
            },
        }
        return Response(stats)


class PositionListAPI(generics.ListAPIView):
    """
    GET /api/v1/positions/
    返回当前持仓列表
    """
    # order by market value descending by default
    queryset = Position.objects.all().select_related('account').order_by('-market_value')
    serializer_class = PositionSerializer
    
    class StandardResultsSetPagination(PageNumberPagination):
        page_size = 20
        page_size_query_param = 'page_size'
        max_page_size = 100

    pagination_class = StandardResultsSetPagination

    def get_queryset(self):
        qs = super().get_queryset()
        account_id = self.request.query_params.get('account')
        if account_id:
            qs = qs.filter(account_id=account_id)
        return qs


class MarketQuoteListAPI(generics.ListAPIView):
    """
    GET /api/v1/quotes/
    返回自选行情列表
    """
    queryset = MarketQuote.objects.filter(is_watching=True)
    serializer_class = MarketQuoteSerializer


class TradingSignalListAPI(generics.ListAPIView):
    """
    GET /api/v1/signals/
    返回最近交易信号和日志
    """
    queryset = TradingSignal.objects.all()[:20]
    serializer_class = TradingSignalSerializer

    def get_queryset(self):
        limit = int(self.request.query_params.get('limit', 20))
        return TradingSignal.objects.all().select_related('account')[:limit]


class RiskMetricListAPI(generics.ListAPIView):
    """
    GET /api/v1/risk/
    返回风控指标监控数据
    """
    queryset = RiskMetric.objects.all()
    serializer_class = RiskMetricSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        account_id = self.request.query_params.get('account')
        if account_id:
            qs = qs.filter(account_id=account_id)
        return qs

    def list(self, request, *args, **kwargs):
        response = super().list(request, *args, **kwargs)
        # 附加综合评分
        metrics = self.get_queryset()
        total_score = 100
        for m in metrics:
            if m.status == 'warning':
                total_score -= 5
            elif m.status == 'danger':
                total_score -= 20
        response.data = {
            'metrics': response.data,
            'overall_score': max(0, total_score),
        }
        return response


class NetValueListAPI(generics.ListAPIView):
    """
    GET /api/v1/netvalue/
    返回净值曲线数据点
    """
    queryset = NetValuePoint.objects.all()
    serializer_class = NetValuePointSerializer

    def get_queryset(self):
        qs = super().get_queryset()
        account_id = self.request.query_params.get('account')
        if account_id:
            qs = qs.filter(account_id=account_id)
        return qs[:50]


class SystemLogListAPI(generics.ListAPIView):
    """
    GET /api/v1/logs/
    返回系统日志
    """
    queryset = SystemLog.objects.all()[:50]
    serializer_class = SystemLogSerializer

    def get_queryset(self):
        limit = int(self.request.query_params.get('limit', 50))
        level = self.request.query_params.get('level')
        module = self.request.query_params.get('module')
        qs = SystemLog.objects.all()
        if level:
            qs = qs.filter(level=level.upper())
        if module:
            qs = qs.filter(module__icontains=module)
        return qs[:limit]


class AccountListAPI(generics.ListAPIView):
    """
    GET /api/v1/accounts/
    返回账户列表
    """
    queryset = Account.objects.filter(is_active=True)
    serializer_class = AccountSerializer


class WorkspaceDataAPI(APIView):
    """Return all page data using the UI data-variable contract."""

    DATASET_KEYS = [
        'dashboard_sparklines',
        'net_value_ranges',
        'net_value_summary',
        'position_summary',
        'asset_allocation',
        'risk_summary',
        'risk_events',
        'risk_rules',
        'market_indices',
        'market_chart_points',
        'market_quote_details',
        'market_breadth',
        'market_sectors',
        'strategy_summary',
        'strategy_list',
        'backtest_config',
        'backtest_summary',
        'backtest_net_value_points',
        'backtest_trades',
        'data_summary',
        'data_sources',
        'sync_tasks',
        'data_quality_checks',
        'log_summary',
        'system_settings',
    ]

    def get(self, request):
        """Return the data needed by all nine UI pages.

        Args:
            request: The incoming Django REST Framework request.

        Raises:
            Http404: A required account or workspace dataset is missing.

        Returns:
            A JSON response keyed by the documented UI data-variable names.
        """
        account = Account.objects.filter(is_active=True).order_by('id').first()
        if account is None:
            raise Http404('No active trading account is available.')

        position_queryset = Position.objects.filter(account=account).order_by(
            '-market_value'
        )
        quote_queryset = MarketQuote.objects.filter(is_watching=True).order_by(
            'symbol'
        )
        signal_queryset = TradingSignal.objects.select_related('account').order_by(
            '-timestamp'
        )[:20]
        risk_queryset = RiskMetric.objects.filter(account=account).order_by('id')
        net_value_queryset = NetValuePoint.objects.filter(account=account).order_by(
            'recorded_at'
        )
        log_queryset = SystemLog.objects.order_by('-timestamp')
        log_level = request.query_params.get('log_level', '').upper()
        if log_level == 'WARN':
            log_level = 'WARNING'
        if log_level and log_level != 'ALL':
            allowed_levels = {choice[0] for choice in SystemLog.LEVEL_CHOICES}
            if log_level not in allowed_levels:
                return Response(
                    {'detail': 'Unsupported log level.'},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            log_queryset = log_queryset.filter(level=log_level)
        log_module = request.query_params.get('module', '').strip()
        if log_module and log_module != 'ALL':
            log_queryset = log_queryset.filter(module__icontains=log_module)
        log_search = request.query_params.get('search', '').strip()
        if log_search:
            log_queryset = log_queryset.filter(
                Q(message__icontains=log_search)
                | Q(module__icontains=log_search)
                | Q(error_code__icontains=log_search)
            )
        log_queryset = log_queryset[:50]

        dataset_payloads = {
            dataset.key: dataset.payload
            for dataset in WorkspaceDataset.objects.filter(key__in=self.DATASET_KEYS)
        }
        missing_keys = set(self.DATASET_KEYS) - dataset_payloads.keys()
        if missing_keys:
            raise Http404(
                f"Required workspace datasets are missing: {', '.join(sorted(missing_keys))}"
            )

        settings_payload = dataset_payloads['system_settings']
        if not isinstance(settings_payload, dict):
            return Response(
                {'detail': 'The system_settings dataset must be a JSON object.'},
                status=status.HTTP_500_INTERNAL_SERVER_ERROR,
            )
        public_settings = {
            key: settings_payload[key]
            for key in (
                'account_name',
                'strategy_name',
                'benchmark',
                'timezone',
                'default_market',
                'order_type',
                'commission_rate',
                'slippage_rate',
            )
            if key in settings_payload
        }
        public_settings['trade_preferences'] = {
            key: value
            for key, value in settings_payload.get('trade_preferences', {}).items()
            if key in {'simulation_mode', 'confirm_orders'}
        }
        public_settings['notification_preferences'] = {
            key: value
            for key, value in settings_payload.get(
                'notification_preferences', {}
            ).items()
            if key in {'trading_signals', 'risk_alerts', 'daily_report'}
        }
        public_settings['risk_limits'] = {
            key: value
            for key, value in settings_payload.get('risk_limits', {}).items()
            if key in {
                'max_daily_drawdown_pct',
                'max_single_position_pct',
                'max_total_exposure_pct',
                'max_industry_exposure_pct',
                'max_daily_trades',
            }
        }
        public_settings['data_source_preferences'] = {
            key: value
            for key, value in settings_payload.get(
                'data_source_preferences', {}
            ).items()
            if key in {'preferred_source', 'market', 'sync_interval_seconds'}
        }

        total_asset = float(account.total_asset)
        available_cash = float(account.available_cash)
        holding_pnl = float(account.holding_pnl)
        capital_utilization = float(account.capital_utilization)
        total_return_pct = float(account.total_return_pct)
        holding_pnl_pct = holding_pnl / total_asset * 100 if total_asset else 0
        account_data = AccountSerializer(account).data

        workspace_data = {
            'active_account': account_data,
            'account_list': AccountSerializer(
                Account.objects.filter(is_active=True).order_by('id'), many=True
            ).data,
            'dashboard_stats': {
                'total_asset': {
                    'value': f'¥{total_asset:,.2f}',
                    'change': f'{total_return_pct:+.2f}%',
                    'change_type': 'up' if total_return_pct >= 0 else 'down',
                    'subtitle': '较昨日',
                },
                'available_cash': {
                    'value': f'¥{available_cash:,.2f}',
                    'change': (
                        f'{available_cash / total_asset * 100:.2f}%'
                        if total_asset
                        else '0.00%'
                    ),
                    'change_type': 'neutral',
                    'subtitle': '资金占比',
                },
                'holding_pnl': {
                    'value': f'¥{holding_pnl:+,.2f}',
                    'change': f'{holding_pnl_pct:+.2f}%',
                    'change_type': 'up' if holding_pnl >= 0 else 'down',
                    'subtitle': '累计浮动',
                },
                'capital_utilization': {
                    'value': f'{capital_utilization:.1f}%',
                    'change': f'{capital_utilization - 80:+.1f}%',
                    'change_type': 'neutral',
                    'subtitle': '目标≤80%',
                },
            },
            'net_value_points': NetValuePointSerializer(
                net_value_queryset, many=True
            ).data,
            'market_quotes': MarketQuoteSerializer(quote_queryset, many=True).data,
            'position_list': PositionSerializer(position_queryset, many=True).data,
            'trading_signals': TradingSignalSerializer(
                signal_queryset, many=True
            ).data,
            'risk_metrics': RiskMetricSerializer(risk_queryset, many=True).data,
            'system_logs': SystemLogSerializer(log_queryset, many=True).data,
            **dataset_payloads,
            'system_settings': public_settings,
        }
        return Response(workspace_data)


class DashboardView(View):
    """Render the index dashboard with server-side stat cards"""
    template_name = 'index.html'

    def get(self, request, *args, **kwargs):
        account = Account.objects.filter(is_active=True).first()
        if not account:
            stats = None
        else:
            total_asset_change = float(account.total_return_pct)
            holding_pnl_change = float(account.holding_pnl) / float(account.total_asset) * 100 if account.total_asset else 0
            stats = {
                'total_asset': {
                    'title': '总资产',
                    'value': f"¥ {float(account.total_asset):,.2f}",
                    'change': f"{total_asset_change:+.2f}%",
                    'change_type': 'up' if total_asset_change >= 0 else 'down',
                    'subtitle': '较昨日',
                    'icon_html': '',
                },
                'available_cash': {
                    'title': '可用资金',
                    'value': f"¥ {float(account.available_cash):,.2f}",
                    'change': f"{float(account.available_cash) / float(account.total_asset) * 100:.2f}%",
                    'change_type': 'neutral',
                    'subtitle': '资金占比',
                    'icon_html': '',
                },
                'holding_pnl': {
                    'title': '持仓盈亏',
                    'value': f"¥ {float(account.holding_pnl):+,.2f}",
                    'change': f"{holding_pnl_change:+.2f}%",
                    'change_type': 'up' if account.holding_pnl >= 0 else 'down',
                    'subtitle': '累计浮动',
                    'icon_html': '',
                },
                'capital_utilization': {
                    'title': '资金利用率',
                    'value': f"{float(account.capital_utilization):.1f}%",
                    'change': f"{float(account.capital_utilization) - 65:.1f}%",
                    'change_type': 'neutral',
                    'subtitle': '目标≤80%',
                    'icon_html': '',
                },
            }

        return render(request, self.template_name, {'stats': stats})
