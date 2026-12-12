"""Explicit private reminders, durable occurrence queue, no group or staff destination."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text

from .connector_auth import ConnectorAdmin
from .domain import ActorContext, CnbError
from .owner_access import OwnerAccess
from .owner_commands import META_QUESTION, NEGATED, parse_owner_task

REMIND = re.compile(r"\bnhắc\s+(?:tôi|mình)\b", re.I)
RELATIVE = re.compile(r"\bsau\s*(\d{1,5})\s*(phút|giờ|ngày)\b", re.I)
CLOCK = re.compile(r"(?<!\d)\d{1,2}\s*(?:h|giờ|:)(?:\s*\d{1,2})?", re.I)


def parse_reminder(message, at, timezone="Asia/Ho_Chi_Minh"):
    matched = REMIND.search(message)
    if not matched:
        return None
    prefix = message[: matched.start()]
    if (
        NEGATED.search(prefix)
        or META_QUESTION.search(prefix)
        or re.search(r"\b(?:không thực hiện|đừng thực hiện)\b", message, re.I)
    ):
        return {
            "clarify": "Mình chưa đặt nhắc vì tin nhắn có phủ định, trích dẫn hoặc đang hỏi về cách dùng. Bạn gửi lại yêu cầu muốn thực hiện nhé."
        }
    polite = re.fullmatch(r"\s*(?:(?:hãy|bạn|có thể|giúp tôi|nhờ bạn|nhờ|làm ơn|tôi muốn)\s+)*", prefix, re.I)
    mention = (
        prefix.lstrip().startswith("@")
        and len(prefix) <= 100
        and not re.search(r"[\r\n:;.!?]|\b(?:đã|hôm qua|nói|kể|bảo|rằng)\b", prefix, re.I)
    )
    if not polite and not mention:
        return {
            "clarify": "Tin đang kể lại hoặc chưa rõ là yêu cầu hiện tại. Bạn ghi “nhắc tôi…” kèm một thời điểm và nội dung; chưa đặt nhắc."
        }
    if not at or at.tzinfo is None:
        raise ValueError("Reminder parsing requires a timezone-aware source time")
    try:
        local = at.astimezone(ZoneInfo(timezone))
    except (ZoneInfoNotFoundError, ValueError):
        return {"clarify": "Múi giờ chưa hợp lệ. Kiểm tra trên Web trước khi đặt nhắc."}
    body = message[matched.end() :].strip(" ,:.")
    if re.match(r"(?:(?:từ|vào)\s+)?(?:mỗi|hằng|hàng)\s*(?:ngày|sáng|tuần|tháng)\b", body, re.I):
        return {
            "clarify": "Nhắc hẹn hiện hỗ trợ một lần. Bạn nêu một ngày/giờ cụ thể; mình chưa tạo lịch lặp hoặc lời nhắc."
        }
    relatives = list(RELATIVE.finditer(body))
    if len(relatives) > 1:
        return {
            "clarify": "Có nhiều khoảng thời gian trong yêu cầu. Chọn một thời điểm muốn được nhắc; chưa đặt nhắc."
        }
    relative = relatives[0] if relatives else None
    if relative:
        before = body[: relative.start()]
        if CLOCK.search(before) or re.search(r"\b(?:ngày mai|hôm nay|mai)\b|\d{1,2}/\d{1,2}", before, re.I):
            return {
                "clarify": "Yêu cầu có cả giờ cụ thể và khoảng chờ. Bạn chọn một cách đặt thời điểm; chưa đặt nhắc."
            }
        amount = int(relative[1])
        unit = relative[2].lower()
        seconds = amount * {"phút": 60, "giờ": 3600, "ngày": 86400}[unit]
        if not 1 <= amount or seconds > 366 * 86400:
            return {"clarify": "Thời gian nhắc phải lớn hơn0 và tối đa366ngày. Chưa đặt nhắc."}
        title = (body[: relative.start()] + " " + body[relative.end() :]).strip(" ,:.")
        if not title:
            return {"clarify": "Bạn muốn mình nhắc việc gì? Chưa có nhắc hẹn nào được tạo."}
        return {
            "title": " ".join(title.split())[:500],
            "remind_at": (at.astimezone(UTC) + timedelta(seconds=seconds)).astimezone(local.tzinfo),
        }
    body = re.sub(r"\b(mai|nay)(?=\d)", r"\1 ", body, flags=re.I)
    if len(list(CLOCK.finditer(body))) > 1:
        return {"clarify": "Có nhiều giờ trong yêu cầu. Bạn chọn một ngày/giờ cụ thể; chưa đặt nhắc."}
    parsed = parse_owner_task("nhắc tôi " + body, at, timezone)
    if "clarify" in parsed:
        return parsed
    if parsed["title"] == "Lịch hẹn của chủ workspace":
        return {"clarify": "Bạn muốn mình nhắc việc gì vào thời điểm này? Chưa có nhắc hẹn nào được tạo."}
    plain = parsed["due_at"].replace(tzinfo=None)
    choices = set()
    for fold in (0, 1):
        candidate = plain.replace(tzinfo=local.tzinfo, fold=fold).astimezone(UTC)
        if candidate.astimezone(local.tzinfo).replace(tzinfo=None) == plain:
            choices.add(candidate)
    if len(choices) != 1:
        return {
            "clarify": "Giờ này không tồn tại hoặc bị lặp do đổi giờ mùa hè. Chọn giờ rõ trên Web hoặc dùng “sau … phút/giờ”; chưa đặt nhắc."
        }
    return {"title": parsed["title"], "remind_at": parsed["due_at"]}


class ReminderService:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}
        self.clock = clock or (lambda: datetime.now(UTC))

    async def owner_on(self, conn, actor):
        actor.require_owner()
        principals = (
            (
                await conn.execute(
                    text("""SELECT confirmed_by subject FROM agent_rt.cnb_workspace_owner WHERE tenant_id=:tenant AND agent=:agent
          UNION SELECT owner_subject subject FROM agent_rt.cnb_assistant_profile WHERE tenant_id=:tenant AND agent=:agent"""),
                    self.scope,
                )
            )
            .scalars()
            .all()
        )
        if any(subject != actor.subject for subject in principals):
            raise CnbError(403, "Nhắc hẹn riêng thuộc chủ workspace đã xác minh.")

    async def route_on(self, conn, identity_id, owner, *, lock=False):
        if not getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False):
            return None
        found = (
            (
                await conn.execute(
                    text("""SELECT a.conversation_id,c.thread_id FROM agent_rt.cnb_owner_dm a
          JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(a.tenant_id,a.agent,a.conversation_id)
          WHERE a.tenant_id=:tenant AND a.agent=:agent AND a.identity_id=:identity AND a.owner_subject=:owner"""),
                    {**self.scope, "identity": identity_id, "owner": owner},
                )
            )
            .mappings()
            .first()
        )
        if not found:
            return None
        policy = await OwnerAccess(self.plugin).active(
            found["conversation_id"], found["thread_id"], conn=conn, lock=lock
        )
        return policy if policy and policy["expires_at"] > self.clock() else None

    async def create(self, actor, values):
        async with self.plugin.db.engine.begin() as conn:
            return await self.create_on(conn, actor, values)

    async def create_on(self, conn, actor, values, *, event_id=None):
        await self.owner_on(conn, actor)
        if not getattr(self.plugin.ctx, "config", {}).get("reminders_enabled", False):
            raise CnbError(409, "Nhắc hẹn tự động đang tắt trên server. Chưa tạo nhắc và chưa gửi tin.")
        runtime = (
            await conn.execute(
                text(
                    "SELECT last_error_code FROM agent_rt.cnb_reminder_runtime WHERE tenant_id=:tenant AND agent=:agent"
                ),
                self.scope,
            )
        ).scalar_one_or_none()
        if runtime:
            raise CnbError(503, "Bộ nhắc hẹn đang lỗi. Chưa tạo nhắc mới; kiểm tra trạng thái server trước.")
        title = str(values["title"]).strip()
        moment = values["remind_at"]
        if not title or len(title) > 500:
            raise CnbError(422, "Nội dung nhắc từ1 đến500ký tự.")
        if not isinstance(moment, datetime) or moment.tzinfo is None:
            raise CnbError(422, "Chọn thời điểm nhắc trong tương lai, có ngày/giờ và múi giờ.")
        zone = values.get("timezone") or "Asia/Ho_Chi_Minh"
        try:
            ZoneInfo(zone)
        except ZoneInfoNotFoundError:
            raise CnbError(422, "Múi giờ không hợp lệ.") from None
        route = values.get("route", "web")
        if route not in {"web", "zalo"}:
            raise CnbError(422, "Chỉ nhắc riêng trên Web hoặc Zalo của chủ, không gửi nhóm/nhân viên.")
        pid = (
            values.get("project_id")
            or hashlib.sha256(
                f"{self.plugin.tenant}:{self.plugin.agent}:owner-workspace".encode()
            ).hexdigest()[:32]
        )
        params = {
            **self.scope,
            "owner": actor.subject,
            "project": pid,
            "title": title,
            "at": moment,
            "zone": zone,
            "route": route,
            "identity": values.get("identity_id") if route == "zalo" else None,
            "request": values["request_id"],
            "event": event_id,
            "access": None,
        }
        canonical = {k: str(params[k]) for k in ("project", "title", "zone", "route", "identity")}
        canonical["at"] = moment.astimezone(UTC).isoformat()
        params.update(
            id=uuid.uuid4().hex,
            digest=hashlib.sha256(json.dumps(canonical, sort_keys=True).encode()).hexdigest(),
        )
        prior = (
            (
                await conn.execute(
                    text(
                        "SELECT id,status,revision,payload_hash FROM agent_rt.cnb_reminder WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner AND request_id=:request"
                    ),
                    params,
                )
            )
            .mappings()
            .first()
        )
        if prior:
            if prior["payload_hash"] != params["digest"]:
                raise CnbError(409, "Mã yêu cầu đã dùng cho nhắc hẹn khác. Tải lại trước khi lưu.")
            return {
                "id": prior["id"],
                "status": prior["status"],
                "revision": prior["revision"],
                "duplicate": True,
            }
        if moment <= self.clock() or moment > self.clock() + timedelta(days=366):
            raise CnbError(422, "Chọn thời điểm tương lai trong366ngày tới.")
        if not values.get("project_id"):
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_project(tenant_id,agent,id,title,kind,retention_days)
              VALUES(:tenant,:agent,:project,'Cá nhân · chủ workspace','inbox',30) ON CONFLICT DO NOTHING"""),
                params,
            )
        project = (
            await conn.execute(
                text(
                    "SELECT id FROM agent_rt.cnb_project WHERE tenant_id=:tenant AND agent=:agent AND id=:project AND status='active' FOR SHARE"
                ),
                params,
            )
        ).first()
        if not project:
            raise CnbError(404, "Chọn dự án đang hoạt động cho nhắc hẹn.")
        if route == "zalo":
            policy = await self.route_on(conn, params["identity"], actor.subject, lock=True)
            if not policy or moment >= policy["expires_at"]:
                raise CnbError(
                    422,
                    "Chat riêng chưa bật hoặc quyền sẽ hết hạn trước giờ nhắc. Bật/gia hạn đúng nick ở Thiết lập trợ lý, hoặc chọn nhắc trên Web.",
                )
            if event_id:
                received = (
                    (
                        await conn.execute(
                            text("""SELECT e.received_at,c.is_group FROM agent_rt.cnb_event e JOIN agent_rt.cnb_conversation c
                  ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
                  WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.id=:event AND e.project_id=:project"""),
                            params,
                        )
                    )
                    .mappings()
                    .first()
                )
                if received is None or (
                    not received["is_group"]
                    and moment >= received["received_at"] + timedelta(days=policy["retention_days"])
                ):
                    raise CnbError(
                        422,
                        "Giờ nhắc nằm ngoài thời hạn lưu tin chat riêng. Tạo nhắc trên Web hoặc điều chỉnh thời hạn lưu trước.",
                    )
            params["access"] = policy["revision"]
        inserted = (
            (
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_reminder(tenant_id,agent,id,owner_subject,project_id,title,remind_at,timezone,route,identity_id,access_revision,request_id,payload_hash,event_id)
          VALUES(:tenant,:agent,:id,:owner,:project,:title,:at,:zone,:route,:identity,:access,:request,:digest,:event)
          ON CONFLICT(tenant_id,agent,owner_subject,request_id) DO NOTHING RETURNING id,status,revision"""),
                    params,
                )
            )
            .mappings()
            .first()
        )
        if not inserted:
            prior = (
                (
                    await conn.execute(
                        text(
                            "SELECT id,status,revision,payload_hash FROM agent_rt.cnb_reminder WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner AND request_id=:request"
                        ),
                        params,
                    )
                )
                .mappings()
                .one()
            )
            if prior["payload_hash"] != params["digest"]:
                raise CnbError(409, "Mã yêu cầu đã dùng cho nhắc hẹn khác. Tải lại trước khi lưu.")
            return {
                "id": prior["id"],
                "status": prior["status"],
                "revision": prior["revision"],
                "duplicate": True,
            }
        await self.plugin._audit(conn, actor, "reminder.created", "reminder", params["id"])
        return {**dict(inserted), "remind_at": moment, "route": route, "scheduled": True, "sent": False}

    async def command_on(self, conn, row, identity):
        if row.get("source_at") and row["source_at"] > row["received_at"] + timedelta(minutes=5):
            return "Thời điểm nguồn tin chưa khớp thời gian nhận. Bạn xác nhận lại ngày và giờ muốn nhắc; mình chưa tạo nhắc hẹn."
        parsed = parse_reminder(
            row["body"], row.get("source_at") or row["received_at"], row.get("timezone") or "Asia/Ho_Chi_Minh"
        )
        if "clarify" in parsed:
            return parsed["clarify"]
        try:
            await self.create_on(
                conn,
                ActorContext(identity["confirmed_by"], "owner"),
                {
                    **parsed,
                    "project_id": row["project_id"],
                    "timezone": row.get("timezone") or "Asia/Ho_Chi_Minh",
                    "route": "zalo",
                    "identity_id": identity["id"],
                    "request_id": "message:" + row["event_id"],
                },
                event_id=row["event_id"],
            )
        except CnbError as error:
            return str(error)
        when = parsed["remind_at"].strftime("%d/%m/%Y %H:%M")
        return f"Đã đặt nhắc riêng «{parsed['title']}» lúc {when} ({row.get('timezone') or 'Asia/Ho_Chi_Minh'}). Mình sẽ nhắc qua đúng chat Zalo riêng của bạn nếu quyền còn hiệu lực. Bạn xem hoặc hủy tại Lịch & nhắc hẹn trên Web."

    async def list(self, actor, *, project_id="", status="", page=0):
        async with self.plugin.db.engine.connect() as conn:
            await self.owner_on(conn, actor)
        rows = await self.plugin._all(
            """SELECT r.id,r.title,r.project_id,p.title project_title,r.remind_at,r.timezone,r.route,
          r.status,r.revision,r.created_at,r.finished_at,r.acknowledged_at,r.error_code,r.prepared_text,
          i.account,i.external_id recipient_uid,a.expires_at route_expires_at,
          CASE WHEN p.status<>'active' THEN false WHEN r.route='web' THEN true ELSE coalesce(:dm_enabled AND a.enabled AND a.expires_at>now() AND a.revision=r.access_revision AND i.is_owner,false) END route_valid
          FROM agent_rt.cnb_reminder r JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(r.tenant_id,r.agent,r.project_id)
          LEFT JOIN agent_rt.cnb_owner_dm a ON (a.tenant_id,a.agent,a.identity_id)=(r.tenant_id,r.agent,r.identity_id)
          LEFT JOIN agent_rt.cnb_identity i ON (i.tenant_id,i.agent,i.id)=(r.tenant_id,r.agent,r.identity_id)
          WHERE r.tenant_id=:tenant AND r.agent=:agent AND r.owner_subject=:owner
          AND (:project='' OR r.project_id=:project) AND (:status='' OR r.status=:status)
          ORDER BY (r.status IN ('pending','blocked') OR (r.status='web_ready' AND r.acknowledged_at IS NULL)) DESC,r.remind_at,r.id LIMIT 51 OFFSET :offset""",
            {
                "owner": actor.subject,
                "project": project_id,
                "status": status,
                "offset": max(0, page) * 50,
                "dm_enabled": bool(getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False)),
            },
        )
        runtime = await self.plugin._all(
            "SELECT last_tick_at,last_error_code FROM agent_rt.cnb_reminder_runtime WHERE tenant_id=:tenant AND agent=:agent",
            {},
        )
        return {
            "runtime": runtime[0] if runtime else None,
            "reminders": rows[:50],
            "has_more": len(rows) > 50,
            "page": max(0, page),
            "worker_enabled": getattr(self.plugin.ctx, "config", {}).get("reminders_enabled", False),
            "owner_dm_enabled": bool(getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False)),
        }

    async def acknowledge(self, actor, reminder_id, revision):
        async with self.plugin.db.engine.begin() as conn:
            await self.owner_on(conn, actor)
            params = {
                **self.scope,
                "owner": actor.subject,
                "id": reminder_id,
                "revision": revision,
                "now": self.clock(),
            }
            result = (
                await conn.execute(
                    text("""UPDATE agent_rt.cnb_reminder SET acknowledged_at=:now,revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner AND id=:id AND revision=:revision
              AND status IN ('web_ready','unknown','blocked','expired') AND acknowledged_at IS NULL RETURNING revision"""),
                    params,
                )
            ).scalar_one_or_none()
            if result is None:
                raise CnbError(
                    409, "Nhắc chưa đến hạn, đã được xem hoặc trạng thái đã đổi. Tải lại để kiểm tra."
                )
            await self.plugin._audit(conn, actor, "reminder.web_acknowledged", "reminder", reminder_id)
        return {"id": reminder_id, "acknowledged_at": params["now"], "revision": result}

    async def cancel(self, actor, reminder_id, revision):
        actor.require_owner()
        async with self.plugin.db.engine.begin() as conn:
            await self.owner_on(conn, actor)
            row = (
                (
                    await conn.execute(
                        text("""UPDATE agent_rt.cnb_reminder SET status='canceled',revision=revision+1,finished_at=now(),prepared_text=NULL
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND owner_subject=:owner AND revision=:revision
              AND status IN ('pending','blocked') RETURNING revision"""),
                        {**self.scope, "id": reminder_id, "owner": actor.subject, "revision": revision},
                    )
                )
                .mappings()
                .first()
            )
            if not row:
                raise CnbError(
                    409,
                    "Nhắc đã đổi trạng thái hoặc có thể đã gửi. Tải lại để kiểm tra; không xác nhận thu hồi tin đã gửi.",
                )
            await self.plugin._audit(conn, actor, "reminder.canceled", "reminder", reminder_id)
        return {"id": reminder_id, "status": "canceled", "revision": row["revision"]}


class ReminderWorker:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.service = ReminderService(plugin, clock=clock)
        self.scope = self.service.scope

    async def heartbeat(self, error=None):
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_reminder_runtime(tenant_id,agent,last_tick_at,last_error_code)
              VALUES(:tenant,:agent,:now,:error) ON CONFLICT(tenant_id,agent) DO UPDATE SET last_tick_at=:now,last_error_code=:error"""),
                {**self.scope, "now": self.service.clock(), "error": error},
            )

    async def finish(self, conn, row, status, code=None):
        await conn.execute(
            text(
                "UPDATE agent_rt.cnb_reminder SET status=:status,error_code=:code,finished_at=:now,revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
            ),
            {**self.scope, "id": row["id"], "status": status, "code": code, "now": self.service.clock()},
        )
        await self.plugin._audit(
            conn,
            ActorContext("system:private-reminders", "observer"),
            "reminder." + status,
            "reminder",
            row["id"],
        )

    async def prepare_one(self):
        async with self.plugin.db.engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        text("""SELECT r.*,p.status project_status FROM agent_rt.cnb_reminder r
              JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(r.tenant_id,r.agent,r.project_id)
              WHERE r.tenant_id=:tenant AND r.agent=:agent AND r.status='pending' AND r.remind_at<=:now
              ORDER BY r.remind_at,r.id LIMIT 1 FOR UPDATE OF r SKIP LOCKED"""),
                        {**self.scope, "now": self.service.clock()},
                    )
                )
                .mappings()
                .first()
            )
            if not row:
                return {"status": "idle"}
            if row["remind_at"] < self.service.clock() - timedelta(minutes=15):
                await self.finish(conn, row, "expired", "missed_window")
                return {"status": "expired"}
            if row["project_status"] != "active":
                await self.finish(conn, row, "blocked", "project_archived")
                return {"status": "blocked"}
            if row["prepared_text"] is None:
                when = row["remind_at"].astimezone(ZoneInfo(row["timezone"])).strftime("%d/%m/%Y %H:%M")
                body = f"Nhắc hẹn: {row['title']}\nThời điểm: {when} ({row['timezone']})."
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_reminder SET prepared_text=:body,prepared_at=:now WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                    ),
                    {**self.scope, "id": row["id"], "body": body, "now": self.service.clock()},
                )
            return {"id": row["id"], "status": "prepared"}

    async def deliver(self, reminder_id, *, send=None):
        if not getattr(self.plugin.ctx, "config", {}).get("reminders_enabled", False):
            return {"status": "disabled"}
        async with self.plugin.db.engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        text("""SELECT r.*,p.status project_status FROM agent_rt.cnb_reminder r
              JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(r.tenant_id,r.agent,r.project_id)
              WHERE r.tenant_id=:tenant AND r.agent=:agent AND r.id=:id AND r.status='pending' AND r.prepared_text IS NOT NULL
              FOR UPDATE OF r SKIP LOCKED FOR SHARE OF p"""),
                        {**self.scope, "id": reminder_id},
                    )
                )
                .mappings()
                .first()
            )
            if not row:
                return {"status": "idle"}
            if row["project_status"] != "active" or row["remind_at"] > self.service.clock():
                await self.finish(conn, row, "blocked", "project_or_time_changed")
                return {"status": "blocked"}
            if row["remind_at"] < self.service.clock() - timedelta(minutes=15):
                await self.finish(conn, row, "expired", "missed_window")
                return {"status": "expired"}
            if row["route"] == "web":
                await self.finish(conn, row, "web_ready")
                return {"status": "web_ready"}
            policy = await self.service.route_on(conn, row["identity_id"], row["owner_subject"], lock=True)
            if not policy or policy["revision"] != row["access_revision"]:
                await self.finish(conn, row, "blocked", "owner_access_changed")
                return {"status": "blocked"}
            if row["event_id"]:
                source = (
                    (
                        await conn.execute(
                            text("""SELECT e.body,e.received_at,e.conversation_id,c.is_group,p.retention_days
                        FROM agent_rt.cnb_event e JOIN agent_rt.cnb_conversation c
                        ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
                        JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(e.tenant_id,e.agent,e.project_id)
                        WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.id=:id AND e.project_id=:project"""),
                            {**self.scope, "id": row["event_id"], "project": row["project_id"]},
                        )
                    )
                    .mappings()
                    .first()
                )
                # Read without locking the event: deleting it cascades the reminder row.
                # A reverse event lock here would deadlock a concurrent source deletion.
                if (
                    not source
                    or not source["body"]
                    or not source["retention_days"]
                    or source["received_at"] + timedelta(days=source["retention_days"])
                    <= self.service.clock()
                    or (
                        not source["is_group"]
                        and (
                            source["conversation_id"] != policy["conversation_id"]
                            or source["received_at"] + timedelta(days=policy["retention_days"])
                            <= self.service.clock()
                        )
                    )
                ):
                    await self.finish(conn, row, "blocked", "source_expired_or_changed")
                    return {"status": "blocked"}
            body = {
                "delivery_id": "cnb-"
                + hashlib.sha256(
                    f"{self.plugin.tenant}:{self.plugin.agent}:reminder:{row['id']}".encode()
                ).hexdigest(),
                "thread_id": policy["thread_id"],
                "text": row["prepared_text"],
            }
            try:
                outcome = (
                    await send(body)
                    if send
                    else await ConnectorAdmin(self.plugin.ctx).call(
                        ActorContext(row["owner_subject"], "owner"),
                        "POST",
                        "/accounts/" + policy["channel"].removeprefix("zalo-") + "/owner-dm-reply",
                        body,
                    )
                )
                state = "provider_sent" if outcome.get("status") == "provider_sent" else "unknown"
            except Exception:
                state = "unknown"
            await self.finish(conn, row, state)
            return {"status": state}

    async def tick(self, *, send=None):
        if not getattr(self.plugin.ctx, "config", {}).get("reminders_enabled", False):
            return {"status": "disabled"}
        await self.heartbeat()
        prepared = await self.prepare_one()
        return await self.deliver(prepared["id"], send=send) if "id" in prepared else prepared

    async def run(self):
        try:
            while True:
                await self.tick()
                await asyncio.sleep(3)
        except asyncio.CancelledError:
            raise
        except Exception:
            try:
                await self.heartbeat("worker_failed")
            except Exception:
                pass
            raise RuntimeError("CNB reminder worker stopped; inspect private reminder status.") from None
