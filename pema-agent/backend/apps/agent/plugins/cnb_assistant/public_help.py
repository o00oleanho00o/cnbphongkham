"""Small public onboarding replies. Neither message text nor the model grants a capability."""

from __future__ import annotations

import re
import unicodedata


def question_kind(question: str) -> str | None:
    normalized = "".join(
        char for char in unicodedata.normalize("NFD", question.lower()) if not unicodedata.combining(char)
    ).replace("đ", "d")
    normalized = " ".join(re.sub(r"[^a-z0-9@ ]", " ", normalized).split())
    # An @mention/name may precede the intent. Do not match arbitrary requests after it:
    # "chào bạn, dự án thế nào?" still needs the normal scoped answer pathway.
    polite = r"(?: (?:vay|the|nhi|a|ah|nhe|nha|di|nao|mot chut)){0,3}"
    patterns = {
        "identity": r"(?:ban la ai|em la ai|agent la ai|tro ly la ai|ban ten (?:la )?gi|gioi thieu (?:ve )?(?:ban than|ban)|who are you)",
        "capabilities": r"(?:ban (?:co the )?lam (?:duoc )?(?:gi|nhung gi)|em (?:co the )?lam (?:duoc )?gi|ban (?:co the )?giup (?:toi|minh) (?:nhung gi|the nao|nhu the nao)|huong dan (?:su dung|dung) (?:ban|tro ly)|what can you do)",
        "greeting": r"(?:hi|hello|xin chao|chao ban|chao em|chao tro ly)",
    }
    for kind, pattern in patterns.items():
        match = re.search(r"(?:^| )" + pattern + polite + r"$", normalized)
        if match and (kind != "greeting" or match.start() == 0 or normalized.startswith("@")):
            return kind
    return None


def public_reply(kind: str, profile: dict, capabilities: dict) -> str:
    name = " ".join(str(profile.get("assistant_name") or "CNB Assistant").split())[:80]
    role = " ".join(str(profile.get("assistant_role") or "Trợ lý điều hành cá nhân").split())[:180]
    if kind == "identity":
        return f"Mình là {name}. Vai trò của mình là {role.rstrip('.')}. Trong nhóm, mình chỉ chia sẻ thông tin đã được chủ workspace cho phép. Bạn cần mình hỗ trợ việc gì?"
    if kind == "greeting":
        return f"Chào bạn, mình là {name}. Bạn có thể hỏi thông tin đã được chủ cho phép chia sẻ trong nhóm, hoặc hỏi “bạn làm được gì?” để xem cách dùng trợ lý."
    lines = [
        f"Mình là {name}. Trong nhóm, mình trả lời thông tin chủ đã cho phép chia sẻ.",
        "• Chủ đã xác minh UID có thể nói “lên lịch ngày mai họp lúc 9h” để ghi việc. Ghi lịch công việc chưa phải đặt lời nhắc đúng giờ.",
        "• Thảo luận hồ sơ, tài liệu và các dự án: chủ dùng AI Chat riêng trên Web"
        + (" hoặc chat Zalo riêng đã bật." if capabilities.get("owner_dm_enabled") else "."),
    ]
    if capabilities.get("reminders_enabled"):
        lines.append(
            "• Nhắc đúng giờ: chủ mở Lịch & nhắc hẹn"
            + (
                " hoặc nhắn riêng “nhắc tôi sau 10 phút…”."
                if capabilities.get("owner_dm_enabled")
                else " trên Web."
            )
        )
    if capabilities.get("report_generation_enabled"):
        lines.append(
            "• Báo cáo riêng: chủ mở Báo cáo"
            + ("; đặt giờ lặp tại Lịch báo cáo." if capabilities.get("digests_enabled") else " trên Web.")
        )
    if capabilities.get("publications_enabled"):
        lines.append("• Gửi thông báo nhóm: chủ dùng Gửi lên nhóm, xem đúng đích/nội dung rồi duyệt gửi.")
    if capabilities.get("group_questions_enabled"):
        lines.append(
            "• Hỏi một người và nhận kết quả riêng: chủ dùng Hỏi & theo dõi, chọn UID và duyệt câu hỏi."
        )
    if capabilities.get("public_research_enabled"):
        lines.append("• Tìm hiểu nguồn công khai: chủ mở Nghiên cứu Web, kiểm tra câu tìm rồi xác nhận.")
    return "\n".join(lines)
