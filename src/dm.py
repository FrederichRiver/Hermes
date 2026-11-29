#!/opt/application/venv/bin/python3
import argparse
from collections.abc import Sequence

from data_agent.db_manager import DBManager as _DBManager
from data_agent.models import Base as _Base

# 模块级状态初始化：集中声明配置、常量或缓存。
__all__ = ["create", "drop", "main"]


def _validate_model(model: type[_Base], tablename: str) -> None:
    """_validate_model：执行对应的业务操作并返回处理结果。"""
    # 根据条件分支处理后续逻辑。
    if not isinstance(model, type) or not issubclass(model, _Base):
        raise TypeError("model must be a SQLAlchemy DataAgent ORM model.")
    # 初始化局部状态：准备本函数执行所需的变量。
    model_tablename = getattr(model, "__tablename__", None)
    # 根据条件分支处理后续逻辑。
    if tablename != model_tablename:
        raise ValueError(
            f"Table creation failed: requested {tablename!r}, "
            f"but model declares {model_tablename!r}."
        )


def create(model: type[_Base], tablename: str) -> None:
    """Create one ORM model table when its declared table name matches."""
    _validate_model(model, tablename)
    # 使用上下文管理器安全管理资源与生命周期。
    with _DBManager.from_env() as manager:
        manager.create_table(model)


def drop(model: type[_Base], tablename: str) -> None:
    """Drop one ORM model table when its declared table name matches."""
    _validate_model(model, tablename)
    # 使用上下文管理器安全管理资源与生命周期。
    with _DBManager.from_env() as manager:
        manager.drop_table(model)


def _find_model(tablename: str) -> type[_Base] | None:
    """Find the registered ORM model that declares the requested table name."""
    # 通过循环遍历或重复处理相关数据。
    for mapper in _Base.registry.mappers:
        model = mapper.class_
        # 根据条件分支处理后续逻辑。
        if getattr(model, "__tablename__", None) == tablename:
            return model
    return None


def main(argv: Sequence[str] | None = None) -> None:
    """Create or drop the ORM table selected by its name on the command line."""
    # 初始化局部状态：准备本函数执行所需的变量。
    parser = argparse.ArgumentParser(
        prog="dm",
        description="Manage DataAgent ORM tables in the configured database.",
    )
    subparsers = parser.add_subparsers(dest="action", required=True)
    create_parser = subparsers.add_parser("create", help="Create one ORM table.")
    create_parser.add_argument("tablename", help="ORM table name to create.")
    drop_parser = subparsers.add_parser("drop", help="Drop one ORM table.")
    drop_parser.add_argument("tablename", help="ORM table name to drop.")
    args = parser.parse_args(argv)

    model = _find_model(args.tablename)
    # 根据条件分支处理后续逻辑。
    if model is None:
        available_tables = sorted(
            mapper.local_table.name for mapper in _Base.registry.mappers
        )
        parser.error(
            f"Unknown table {args.tablename!r}. "
            f"Available tables: {', '.join(available_tables) or '(none)'}."
        )

    # 根据条件分支处理后续逻辑。
    if args.action == "create":
        create(model, args.tablename)
        print(f"Table {args.tablename!r} created or already exists.")
    else:
        drop(model, args.tablename)
        print(f"Table {args.tablename!r} dropped or did not exist.")


# 根据条件分支处理后续逻辑。
if __name__ == "__main__":
    main()
