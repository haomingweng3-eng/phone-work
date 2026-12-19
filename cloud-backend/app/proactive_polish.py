"""Proactive briefing polish: [quiet] suppression, quiet-hours deferral, and filler cleanup."""
from __future__ import annotations

import datetime as dt
import re
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

_QUIET = re.compile(r"^\s*[\[【]\s*quiet\s*[\]】]\s*[。.!！]?\s*$", re.I)
_FILLER = re.compile(
    r"^(?:需要我继续处理|要我帮你做下一步|有需要随时说|如有需要|希望这能帮到你|如果还有其他问题)[，,。!！?？]?.*$"
)
_GENERIC_HEADING = re.compile(r"^(?:(?:最新)?(?:进度|任务|工作|巡检|例行|简要)?汇报|检查结果|结论)[：:。]?$")
_ARTIFACT_TAG = re.compile(
    r"[，,；; ]*(?P<open>[（(])?(?:产物|文件|附件|artifact|file)\s*(?:ID|编号)\s*[:：]\s*`?"
    r"(?P<id>(?:file|up)_[a-zA-Z0-9_-]+)`?(?(open)[）)])",
    re.I,
)


def is_quiet(text: str) -> bool:
    """Return True when an automation explicitly signals nothing noteworthy changed."""
    return bool(_QUIET.fullmatch((text or "").strip()))


def clean_brief(text: str, *, attached_ids: set[str] | frozenset[str] = frozenset()) -> str:
    """Remove generic AI filler lines and redundant attached artifact IDs while keeping code fences."""
    lines: list[str] = []
    fence = ""
    for line in (text or "").splitlines():
        stripped = line.strip()
        if fence:
            if stripped.startswith(fence):
                fence = ""
        elif stripped.startswith(("```", "~~~")):
            fence = stripped[:3]
        elif _FILLER.fullmatch(stripped) or _GENERIC_HEADING.fullmatch(stripped):
            continue
        elif attached_ids:
            line = _ARTIFACT_TAG.sub(lambda m: "" if m.group("id") in attached_ids else m.group(0), line)
        lines.append(line)
    cleaned = "\n".join(lines).strip()
    return cleaned or (text or "").strip()


def quiet_hours_active(
    enabled: bool,
    now_ts: float,
    *,
    start_hhmm: str = "22:00",
    end_hhmm: str = "08:00",
    timezone: str = "Asia/Shanghai",
) -> tuple[bool, float]:
    """Return (is_in_quiet_window, next_allowed_timestamp)."""
    if not enabled:
        return False, now_ts
    try:
        zone = ZoneInfo(timezone)
        start = dt.time.fromisoformat(start_hhmm)
        end = dt.time.fromisoformat(end_hhmm)
    except (ValueError, TypeError, ZoneInfoNotFoundError):
        return False, now_ts
    if start == end:
        return False, now_ts
    local = dt.datetime.fromtimestamp(now_ts, zone)
    clock = local.time()
    if start < end:
        if start <= clock < end:
            wake = dt.datetime.combine(local.date(), end, zone).timestamp()
            return True, wake
        return False, now_ts
    if clock >= start or clock < end:
        day = local.date() + dt.timedelta(days=int(clock >= start))
        wake = dt.datetime.combine(day, end, zone).timestamp()
        return True, wake
    return False, now_ts
