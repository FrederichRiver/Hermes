"""calendar_agent 模块：实现 calendar_agent 相关的业务功能、数据处理与公共接口。"""
# CalendarAgent 日历Agent/模块基础实现
class CalendarAgent:
    """CalendarAgent 类：封装相关状态、行为及生命周期。"""
    def is_trading_day(self, date):
        """判断是否为交易日"""
        pass

    def get_next_trading_day(self, date):
        """获取下一个交易日"""
        pass

    def get_holiday_list(self, market="CN"):
        """获取节假日列表，支持全球市场"""
        pass
