import re
from datetime import datetime
from typing import Optional


def format_cnpj(cnpj: str) -> str:
    d = re.sub(r"\D", "", cnpj or "")
    if len(d) != 14:
        return cnpj or ""
    return f"{d[:2]}.{d[2:5]}.{d[5:8]}/{d[8:12]}-{d[12:]}"


def format_phone(ddd: str, numero: str) -> str:
    d = re.sub(r"\D", "", ddd or "")
    n = re.sub(r"\D", "", numero or "")
    if not n:
        return ""
    if len(n) == 9:
        nfmt = f"{n[:5]}-{n[5:]}"
    elif len(n) == 8:
        nfmt = f"{n[:4]}-{n[4:]}"
    else:
        nfmt = n
    return f"({d}) {nfmt}" if d else nfmt


def format_currency_br(value: Optional[float]) -> str:
    try:
        v = float(value or 0)
    except Exception:
        v = 0.0
    s = f"{v:,.2f}"
    # US to BR
    s = s.replace(",", "X").replace(".", ",").replace("X", ".")
    return f"R$ {s}"


def format_date_br(date_str: str) -> str:
    if not date_str:
        return ""
    s = str(date_str).strip()
    # expect YYYY-MM-DD
    m = re.match(r"^(\d{4})-(\d{2})-(\d{2})$", s)
    if m:
        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
    # YYYYMMDD
    m = re.match(r"^(\d{4})(\d{2})(\d{2})$", s)
    if m:
        return f"{m.group(3)}/{m.group(2)}/{m.group(1)}"
    return s


def safe_int(val, default=0):
    try:
        return int(val)
    except Exception:
        return default


def now_br() -> str:
    return datetime.now().strftime("%d/%m/%Y %H:%M")
