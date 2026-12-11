"""Only a current explicit report request enables the private report writer tool."""

import re

from .owner_commands import NEGATED


def report_request(message):
    match = re.search(r"\bbáo\s+cáo\b", message, re.I)
    if not match:
        return False
    prefix = message[: match.start()]
    suffix = message[match.end() :]
    if (
        NEGATED.search(prefix)
        or re.search(r"\b(?:đừng|không|chưa|hủy|huỷ)\s+(?:tạo|lưu|lập|thực hiện|tổng hợp)\b", suffix, re.I)
        or re.search(
            r'["“‘”]|\b(?:cách|hướng dẫn|trích dẫn|trong tài liệu|đã yêu cầu|đã bảo)\b', message, re.I
        )
    ):
        return False
    if re.match(r"\s*(?:là gì|có nghĩa|gồm những|khác gì)", suffix, re.I):
        return False
    return not prefix.strip() or bool(
        re.search(r"\b(?:tổng hợp|lập|tạo|xem|muốn|cần|cho tôi|cho mình|gửi tôi|gửi mình)\b", prefix, re.I)
    )
