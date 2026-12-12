"""One canonical reviewed question draft from an authorized private owner event."""

from .group_questions import GroupQuestions
from .question_intents import parse_question


class QuestionDrafts:
    def __init__(self, plugin):
        self.plugin = plugin
        self.questions = GroupQuestions(plugin)

    async def prepare_on(self, conn, actor, row, policy):
        options = await self.questions.publications.targets(actor, conn=conn, channel=policy["channel"])
        parsed = parse_question(row["body"], options)
        if not parsed or "clarify" in parsed:
            return parsed or {"clarify": "Bạn muốn hỏi ai, câu gì và trong nhóm nào? Chưa gửi câu hỏi."}
        target = await self.questions.publications.target_on(conn, actor, parsed["conversation_id"])
        candidates = await self.questions.publications.rows(
            conn,
            """SELECT i.id,i.external_id,p.name FROM agent_rt.cnb_identity i JOIN agent_rt.cnb_person p
            ON (p.tenant_id,p.agent,p.id)=(i.tenant_id,i.agent,i.person_id)
            WHERE i.tenant_id=:tenant AND i.agent=:agent AND i.provider='zalo'
            AND i.account=:account AND i.confirmed_by=:owner""",
            {"account": target["channel"].removeprefix("zalo-"), "owner": actor.subject},
        )
        name = parsed["recipient"].casefold()
        uid = parsed["recipient"][4:] if name.startswith("uid ") else None
        matched = [
            person
            for person in candidates
            if (person["external_id"] == uid if uid else " ".join(person["name"].split()).casefold() == name)
        ]
        if len(matched) != 1:
            return {
                "clarify": "Người nhận chưa được xác minh, tên bị trùng hoặc có nhiều UID trên tài khoản này. Mở Con người để chọn đúng nick, rồi Hỏi & theo dõi để soạn câu hỏi. Mình chưa tạo hoặc gửi câu hỏi; không tự chọn theo tên hiển thị."
            }
        made = await self.questions.create_on(
            conn,
            actor,
            {
                "conversation_id": target["id"],
                "identity_id": matched[0]["id"],
                "question": parsed["question"],
                "wait_minutes": 60,
                "request_key": "dm-question-" + row["event_id"],
                "result_route": "zalo" if parsed["report"] else "web",
                "result_identity_id": policy["identity_id"] if parsed["report"] else None,
            },
            origin={**policy, "event_id": row["event_id"], "received_at": row["received_at"]},
        )
        return {
            "id": made["publication_id"],
            "text": f"Đã soạn nháp câu hỏi cho {matched[0]['name']} trong nhóm {target['title']}, chưa gửi. Mở Web → CNB Assistant → Hỏi & theo dõi, kiểm tra đúng UID/nhóm, nội dung và duyệt gửi một lần. Nếu bộ theo dõi đang tắt, bạn bật trên Web trước khi duyệt. Hạn chờ1giờ từ lúc tạo nháp. Kết quả {'báo riêng vào chính chat Zalo này và lưu Web' if parsed['report'] else 'chỉ lưu Web'}. Quyền hoặc tin gốc thay đổi sẽ chặn câu hỏi; không tự hỏi thêm hoặc xác nhận hoàn tất việc.",
        }
