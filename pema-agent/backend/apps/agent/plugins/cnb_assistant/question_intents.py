"""Literal current-owner question requests. No model, history, or inferred group audience."""

import re

from .owner_commands import META_QUESTION, NEGATED

REQUEST = re.compile(r"\bhỏi\s+(.+)$", re.I | re.S)
GROUP = re.compile(r"\s+(?:trong|ở|trên)\s+nhóm\s+", re.I)
REPORT = re.compile(r"\s+(?:rồi|và)\s+báo(?:\s+lại)?(?:\s+cho)?\s+(?:tôi|mình)\s*$", re.I)
HELP = "Bạn ghi rõ “Hỏi [tên người] trong nhóm [tên nhóm]: [câu hỏi]”. Thêm “rồi báo tôi” trước dấu hai chấm nếu muốn nhận kết quả Zalo riêng. Mình chỉ soạn nháp; bạn duyệt tại Web → Hỏi & theo dõi trước khi gửi."


def question_request(message):
    match = REQUEST.search(message)
    if match and re.match(r"(?:về|tại sao|vì sao|làm sao)\b", match[1], re.I):
        return False
    return bool(
        match
        and (
            GROUP.search(match[1])
            or REPORT.search(match[1])
            or re.fullmatch(
                r"\s*(?:(?:hãy|nhờ bạn|bạn|giúp tôi|tôi muốn|nhờ)\s+)*", message[: match.start()], re.I
            )
        )
    )


def parse_question(message, targets):
    match = REQUEST.search(message)
    if not match or not question_request(message):
        return None
    prefix = message[: match.start()]
    if NEGATED.search(prefix) or META_QUESTION.search(prefix):
        return {"clarify": "Mình chưa tạo câu hỏi vì tin đang là ví dụ, trích dẫn hoặc có phủ định. " + HELP}
    if re.search(r"\b(?:ngày mai|mai|lúc)\b|\b(?:sau|trong)\s*\d+|\d{1,2}\s*(?:h|giờ|:)", prefix, re.I):
        return {
            "clarify": "Chưa hỗ trợ hẹn giờ gửi câu hỏi. Nháp chỉ gửi sau khi bạn duyệt trên Web. " + HELP
        }
    if not re.fullmatch(r"\s*(?:(?:hãy|nhờ bạn|bạn|giúp tôi|tôi muốn|nhờ)\s+)*", prefix, re.I):
        return {"clarify": "Chưa tạo câu hỏi từ câu đang mô tả. " + HELP}
    parts = re.split(r"[:\n]", match[1], maxsplit=1)
    if len(parts) != 2:
        return {"clarify": HELP}
    heading, question = parts[0].strip(), parts[1].strip()
    report = bool(REPORT.search(heading))
    heading = REPORT.sub("", heading)
    destination = GROUP.split(heading, maxsplit=1)
    if len(destination) != 2 or not question:
        return {"clarify": HELP}
    name, group = (" ".join(value.split()).strip(' "“”') for value in destination)
    found = [target for target in targets if " ".join(target["title"].split()).casefold() == group.casefold()]
    if len(found) != 1:
        return {
            "clarify": "Tên nhóm chưa rõ, bị trùng hoặc chưa được cho phép trên tài khoản Zalo này. Chọn đúng nhóm ở Web → Hỏi & theo dõi; chưa tạo hoặc gửi câu hỏi."
        }
    if not name or len(name) > 100 or len(question) > 600:
        return {"clarify": "Tên người tối đa100ký tự, câu hỏi từ1đến600ký tự. Chưa tạo hoặc gửi câu hỏi."}
    return {"conversation_id": found[0]["id"], "recipient": name, "question": question, "report": report}
