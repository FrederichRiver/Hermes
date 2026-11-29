"""SQLAlchemy ORM models for DataAgent storage."""

# 导入模块运行所需的依赖与公共类型。
from dataclasses import dataclass
from datetime import date

from sqlalchemy import Date, String
from sqlalchemy.orm import DeclarativeBase, Mapped, MappedAsDataclass, mapped_column


class Base(MappedAsDataclass, DeclarativeBase):
    """Declarative base shared by all DataAgent tables."""


class TableStockList(Base):
    """One normalized security listing stored in ``stock_list``."""

    # 类级状态声明：定义该类型共享的字段、枚举或常量。
    __tablename__ = "stock_list"

    stock_code: Mapped[str] = mapped_column(String(10), primary_key=True)
    short_name: Mapped[str] = mapped_column(String(10))
    stock_name: Mapped[str] = mapped_column(String(20))
    publish_date: Mapped[date | None] = mapped_column(Date, default=None)
    update_date: Mapped[date | None] = mapped_column(Date, default=None)


@dataclass(slots=True)
class SymbolInfo:
    """Basic information for one listed security."""

    # 类级状态声明：定义该类型共享的字段、枚举或常量。
    symbol: str
    name: str
    market: str
    asset_type: str
    list_date: date
    delist_date: date | None = None


@dataclass(slots=True)
class StockDailyBar:
    """Daily market data for one security."""

    # 类级状态声明：定义该类型共享的字段、枚举或常量。
    symbol: str
    trade_date: date
    open: float
    high: float
    low: float
    close: float
    volume: int
    amount: float
    adj_factor: float = 1.0


@dataclass(slots=True)
class FundNav:
    """Net asset value for one fund on one date."""

    # 类级状态声明：定义该类型共享的字段、枚举或常量。
    symbol: str
    nav_date: date
    unit_nav: float
    accum_nav: float | None = None
