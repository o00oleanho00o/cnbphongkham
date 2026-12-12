"""Verified-owner commands. Group output uses only the owner's current public request."""

from __future__ import annotations

import re
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from .domain import ActorContext
from .work import WorkService

COMMAND = re.compile(
    r"\b(lên lịch|tạo (?:task|việc|công việc)|thêm (?:task|việc|công việc)|ghi (?:việc|lịch)|nhắc\s+(?:tôi|mình))\b",
    re.I,
)
ANNOUNCE = re.compile(
    r"\b(?:nhắc|thông báo(?: cho)?)\s+(?:mọi người|cả nhóm|mọi thành viên)(?:\s+rằng)?\s*[:,]?\s*(.+)$",
    re.I | re.S,
)
NEGATED = re.compile(r"\b(?:đừng|không|chưa|hủy|huỷ|ví dụ|giả sử|trích dẫn)\b", re.I)
META_QUESTION = re.compile(
    r"\b(?:hỏi|cách|câu lệnh|hoạt động|hướng dẫn|bạn nghĩ|đã yêu cầu|đã bảo)\b|[\"“‘]", re.I
)
NAMED_ANNOUNCE = re.compile(r"\bnhắc\s+(?:lên|vào|trên|tới)\s+nhóm\s+(.+)$", re.I | re.S)


def is_owner_command(message):
    return bool(COMMAND.search(message) or ANNOUNCE.search(message) or NAMED_ANNOUNCE.search(message))


def parse_owner_task(message, at, timezone="Asia/Ho_Chi_Minh"):
    matched = COMMAND.search(message)
    if not matched:
        return None
    if (
        NEGATED.search(message[: matched.start()]) or META_QUESTION.search(message[: matched.start()])
    ) or re.search(r"\b(?:không thực hiện|đừng thực hiện)\b", message, re.I):
        return {
            "clarify": "Mình chưa tạo việc hoặc lịch vì tin nhắn đang mô tả/ví dụ hoặc có phủ định. Bạn hãy gửi lại lệnh muốn thực hiện rõ ràng."
        }
    body = message[matched.end() :].strip(" :,.")
    if not body:
        return {"clarify": "Bạn muốn ghi việc gì? Chưa có việc nào được tạo."}
    if re.match(r"cho (?!tôi\b|mình\b|tớ\b)", body, re.I) or re.search(r"\bgiao cho\b", body, re.I):
        return {
            "clarify": "Lệnh này có người thực hiện khác. Bạn chọn đúng hồ sơ người trong Công việc trên Web để tránh giao nhầm; mình chưa tạo hoặc gửi giao việc."
        }
    local = (at or datetime.now(UTC)).astimezone(ZoneInfo(timezone))
    day = None
    if re.search(r"\bngày mai\b|\bmai\b", body, re.I):
        day = local.date() + timedelta(days=1)
    elif re.search(r"\bhôm nay\b", body, re.I):
        day = local.date()
    else:
        date = re.search(r"(?<!\d)(\d{1,2})/(\d{1,2})(?:/(\d{4}))?(?!\d)", body)
        if date:
            try:
                day = datetime(int(date[3] or local.year), int(date[2]), int(date[1])).date()
            except ValueError:
                return {
                    "clarify": "Ngày không hợp lệ. Bạn cho biết lại ngày/tháng và giờ nhé; chưa có lịch nào được tạo."
                }
    clock = re.search(r"(?<!\d)(\d{1,2})\s*(?:h|giờ|:)(?:\s*(\d{1,2}))?", body, re.I)
    if "lịch" in matched[0].lower() or "nhắc" in matched[0].lower():
        if not day or not clock:
            return {
                "clarify": "Bạn muốn đặt lịch vào ngày nào, lúc mấy giờ (giờ Việt Nam)? Chưa có lịch nào được tạo."
            }
    due = None
    if clock:
        if not day:
            return {
                "clarify": "Đã có giờ nhưng chưa có ngày. Bạn cho biết ngày của công việc nhé; chưa có lịch nào được tạo."
            }
        try:
            due = datetime(
                day.year, day.month, day.day, int(clock[1]), int(clock[2] or 0), tzinfo=ZoneInfo(timezone)
            )
        except ValueError:
            return {
                "clarify": "Giờ không hợp lệ. Bạn cho biết giờ từ 00:00 đến 23:59 nhé; chưa có lịch nào được tạo."
            }
        if due < local - timedelta(minutes=1):
            return {
                "clarify": "Thời điểm này đã qua theo giờ Việt Nam. Bạn xác nhận lại ngày/giờ muốn đặt nhé; chưa có lịch nào được tạo."
            }
    title = body
    if clock:
        title = title[: clock.start()] + title[clock.end() :]
    title = re.sub(
        r"\b(?:ngày mai|mai|hôm nay|cho tôi|cho mình|lúc)\b|(?<!\d)\d{1,2}/\d{1,2}(?:/\d{4})?(?!\d)",
        " ",
        title,
        flags=re.I,
    )
    title = " ".join(title.split()).strip(" ,.") or "Lịch hẹn của chủ workspace"
    return {"title": title[:500], "due_at": due}


class OwnerCommands:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def identity_on(self, conn, row):
        return (
            (
                await conn.execute(
                    text("""SELECT i.id,i.confirmed_by FROM agent_rt.cnb_event e
          JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
          JOIN agent_rt.cnb_identity i ON i.tenant_id=e.tenant_id AND i.agent=e.agent AND i.provider='zalo'
            AND i.account=substr(c.channel,6) AND i.external_id=e.sender_id
          JOIN agent_rt.cnb_workspace_owner o ON (o.tenant_id,o.agent,o.person_id)=(i.tenant_id,i.agent,i.person_id)
          WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.id=:event AND e.project_id=:project
            AND e.origin='inbound' AND c.channel LIKE 'zalo-%' AND i.is_owner AND i.confirmed_by=c.approved_by
          FOR SHARE OF i,o"""),
                    {**self.scope, "event": row["event_id"], "project": row["project_id"]},
                )
            )
            .mappings()
            .first()
        )

    async def prepare(self, row, conn):
        if not is_owner_command(row["body"]):
            return None
        identity = await self.identity_on(conn, row)
        if not identity:
            return {
                "text": "Mình chỉ nhận lệnh ghi việc hoặc nhắc nhóm từ chủ workspace đã xác minh. Chủ mở Con người trên Web, chọn đúng nick từ danh bạ/thành viên và xác nhận UID; tên hiển thị không đủ để cấp quyền.",
                "owner_command": False,
                "owner_identity_id": None,
            }
        response = {"owner_command": True, "owner_identity_id": identity["id"]}
        announcement = ANNOUNCE.search(row["body"])
        named = NAMED_ANNOUNCE.search(row["body"])
        if announcement or named:
            if named:
                target = named[1].strip()
                title = row.get("conversation_title", "").strip()
                if not title or not re.match(re.escape(title) + r"(?=\s|[:,]|$)", target, re.I):
                    return {
                        **response,
                        "text": "Mình chỉ có thể thực hiện lệnh nhắc trực tiếp trong nhóm đang nhận lệnh. Bạn mở đúng nhóm và @ mình với nội dung cần nhắc; chưa có thông báo nào được gửi sang nhóm khác.",
                    }
                content = target[len(title) :].strip(" ,:")
                announcement = named
            else:
                content = announcement[1].strip()
            prefix = row["body"][: announcement.start()]
            if NEGATED.search(prefix) or META_QUESTION.search(prefix):
                return {
                    **response,
                    "text": "Mình chưa gửi lời nhắc vì tin nhắn đang mô tả/ví dụ hoặc có phủ định. Để thông báo ngay trong nhóm này, chủ đã xác minh hãy @ mình và ghi “nhắc mọi người” kèm nội dung muốn gửi.",
                }
            if re.search(r"\b(?:ngày mai|mai|lúc|sau \d+)\b|\d{1,2}\s*(?:h|giờ|:)", prefix, re.I):
                return {
                    **response,
                    "text": "Bạn đang yêu cầu gửi lời nhắc ở một thời điểm tương lai. Luồng gửi tự động chưa được bật; mình chưa gửi hoặc đặt lịch nhắc. Nếu muốn thông báo ngay trong nhóm này, hãy nói “nhắc mọi người ...”.",
                }
            body = content
            if not body:
                return {**response, "text": "Bạn muốn nhắc cả nhóm nội dung gì? Mình chưa gửi thông báo."}
            if len(body) > 750:
                return {
                    **response,
                    "text": "Nội dung thông báo hơi dài. Bạn rút gọn còn tối đa 750 ký tự nhé; mình chưa gửi thông báo.",
                }
            return {**response, "text": "Nhắc cả nhóm: " + body[0].upper() + body[1:]}
        from .reminders import REMIND, ReminderService

        if REMIND.search(row["body"]):
            return {**response, "text": await ReminderService(self.plugin).command_on(conn, row, identity)}
        parsed = parse_owner_task(
            row["body"], row.get("source_at") or row["received_at"], row.get("timezone") or "Asia/Ho_Chi_Minh"
        )
        if "clarify" in parsed:
            zone = row.get("timezone") or "Asia/Ho_Chi_Minh"
            label = "giờ Việt Nam" if zone in ("Asia/Ho_Chi_Minh", "Asia/Saigon") else zone
            return {**response, "text": parsed["clarify"].replace("giờ Việt Nam", label)}
        actor = ActorContext(identity["confirmed_by"], "owner", project_id=row["project_id"])
        result = await WorkService(self.plugin).create_task_on(
            conn,
            actor,
            row["project_id"],
            {**parsed, "kind": "owner", "command_event_id": row["event_id"], "quote": row["body"][:10000]},
        )
        if result.get("duplicate"):
            return {
                **response,
                "text": "Yêu cầu này đã được ghi nhận trước đó. Bạn xem Công việc trên Web để biết trạng thái hiện tại; mình không tạo trùng.",
            }
        zone = row.get("timezone") or "Asia/Ho_Chi_Minh"
        label = "giờ Việt Nam" if zone in ("Asia/Ho_Chi_Minh", "Asia/Saigon") else zone
        when = (
            parsed["due_at"].strftime("%d/%m/%Y %H:%M") + f" ({label})"
            if parsed["due_at"]
            else "chưa đặt hạn"
        )
        return {
            **response,
            "text": f"Đã lưu việc «{parsed['title']}» — {when}. Bạn xem trong Công việc. "
            + (
                "Yêu cầu này chưa đặt lời nhắc. Để được nhắc đúng giờ, hãy nói “nhắc tôi…” kèm thời điểm hoặc dùng Lịch & nhắc hẹn trên Web."
                if getattr(self.plugin.ctx, "config", {}).get("reminders_enabled", False)
                else "Đây là lịch nội bộ; thông báo nhắc tự động chưa được bật."
            ),
        }
