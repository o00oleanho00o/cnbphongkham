"""Literal research proposals only. Parsing never authorizes browsing or sends anything."""

from __future__ import annotations

import re
import unicodedata

from .domain import CnbError
from .research import public_url

REQUEST = re.compile(
    r"\b(?P<verb>tim\s+hieu(?:\s+ve)?|nghien\s+cuu(?:\s+ve)?|tim(?:\s+kiem)?\s+tren\s+web|doc\s+(?:lien\s+ket|trang\s+web))(?=\s|:|$)",
    re.I,
)
POLITE = re.compile(
    r"\s*(?:(?:hay|nho ban|ban(?: co the)?|giup toi|toi muon|nho|xin|lam on|co the)\s+)*$", re.I
)
BLOCKED_PREFIX = re.compile(
    r"\b(?:dung|khong|chua|huy|vi du|gia su|trich dan|cach|huong dan|cau lenh|ngay mai|mai|luc|sau\s*\d+|moi ngay|moi tuan)\b|[\"“‘]",
    re.I,
)
HELP = (
    "Bạn ghi rõ “Tìm hiểu: [chủ đề]” hoặc “Đọc liên kết: [URL HTTPS công khai]”. "
    "Đây chỉ là đề xuất để bạn kiểm tra câu tìm và xác nhận trên Web → Nghiên cứu Web; chưa truy cập mạng."
)


def _fold_with_offsets(message: str) -> tuple[str, list[int]]:
    folded, offsets = [], []
    for index, char in enumerate(message[:10001]):
        for plain in unicodedata.normalize("NFD", char.casefold()).replace("đ", "d"):
            if not unicodedata.combining(plain):
                folded.append(plain)
                offsets.append(index)
    return "".join(folded), offsets


def research_request(message: str) -> bool:
    folded, _ = _fold_with_offsets(message)
    match = REQUEST.search(folded)
    if not match:
        return False
    prefix = folded[: match.start()]
    if re.search(
        r"\b(?:nhac\s+(?:toi|minh)|len\s+lich|tao\s+(?:task|viec|cong\s+viec)|hoi\s+.+\s+nhom|(?:gui|nhac|thong\s+bao)\s+.+\s+nhom)\b",
        prefix,
    ):
        return False
    if not (POLITE.fullmatch(prefix) or BLOCKED_PREFIX.search(prefix)):
        return False
    return not re.match(r"\s*:?[\s]*(?:la gi|la sao|co nghia gi)\b", folded[match.end() :])


def parse_research(message: str) -> dict | None:
    """Return an unapproved, editable literal proposal; identity/project/permission live elsewhere."""
    if not research_request(message):
        return None
    if len(message) > 10000:
        return {"clarify": "Tin nhắn quá dài để nhận diện yêu cầu nghiên cứu. " + HELP}
    folded, offsets = _fold_with_offsets(message)
    match = REQUEST.search(folded)
    assert match is not None
    prefix = folded[: match.start()]
    if not POLITE.fullmatch(prefix):
        return {"clarify": "Chưa tạo đề xuất từ ví dụ, trích dẫn, phủ định hoặc lệnh hẹn tương lai. " + HELP}
    end = offsets[match.end() - 1] + 1
    while end < len(message) and unicodedata.combining(message[end]):
        end += 1
    query = message[end:].lstrip()
    if query.startswith(":"):
        query = query[1:].lstrip()
    query = query.rstrip()
    tail, _ = _fold_with_offsets(query)
    if re.search(
        r"\b(?:roi|va)\s+(?:gui|nhan|dang|thong bao|nhac|hoi)\b|\b(?:dung|khong|chua)\s+(?:thuc hien|tra cuu|tim kiem|gui)\b|\bchi (?:la vi du|hoi cach)\b",
        tail,
    ):
        return {
            "clarify": "Yêu cầu có bước gửi/nhắn hoặc phủ định cần làm rõ riêng. Chưa nghiên cứu hay gửi tin. "
            + HELP
        }
    mode = "url" if match["verb"].startswith("doc") else "search"
    if not query or "\x00" in query or len(query) > (2000 if mode == "url" else 400):
        return {"clarify": "Cần chủ đề tối đa 400 ký tự hoặc URL HTTPS tối đa 2.000 ký tự. " + HELP}
    if mode == "url":
        try:
            public_url(query)
        except CnbError:
            return {"clarify": "Liên kết phải là HTTPS công khai, không kèm mật khẩu hoặc token. " + HELP}
    return {"proposal": {"mode": mode, "query": query, "confirm_public": False}}
