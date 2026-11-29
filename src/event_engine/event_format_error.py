"""event_format_error 模块：实现 event_format_error 相关的业务功能、数据处理与公共接口。"""
class EventFormatError(ValueError):
    """Raised when an event payload or envelope cannot be serialized safely."""

    def __init__(self, message: str, *, payload: object | None = None) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        super().__init__(message)
        # 初始化局部状态：准备本函数执行所需的变量。
        self.message = message
        self.payload = payload
