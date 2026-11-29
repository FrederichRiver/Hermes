"""SQLAlchemy database and schema management for DataAgent."""

# 导入模块运行所需的依赖与公共类型。
import os
from types import TracebackType

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine, URL

from .models import Base
from .mysql_meta import resolve_stock_database


class DBManager:
    """Manage ORM tables using the MySQL root account."""

    def __init__(
        self,
        host: str,
        port: int,
        database: str,
        password: str = "",
    ) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        # 根据条件分支处理后续逻辑。
        if not host:
            raise ValueError("MySQL host must not be empty.")
        # 根据条件分支处理后续逻辑。
        if not database:
            raise ValueError("MySQL database must not be empty.")

        # 初始化局部状态：准备本函数执行所需的变量。
        database_url = URL.create(
            drivername="mysql+pymysql",
            username="stock",
            password=password,
            host=host,
            port=port,
            database=database,
            query={"charset": "utf8mb4"},
        )
        self.engine: Engine = create_engine(database_url, pool_pre_ping=True)

    @classmethod
    def from_env(cls) -> "DBManager":
        """Build a manager from the existing database environment settings."""
        # 初始化局部状态：准备本函数执行所需的变量。
        host = os.getenv("MYSQL_HOST") or os.getenv("DB_HOST") or "127.0.0.1"
        port = int(os.getenv("MYSQL_PORT", os.getenv("DB_PORT", "3306")))
        return cls(
            host=host,
            port=port,
            database=resolve_stock_database(),
            password=os.getenv("MYSQL_ROOT_PASSWORD", ""),
        )

    def create_table(self, model: type[Base]) -> None:
        """Create the table declared by one ORM model if it does not exist."""
        # 根据条件分支处理后续逻辑。
        if not isinstance(model, type) or not issubclass(model, Base):
            raise TypeError("model must be a SQLAlchemy DataAgent ORM model.")
        # 初始化局部状态：准备本函数执行所需的变量。
        table = getattr(model, "__table__", None)
        # 根据条件分支处理后续逻辑。
        if table is None:
            raise ValueError("model must declare a database table.")
        table.create(bind=self.engine, checkfirst=True)

    def drop_table(self, model: type[Base]) -> None:
        """Drop the table declared by one ORM model if it exists."""
        # 根据条件分支处理后续逻辑。
        if not isinstance(model, type) or not issubclass(model, Base):
            raise TypeError("model must be a SQLAlchemy DataAgent ORM model.")
        # 初始化局部状态：准备本函数执行所需的变量。
        table = getattr(model, "__table__", None)
        # 根据条件分支处理后续逻辑。
        if table is None:
            raise ValueError("model must declare a database table.")
        table.drop(bind=self.engine, checkfirst=True)

    def close(self) -> None:
        """Dispose the SQLAlchemy connection pool."""
        self.engine.dispose()

    def __enter__(self) -> "DBManager":
        """__enter__：执行对应的业务操作并返回处理结果。"""
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        """__exit__：执行对应的业务操作并返回处理结果。"""
        self.close()
