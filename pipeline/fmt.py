"""Currency helpers: everything monetary is shown in Indian Rupees (₹) with Indian digit grouping."""
import re

SYMBOL = "₹"
MONEY_HINT = re.compile(r"(revenue|sales|price|amount|cost|profit|spend|salary|income|fee|fare|charge|"
                        r"payment|expense|budget|mrp|gmv|turnover|wage|rent|tax|balance|emi|loan)", re.I)
NOT_MONEY = re.compile(r"(pct|percent|ratio|count|qty|quantity|rating|_id$|^id$|rate$)", re.I)


def is_money(col, extra=()) -> bool:
    return col in extra or bool(MONEY_HINT.search(str(col)) and not NOT_MONEY.search(str(col)))


def money_columns(types: dict, info: dict | None = None) -> list:
    extra = (info or {}).get("currency_columns", [])
    return [c for c, t in types.items() if t == "numeric" and is_money(c, extra)]


def inr(x, decimals=2) -> str:
    """12345678.5 -> ₹1,23,45,678.50"""
    neg = x < 0
    ip, _, fp = f"{abs(x):.{decimals}f}".partition(".")
    if len(ip) > 3:
        head = re.sub(r"(\d)(?=(\d\d)+$)", r"\1,", ip[:-3])
        ip = head + "," + ip[-3:]
    return ("-" if neg else "") + SYMBOL + ip + ("." + fp if fp else "")


def money(x) -> str:
    """Readable amount: ₹2.50 Cr / ₹4.20 L / ₹12,345 / ₹99.50"""
    a = abs(x)
    s = "-" if x < 0 else ""
    if a >= 1e7:
        return f"{s}{SYMBOL}{a / 1e7:.2f} Cr"
    if a >= 1e5:
        return f"{s}{SYMBOL}{a / 1e5:.2f} L"
    return inr(x, 0 if a >= 1000 else 2)


def fmt(col, x, money_cols=()) -> str:
    """Format x as ₹ if `col` is monetary, else with thousands separators."""
    if col in money_cols:
        return money(x)
    return f"{x:,.2f}".rstrip("0").rstrip(".") if isinstance(x, float) else f"{x:,}"
