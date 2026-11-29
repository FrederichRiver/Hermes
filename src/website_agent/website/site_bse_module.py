"""Beijing Stock Exchange site client."""

# 导入模块运行所需的依赖与公共类型。
from typing import Any, Dict, List

from website_agent.http_utils.client import HttpClient
from website_agent.http_utils.user_agent import BSE_USER_AGENT

from .site_sse import SiteSSE


class BseSiteClient(SiteSSE):
    """Fetch and normalize Beijing Stock Exchange listing records."""

    # 类级状态声明：定义该类型共享的字段、枚举或常量。
    name = "bse"
    priority = 30

    def __init__(
        self,
        config: Any | None = None,
        http_clients: list[HttpClient] | None = None,
        **client_options: Any,
    ) -> None:
        """__init__：执行对应的业务操作并返回处理结果。"""
        client_options.setdefault(
            "base_headers",
            {
                "User-Agent": BSE_USER_AGENT,
                "Referer": "https://www.bse.cn/nq/listedcompany.html",
            },
        )
        super().__init__(config, http_clients, **client_options)

    def request_url(self, task: Any) -> str:
        """request_url：执行对应的业务操作并返回处理结果。"""
        # 初始化局部状态：准备本函数执行所需的变量。
        url = task.params.get("url", "https://www.bse.cn/nq/listedcompany.html")
        # 根据条件分支处理后续逻辑。
        if not isinstance(url, str) or not url:
            raise ValueError("BSE stock-list task requires a valid URL.")
        return url

    def supports(self, task_type: str) -> bool:
        """supports：执行对应的业务操作并返回处理结果。"""
        return task_type in {"symbol_list", "stock_list"}

    def _fetch_stock_list_from_url(self, url: str) -> List[Dict]:
        """Download a Beijing stock list and mark each record as ``BZ``."""
        # 初始化局部状态：准备本函数执行所需的变量。
        result_list = super()._fetch_stock_list_from_url(url)
        # 通过循环遍历或重复处理相关数据。
        for result_record in result_list:
            result_record["exchange"] = "BZ"
        return result_list
