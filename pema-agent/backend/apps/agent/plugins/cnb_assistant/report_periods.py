"""Calendar windows are resolved by the server in the project's timezone."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from .domain import CnbError


@dataclass(frozen=True)
class ReportPeriod:
    key: str
    kind: str
    label: str
    timezone: str
    start: datetime | None = None
    end: datetime | None = None


def _resolve_period(at: datetime, timezone: str, *, period=None, kind=None, anchor_date=None, previous=False):
    if at.tzinfo is None:
        raise ValueError("Reporting requires a timezone-aware clock")
    try:
        zone = ZoneInfo(timezone)
    except ZoneInfoNotFoundError:
        raise CnbError(
            422, "Múi giờ dự án không hợp lệ. Sửa thiết lập dự án trước khi tạo báo cáo."
        ) from None
    if period is not None:
        if kind is not None or anchor_date is not None or previous:
            raise CnbError(422, "Chọn tên kỳ cũ hoặc loại báo cáo/ngày, không dùng cả hai.")
        if not re.fullmatch(r"[A-Za-z0-9:._-]{1,80}", period):
            raise CnbError(422, "Tên kỳ báo cáo không hợp lệ.")
        try:
            if re.fullmatch(r"daily:\d{4}-\d{2}-\d{2}", period):
                kind, anchor_date = "daily", date.fromisoformat(period[6:])
            elif re.fullmatch(r"weekly:\d{4}-W\d{2}", period):
                kind, anchor_date = "weekly", date.fromisocalendar(int(period[7:11]), int(period[13:15]), 1)
            elif re.fullmatch(r"monthly:\d{4}-\d{2}", period):
                kind, anchor_date = "monthly", date.fromisoformat(period[8:] + "-01")
            elif re.fullmatch(r"snapshot:\d{4}-\d{2}-\d{2}", period):
                return ReportPeriod(period, "snapshot", "Tình hình hiện tại", timezone)
            else:
                return ReportPeriod(period, "legacy_snapshot", "Bản chụp · " + period, timezone)
        except ValueError:
            raise CnbError(422, "Ngày hoặc tuần trong kỳ báo cáo không hợp lệ.") from None
    if kind not in {"snapshot", "daily", "weekly", "monthly"}:
        raise CnbError(422, "Chọn báo cáo hiện tại, ngày, tuần hoặc tháng.")
    local_today = at.astimezone(zone).date()
    if kind == "snapshot":
        if anchor_date is not None or previous:
            raise CnbError(422, "Bản chụp hiện tại không dùng ngày quá khứ hoặc kỳ trước.")
        return ReportPeriod("snapshot:" + local_today.isoformat(), kind, "Tình hình hiện tại", timezone)
    if anchor_date is not None and previous:
        raise CnbError(422, "Chọn ngày cụ thể hoặc kỳ trước, không dùng cả hai.")
    anchor = anchor_date or local_today
    if not isinstance(anchor, date) or isinstance(anchor, datetime):
        raise CnbError(422, "Ngày báo cáo phải là ngày/tháng/năm hợp lệ.")
    if kind == "daily":
        first = anchor - timedelta(days=1 if previous else 0)
        last = first + timedelta(days=1)
        key = "daily:" + first.isoformat()
        label = "Ngày " + first.strftime("%d/%m/%Y")
    elif kind == "weekly":
        first = anchor - timedelta(days=anchor.weekday() + (7 if previous else 0))
        last = first + timedelta(days=7)
        year, week, _ = first.isocalendar()
        key = f"weekly:{year}-W{week:02}"
        label = f"Tuần {week}/{year} · {first:%d/%m}–{last - timedelta(days=1):%d/%m/%Y}"
    else:
        first = anchor.replace(day=1)
        if previous:
            first = (first - timedelta(days=1)).replace(day=1)
        last = (first.replace(day=28) + timedelta(days=4)).replace(day=1)
        key = f"monthly:{first:%Y-%m}"
        label = f"Tháng {first:%m/%Y}"
    start = datetime.combine(first, time.min, zone)
    end = datetime.combine(last, time.min, zone)
    if start > at:
        raise CnbError(422, "Kỳ này chưa bắt đầu. Chọn kỳ hiện tại hoặc đã qua để báo cáo dữ liệu thực.")
    return ReportPeriod(key, kind, label, timezone, start, end)


def resolve_period(at, timezone, **options):
    if at.tzinfo is None:
        raise ValueError("Reporting requires a timezone-aware clock")
    try:
        return _resolve_period(at, timezone, **options)
    except (ValueError, OverflowError):
        raise CnbError(422, "Ngày, tuần hoặc múi giờ không hợp lệ cho kỳ báo cáo này.") from None
