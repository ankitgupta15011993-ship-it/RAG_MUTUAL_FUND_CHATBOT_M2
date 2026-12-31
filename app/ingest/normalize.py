"""Map raw Groww data to SchemeFacts, copying only allowlisted fields."""

import html
import math
import re
from datetime import date

from app.ingest import IngestError
from app.models import Scheme, SchemeFacts

RISK_LEVELS = {
    level.lower(): level
    for level in ("Low", "Low to Moderate", "Moderate", "Moderately High", "High", "Very High")
}
REQUIRED_KEYS = (
    "expense_ratio", "exit_load", "return_stats", "benchmark_name",
    "min_sip_investment", "sip_allowed", "min_investment_amount",
    "lumpsum_allowed", "lock_in",
)


def clean_text(value) -> str:
    if not isinstance(value, str):
        return ""
    value = re.sub(r"<[^>]+>", " ", html.unescape(value))
    return " ".join(value.split())


def _number(value) -> float | None:
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(str(value).replace(",", "").strip().rstrip("%"))
    except ValueError:
        return None
    return number if math.isfinite(number) else None


def _amount(value, allowed: bool) -> int | None:
    number = _number(value)
    if not allowed or number is None or number <= 0:
        return None
    return int(round(number))


def _lock_in(value) -> str | None:
    if not isinstance(value, dict):
        return None
    parts = []
    for unit in ("years", "months", "days"):
        n = int(_number(value.get(unit)) or 0)
        if n > 0:
            parts.append(f"{n} {unit[:-1] if n == 1 else unit}")
    return " ".join(parts) or None


def _managers(value) -> list[str]:
    if not isinstance(value, list):
        return []
    names = {clean_text(m.get("person_name")) for m in value if isinstance(m, dict)}
    return sorted(n for n in names if n)


def normalize(data: dict, scheme: Scheme, fetched_on: date) -> SchemeFacts:
    def fail(message: str):
        raise IngestError(f"{scheme.id}: {message}")

    missing = [k for k in REQUIRED_KEYS if k not in data]
    if missing:
        fail(f"missing keys {', '.join(missing)}")

    expense = _number(data["expense_ratio"])
    if expense is None or not 0 < expense <= 5:
        fail(f"invalid expense ratio {data['expense_ratio']!r}")

    exit_load = clean_text(data["exit_load"]).rstrip(". ")
    if not exit_load:
        fail("missing exit load")
    if exit_load.lower() in ("nil", "none", "0", "0%"):
        exit_load = "Nil"

    stats = data["return_stats"]
    if isinstance(stats, list):
        stats = stats[0] if stats else None
    risk_raw = clean_text(stats.get("risk")) if isinstance(stats, dict) else ""
    risk = RISK_LEVELS.get(re.sub(r"\s*risk$", "", risk_raw.lower()))
    if risk is None:
        fail(f"invalid riskometer {risk_raw!r}")

    benchmark = clean_text(data["benchmark_name"])
    if not benchmark:
        fail("missing benchmark")

    sip_allowed, lump_allowed = data["sip_allowed"], data["lumpsum_allowed"]
    if not isinstance(sip_allowed, bool) or not isinstance(lump_allowed, bool):
        fail("invalid availability flags")

    aum = _number(data.get("aum"))
    return SchemeFacts(
        scheme_id=scheme.id,
        name=scheme.name,
        source_url=scheme.url,
        expense_ratio=expense,
        exit_load=exit_load,
        min_sip=_amount(data["min_sip_investment"], sip_allowed),
        sip_allowed=sip_allowed,
        min_lumpsum=_amount(data["min_investment_amount"], lump_allowed),
        lumpsum_allowed=lump_allowed,
        lock_in=_lock_in(data["lock_in"]),
        riskometer=risk,
        benchmark=benchmark,
        fund_managers=_managers(data.get("fund_manager_details")),
        aum_crore=round(aum, 2) if aum and aum > 0 else None,
        objective=clean_text(data.get("description")) or None,
        fetched_on=fetched_on,
    )
