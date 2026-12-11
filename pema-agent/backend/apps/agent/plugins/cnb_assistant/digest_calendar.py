"""Calendar slots, not elapsed-day timers. DST gaps skip; repeated hours use fold zero once."""

from __future__ import annotations

import re
from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .domain import CnbError


def clock_value(value):
    if not isinstance(value, str) or not re.fullmatch(r"(?:[01]\d|2[0-3]):[0-5]\d", value):
        raise CnbError(422, "Chọn giờ theo dạng HH:MM, từ00:00 đến23:59.")
    return time.fromisoformat(value)


def calendar(values):
    try:
        zone = ZoneInfo(values["timezone"])
    except (ZoneInfoNotFoundError, ValueError, TypeError):
        raise CnbError(422, "Múi giờ lịch không hợp lệ.") from None
    if values["cadence"] not in ("daily", "weekly") or not 0 <= values["weekday"] <= 6:
        raise CnbError(422, "Chọn lịch mỗi ngày hoặc mỗi tuần và đúng thứ trong tuần.")
    return zone, clock_value(values["local_time"])


def in_quiet(values, at=None):
    if not values.get("quiet_enabled", False):
        return False
    start = clock_value(values["quiet_start"])
    end = clock_value(values["quiet_end"])
    if start == end:
        raise CnbError(422, "Giờ bắt đầu và kết thúc yên lặng cần khác nhau.")
    current = (
        at.astimezone(calendar(values)[0]).time().replace(tzinfo=None)
        if at
        else clock_value(values["local_time"])
    )
    return start <= current < end if start < end else current >= start or current < end


def local_slot(values, day):
    zone, clock = calendar(values)
    if values["cadence"] == "weekly" and day.weekday() != values["weekday"]:
        return None
    plain = datetime.combine(day, clock)
    selected = plain.replace(tzinfo=zone, fold=0)
    utc = selected.astimezone(UTC)
    if utc.astimezone(zone).replace(tzinfo=None) != plain:
        return None
    return utc


def next_slots(values, after, count=3):
    if after.tzinfo is None:
        raise ValueError("Digest calendar needs an aware clock")
    if not 1 <= count <= 3:
        raise ValueError("Preview is bounded to three slots")
    zone, _ = calendar(values)
    first = after.astimezone(zone).date()
    result = []
    for offset in range(60):
        selected = local_slot(values, first + timedelta(days=offset))
        if selected is not None and selected > after.astimezone(UTC):
            result.append(selected)
            if len(result) == count:
                return result
    raise CnbError(422, "Không xác định được lần chạy kế tiếp trong60ngày.")


def latest_slot(values, at):
    if at.tzinfo is None:
        raise ValueError("Digest calendar needs an aware clock")
    zone, _ = calendar(values)
    first = at.astimezone(zone).date()
    for offset in range(15):
        selected = local_slot(values, first - timedelta(days=offset))
        if selected is not None and selected <= at.astimezone(UTC):
            return selected
    raise CnbError(422, "Không xác định được lần chạy vừa qua trong15ngày.")
