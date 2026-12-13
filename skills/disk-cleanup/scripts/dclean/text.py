"""Formatting helpers shared by the scripts (ASCII-only output)."""

from __future__ import annotations

import json
import re
from datetime import UTC, datetime
from typing import Any

_UNITS = ("B", "KiB", "MiB", "GiB", "TiB", "PiB")
_SIZE_PATTERN = re.compile(r"^\s*(\d+(?:\.\d+)?)\s*([kmgtp]?i?b?)\s*$", re.IGNORECASE)
_MULTIPLIERS = {
    "": 1,
    "b": 1,
    "k": 1000,
    "kb": 1000,
    "ki": 1 << 10,
    "kib": 1 << 10,
    "m": 1000**2,
    "mb": 1000**2,
    "mi": 1 << 20,
    "mib": 1 << 20,
    "g": 1000**3,
    "gb": 1000**3,
    "gi": 1 << 30,
    "gib": 1 << 30,
    "t": 1000**4,
    "tb": 1000**4,
    "ti": 1 << 40,
    "tib": 1 << 40,
    "p": 1000**5,
    "pb": 1000**5,
    "pi": 1 << 50,
    "pib": 1 << 50,
}


def human(size: int | None) -> str:
    """Format bytes with binary units, for example `1.5 GiB`."""
    if size is None:
        return "n/a"
    value = float(size)
    for unit in _UNITS:
        if abs(value) < 1024 or unit == _UNITS[-1]:
            return f"{value:.0f} {unit}" if unit == "B" else f"{value:.1f} {unit}"
        value /= 1024
    return f"{value:.1f} {_UNITS[-1]}"


def parse_size(text: str) -> int:
    """Parse `500`, `100MB`, `1.5GB` or `2GiB` into bytes."""
    match = _SIZE_PATTERN.match(text)
    if not match:
        msg = f"not a size: {text!r}"
        raise ValueError(msg)
    return int(float(match.group(1)) * _MULTIPLIERS[match.group(2).lower()])


def iso(timestamp: float | None) -> str | None:
    """Local ISO-8601 timestamp, or `None`."""
    if timestamp is None:
        return None
    try:
        return datetime.fromtimestamp(timestamp).astimezone().isoformat(timespec="seconds")
    except (OSError, OverflowError, ValueError):
        return None


def now_iso() -> str:
    """Current local time in ISO-8601."""
    return datetime.now(UTC).astimezone().isoformat(timespec="seconds")


def md_table(headers: list[str], rows: list[list[str]]) -> str:
    """Render a Markdown table (agents and humans both read it)."""
    lines = ["| " + " | ".join(headers) + " |", "| " + " | ".join("---" for _ in headers) + " |"]
    lines += ["| " + " | ".join(str(cell).replace("|", "/") for cell in row) + " |" for row in rows]
    return "\n".join(lines)


def dumps(data: Any) -> str:
    """Pretty JSON with non-ASCII characters preserved."""
    return json.dumps(data, indent=2, ensure_ascii=False, default=str)
