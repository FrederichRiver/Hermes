"""Application-level MySQL table declarations."""

# 导入模块运行所需的依赖与公共类型。
from .mysql_meta import MySQLTable


class TableStockList(MySQLTable):
    """Declarative schema for the ``stock_list`` table."""

    class Meta:
        """Schema defined in ``docs/QTS-SDD/Server.md``."""

        # 类级状态声明：定义该类型共享的字段、枚举或常量。
        db_table = "stock_list"
        fields = {
            "stock_code": "VARCHAR(10) NOT NULL",
            "short_name": "VARCHAR(10) NOT NULL",
            "stock_name": "VARCHAR(20) NOT NULL",
            "publish_date": "DATE",
            "update_date": "DATE",
        }
        primary_key = ("stock_code",)


class TableStockDaily(MySQLTable):
    """Declarative schema for normalized daily stock bars."""

    class Meta:
        """Schema for the ``stock_daily`` history table."""

        # 类级状态声明：定义该类型共享的字段、枚举或常量。
        db_table = "stock_daily"
        fields = {
            "symbol": "VARCHAR(10) NOT NULL",
            "trade_date": "DATE NOT NULL",
            "open": "DECIMAL(18,6) NOT NULL",
            "high": "DECIMAL(18,6) NOT NULL",
            "low": "DECIMAL(18,6) NOT NULL",
            "close": "DECIMAL(18,6) NOT NULL",
            "volume": "BIGINT UNSIGNED NOT NULL",
            "amount": "DECIMAL(24,2) NOT NULL",
            "adj_factor": "DECIMAL(20,10) NOT NULL DEFAULT 1.0",
        }
        primary_key = ("symbol", "trade_date")


class TableStockDataTemplate(MySQLTable):
    """Declarative schema for the ``stock_data_template`` table."""

    class Meta:
        """Schema defined in ``docs/QTS-SDD/Server.md``."""

        # 类级状态声明：定义该类型共享的字段、枚举或常量。
        db_table = "stock_data_template"
        fields = {
            "stock_name": "VARCHAR(20) NOT NULL",
            "update_date": "DATE NOT NULL",
            "open": "DECIMAL(8,2) NOT NULL",
            "high": "DECIMAL(8,2) NOT NULL",
            "low": "DECIMAL(8,2) NOT NULL",
            "close": "DECIMAL(8,2) NOT NULL",
            "volume": "DECIMAL(12,2) NOT NULL",
        }
        primary_key = ("update_date",)
