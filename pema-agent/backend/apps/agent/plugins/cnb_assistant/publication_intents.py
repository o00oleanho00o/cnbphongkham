"""Draft only the literal current owner request; never generate public text from private memory."""

import re

from .owner_commands import META_QUESTION, NEGATED

REQUEST = re.compile(
    r"\b(?:nhắc\s+(?:lên|vào|trên|tới)|gửi(?:\s+(?:tin nhắn|tin|thông báo))?(?:\s+(?:lên|vào|tới|cho))?|thông báo\s+(?:lên|vào|tới|cho))\s+nhóm\s+(.+)$",
    re.I | re.S,
)


def publication_request(message):
    return bool(REQUEST.search(message))


def parse_publication(message, targets):
    match = REQUEST.search(message)
    if not match:
        return None
    prefix = message[: match.start()]
    if NEGATED.search(prefix) or META_QUESTION.search(prefix):
        return {
            "clarify": "Mình chưa tạo thông báo vì tin đang là ví dụ, trích dẫn hoặc có phủ định. Bạn gửi yêu cầu muốn thực hiện rõ ràng nhé."
        }
    if re.search(r"\b(?:ngày mai|mai|sau\s*\d+|lúc)\b|\d{1,2}\s*(?:h|giờ|:)", prefix, re.I):
        return {
            "clarify": "Thông báo nhóm hiện chỉ gửi ngay sau khi bạn duyệt trên Web, chưa đặt lịch gửi tương lai. Chưa có tin nào được gửi."
        }
    tail = match[1].strip()
    pieces = re.split(r"[:\n]", tail, maxsplit=1)
    selected = None
    if len(pieces) == 2:
        name, body = pieces[0].strip(), pieces[1].strip()
        found = [t for t in targets if t["title"].strip().casefold() == name.casefold()]
        if len(found) == 1:
            selected = found[0]
    else:
        found = [
            t
            for t in targets
            if t["title"].strip() and re.match(re.escape(t["title"].strip()) + r"(?=\s|[,]|$)", tail, re.I)
        ]
        if found:
            longest = max(len(t["title"].strip()) for t in found)
            found = [t for t in found if len(t["title"].strip()) == longest]
        if len(found) == 1:
            selected = found[0]
            body = tail[len(selected["title"].strip()) :].strip(" ,")
        else:
            body = ""
    if len(body) > 1000:
        return {
            "clarify": "Nội dung thông báo tối đa1000ký tự. Bạn rút gọn hoặc tạo bản nháp trên Web nhé; chưa gửi tin."
        }
    return {"conversation_id": selected["id"] if selected else None, "public_text": body}
