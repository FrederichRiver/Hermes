"""parser 模块：实现 parser 相关的业务功能、数据处理与公共接口。"""
# 导入模块运行所需的依赖与公共类型。
import re
from typing import List
# 捕获并处理本代码段可能出现的异常。
try:
    from bs4 import BeautifulSoup
    _HAS_BS4 = True
# 针对异常类型执行恢复、记录或清理操作。
except Exception:
    _HAS_BS4 = False


def extract_codes_from_text(text: str, prefix: str) -> List[str]:
    """Extract unique 6-digit codes from arbitrary text and add a prefix.

    This is a simple, robust extractor intended as a fallback generic parser.
    It finds all 6-digit sequences and returns them prefixed (e.g. 'SH600000').
    """
    # 初始化局部状态：准备本函数执行所需的变量。
    codes = re.findall(r"\b\d{6}\b", text or "")
    seen = set()
    results = []
    # 通过循环遍历或重复处理相关数据。
    for c in codes:
        # 根据条件分支处理后续逻辑。
        if c in seen:
            continue
        seen.add(c)
        results.append(f"{prefix}{c}")
    # deterministic order
    results = sorted(results)
    return results


def normalize_code(code: str, prefix: str) -> str:
    """Normalize an arbitrary code string to a 6-digit code with prefix.

    Examples:
        normalize_code('6001', 'SH') -> 'SH006001'
    """
    # 初始化局部状态：准备本函数执行所需的变量。
    digits = re.sub(r"\D", "", code or "")
    digits = digits.zfill(6)
    return f"{prefix}{digits}"


def _parse_html_generic(html: str, prefix: str) -> List[str]:
    """Parse HTML using BeautifulSoup if available, otherwise fallback to regex.

    The implementation tries to extract 6-digit sequences from common tags
    (td, a, span, li) to avoid matching unrelated numbers in scripts.
    """
    # 根据条件分支处理后续逻辑。
    if _HAS_BS4:
        soup = BeautifulSoup(html or "", "html.parser")
        candidates = []
        # 通过循环遍历或重复处理相关数据。
        for tag in soup.find_all(["td", "a", "span", "li"]):
            text = tag.get_text(separator=" ", strip=True)
            # 通过循环遍历或重复处理相关数据。
            for c in re.findall(r"\b\d{6}\b", text):
                candidates.append(f"{prefix}{c}")
        # 根据条件分支处理后续逻辑。
        if candidates:
            # preserve order but unique
            seen = set()
            out = []
            # 通过循环遍历或重复处理相关数据。
            for c in candidates:
                # 根据条件分支处理后续逻辑。
                if c not in seen:
                    seen.add(c)
                    out.append(c)
            return sorted(out)
        # fallback to whole-text regex
    return extract_codes_from_text(html, prefix)


def parse_sse_html(html: str) -> List[str]:
    """Parse Shanghai Stock Exchange listing HTML and return prefixed codes.

    This is a best-effort parser that relies on table/list patterns commonly
    used on exchange pages. It falls back to a generic regex-based extractor.
    """
    return _parse_html_generic(html, "SH")


def parse_szse_html(html: str) -> List[str]:
    """Parse Shenzhen Stock Exchange listing HTML and return prefixed codes."""
    return _parse_html_generic(html, "SZ")


def _extract_codes_from_json(obj, prefix: str) -> List[str]:
    """Recursively search JSON-like structures for 6-digit codes and prefix them."""
    # 初始化局部状态：准备本函数执行所需的变量。
    found = []
    # 根据条件分支处理后续逻辑。
    if obj is None:
        return found
    # 根据条件分支处理后续逻辑。
    if isinstance(obj, str):
        # 通过循环遍历或重复处理相关数据。
        for c in re.findall(r"\b\d{6}\b", obj):
            found.append(f"{prefix}{c}")
        return found
    # 根据条件分支处理后续逻辑。
    if isinstance(obj, (int,)):
        s = str(obj)
        # 根据条件分支处理后续逻辑。
        if re.fullmatch(r"\d{6}", s):
            return [f"{prefix}{s}"]
        return []
    # 根据条件分支处理后续逻辑。
    if isinstance(obj, dict):
        # 通过循环遍历或重复处理相关数据。
        for v in obj.values():
            found.extend(_extract_codes_from_json(v, prefix))
        return found
    # 根据条件分支处理后续逻辑。
    if isinstance(obj, (list, tuple)):
        # 通过循环遍历或重复处理相关数据。
        for item in obj:
            found.extend(_extract_codes_from_json(item, prefix))
        return found
    # other types
    return found


def parse_sse_json(data) -> List[str]:
    """Parse SSE JSON response for codes and return 'SH' prefixed codes."""
    return sorted(set(_extract_codes_from_json(data, "SH")))


def parse_sse_stock_info_json(data) -> List[dict]:
    """Parse SSE JSON response for stock code, name, and issue_date."""
    # SSE JSON structure usually looks like:
    # { "result": [ { "COMPANY_CODE": "600000", "COMPANY_ABBR": "浦发银行", "LISTING_DATE": "1999-11-10", ... }, ... ] }
    # Let's extract them.
    results = []
    # 根据条件分支处理后续逻辑。
    if not isinstance(data, dict):
        return results
    
    # Try different possible key patterns for result list
    items = data.get("result", data.get("pageHelp", {}).get("data", []))
    # 根据条件分支处理后续逻辑。
    if not isinstance(items, list):
        return results

    # 通过循环遍历或重复处理相关数据。
    for item in items:
        # 根据条件分支处理后续逻辑。
        if not isinstance(item, dict):
            continue
        # Extract code (typically COMPANY_CODE or A_STOCK_CODE)
        code = item.get("COMPANY_CODE") or item.get("A_STOCK_CODE") or item.get("stockCode")
        # 根据条件分支处理后续逻辑。
        if not code:
            continue
        
        # Extract name (COMPANY_ABBR or SECURITY_ABBR_A or stockAbbr)
        name = item.get("COMPANY_ABBR") or item.get("SECURITY_ABBR_A") or item.get("stockAbbr") or ""
        
        # Extract issue listing date (LISTING_DATE or LISTING_DATE_A)
        issue_date = item.get("LISTING_DATE") or item.get("LISTING_DATE_A") or item.get("listingDate")
        
        results.append({
            "code": f"SH{code}",
            "name": name,
            "issue_date": issue_date if issue_date and issue_date != "-" else None
        })
    return results


def parse_szse_json(data) -> List[str]:
    """Parse SZSE JSON response for codes and return 'SZ' prefixed codes."""
    return sorted(set(_extract_codes_from_json(data, "SZ")))
