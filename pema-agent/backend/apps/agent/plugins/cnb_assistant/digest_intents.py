"""Literal recurring-report proposals; parsing never saves, enables, or sends a schedule."""

from __future__ import annotations

import re
import unicodedata

from .digest_calendar import calendar
from .domain import CnbError


def folded(value):
    return " ".join(
        "".join(c for c in unicodedata.normalize("NFD", value.casefold()) if not unicodedata.combining(c))
        .replace("đ", "d")
        .split()
    )


HELP = (
    "Ghi rõ lịch, giờ và dự án, ví dụ: “Mỗi ngày lúc 08:00 báo tôi tình hình dự án [tên dự án]” "
    "hoặc “Mỗi tuần thứ Hai lúc 09:00 gửi tôi báo cáo tuần trước dự án [A]; [B]”. "
    "Giờ dùng dạng 24 giờ. Đây chỉ là đề xuất lịch; cần xem trước và bật trên Web → Lịch báo cáo."
)
RECURRING = r"\b(?:moi\s*(?:ngay|sang|tuan|thu|chu nhat)|hang ngay|hang tuan)(?=\s|\d|$)"
REPORT = r"\b(?:bao cao|bao (?:cho )?(?:toi|minh))\b"
DAY = r"(?:thu\s*(?:hai|bay|ba|tu|nam|sau|[2-7])|chu nhat)\b"
REQUEST = re.compile(
    r"^(?:(?:toi muon|hay|nho ban|ban|giup toi)\s+)*"
    r"(?P<cadence>moi\s*ngay|moi\s*sang|hang ngay|(?:moi\s*tuan|hang tuan)\s+"
    + DAY
    + r"|moi\s+"
    + DAY
    + r")\s*(?:luc\s*)?"
    r"(?P<hour>\d{1,2})(?:(?P<colon>:)(?P<minutes>\d{2})|(?:h|gio)(?:\s*(?P<suffix>\d{2}))?)\s+"
    r"(?:(?:gui (?:cho )?(?:toi|minh)\s+)?bao cao\s+|bao (?:cho )?(?:toi|minh)\s+)"
    r"(?P<kind>tinh hinh hien tai|tinh hinh|cac viec cho|ngay hom qua|ngay truoc|ngay hien tai|ngay nay|ngay|tuan truoc|tuan nay|tuan hien tai|tuan|thang truoc|thang nay|thang hien tai|thang)\s+"
    r"(?:cua\s+)?du an\s+(?P<projects>.+)$"
)


def digest_request(message):
    """Use before a one-off report writer; malformed recurring requests need clarification."""
    normalized = folded(message[:10000])
    return bool(re.search(RECURRING, normalized) and re.search(REPORT, normalized))


def parse_digest(message, projects, *, timezone):
    """Projects must be the caller's server-derived directory, never names from a model."""
    if not digest_request(message):
        return None
    if len(message) > 2000:
        return {"clarify": "Lệnh quá dài; chưa tạo lịch. " + HELP}
    normalized = folded(message)
    if re.search(
        r'["“”‘’]|\b(?:dung|khong|chua|huy|vi du|trich dan|cach|huong dan|trong tai lieu|da bao|da yeu cau)\b',
        normalized,
    ):
        return {"clarify": "Tin có phủ định, trích dẫn hoặc đang hỏi cách dùng; chưa tạo lịch. " + HELP}
    match = REQUEST.fullmatch(normalized.rstrip(" .?!"))
    if not match:
        return {"clarify": HELP}
    hour = int(match["hour"])
    minute = int(match["minutes"] or match["suffix"] or 0)
    if hour > 23 or minute > 59 or ("sang" in match["cadence"] and hour >= 12):
        return {"clarify": "Giờ không hợp lệ hoặc mâu thuẫn với buổi sáng; chưa tạo lịch. " + HELP}
    weekly = bool(re.search(DAY, match["cadence"]))
    weekday = 0
    if weekly:
        day = re.search(DAY, match["cadence"])[0]
        weekday = {
            "thu hai": 0,
            "thu ba": 1,
            "thu tu": 2,
            "thu nam": 3,
            "thu sau": 4,
            "thu bay": 5,
            "chu nhat": 6,
            **{f"thu{n}": n - 2 for n in range(2, 8)},
            **{f"thu {n}": n - 2 for n in range(2, 8)},
        }.get(day)
        if weekday is None:
            return {"clarify": HELP}
    # Preserve project spelling: removing accents must not merge distinct names.
    original_names = re.split(r"\bdự\s+án\s+", message, maxsplit=1, flags=re.I)
    if len(original_names) != 2:
        return {"clarify": "Ghi đúng tên dự án như danh sách trên Web; chưa tạo lịch. " + HELP}
    names = [" ".join(name.split()).rstrip(" .?!") for name in original_names[1].split(";")]
    if not 1 <= len(names) <= 4 or any(not name for name in names):
        return {"clarify": "Chọn từ 1 đến 4 dự án, tách tên bằng dấu chấm phẩy; chưa tạo lịch. " + HELP}
    chosen = []
    for name in names:
        found = [p for p in projects if " ".join(p["title"].split()).casefold() == name.casefold()]
        if len(found) != 1 or found[0]["id"] in chosen:
            return {
                "clarify": "Tên dự án chưa rõ, bị trùng hoặc lặp. Chọn đúng dự án trên Web; chưa tạo lịch. "
                + HELP
            }
        chosen.append(found[0]["id"])
    kind = match["kind"]
    report_kind = next(
        (
            key
            for word, key in (("ngay", "daily"), ("tuan", "weekly"), ("thang", "monthly"))
            if kind.startswith(word)
        ),
        "snapshot",
    )
    values = {
        "cadence": "weekly" if weekly else "daily",
        "weekday": weekday,
        "local_time": f"{hour:02}:{minute:02}",
        "timezone": timezone,
        "report_kind": report_kind,
        "previous": "truoc" in kind or "hom qua" in kind,
        "project_ids": chosen,
        "enabled": False,
    }
    try:
        calendar(values)
    except CnbError:
        return {"clarify": "Múi giờ cá nhân chưa hợp lệ. Kiểm tra trên Web trước; chưa tạo lịch."}
    return {"proposal": values}
