"""Output formatting utilities for Indian market data."""
from typing import Optional
import math


def fmt_inr(value: Optional[float], decimals: int = 2) -> str:
    """Format a number as Indian Rupee string."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "-"
    if abs(value) >= 1_00_00_000:  # 1 crore
        return f"\u20b9{value / 1_00_00_000:.2f} Cr"
    if abs(value) >= 1_00_000:  # 1 lakh
        return f"\u20b9{value / 1_00_000:.2f} L"
    return f"\u20b9{value:,.{decimals}f}"


def fmt_pct(value: Optional[float]) -> str:
    """Format a percentage with sign."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return "-"
    sign = "+" if value > 0 else ""
    return f"{sign}{value:.2f}%"


def fmt_large_number(value: Optional[float]) -> str:
    """Format large numbers in Indian notation."""
    if value is None:
        return "-"
    if abs(value) >= 1_00_00_00_000:  # 1000 crore
        return f"{value / 1_00_00_000:.0f} Cr"
    if abs(value) >= 1_00_00_000:
        return f"{value / 1_00_00_000:.1f} Cr"
    if abs(value) >= 1_00_000:
        return f"{value / 1_00_000:.1f} L"
    return f"{value:,.0f}"


def sanitize_for_json(obj):
    """Recursively sanitize data for JSON serialization."""
    import numpy as np

    if obj is None:
        return None
    if isinstance(obj, (np.integer,)):
        return int(obj)
    if isinstance(obj, (np.floating,)):
        val = float(obj)
        return None if math.isnan(val) or math.isinf(val) else val
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, float):
        return None if math.isnan(obj) or math.isinf(obj) else obj
    if isinstance(obj, dict):
        return {k: sanitize_for_json(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [sanitize_for_json(x) for x in obj]
    return obj
