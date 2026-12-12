"""Owner-reviewed one-off group messages. A private request only creates a draft."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from .connector_auth import ConnectorAdmin
from .domain import ActorContext, CnbError
from .owner_access import OwnerAccess
from .project_briefs import ProjectBriefs
from .publication_intents import parse_publication


class Publications:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}
        self.clock = clock or (lambda: datetime.now(UTC))

    def enabled(self):
        return bool(getattr(self.plugin.ctx, "config", {}).get("publications_enabled", False))

    def require_enabled(self):
        if not self.enabled():
            raise CnbError(409, "Gửi thông báo có duyệt đang tắt trên server.")

    async def rows(self, conn, query, params=None):
        return [
            dict(r)
            for r in (await conn.execute(text(query), {**self.scope, **(params or {})})).mappings().all()
        ]

    async def targets(self, actor, *, conn=None, channel=None):
        if conn is None:
            async with self.plugin.db.engine.connect() as opened:
                return await self.targets(actor, conn=opened, channel=channel)
        await ProjectBriefs(self.plugin).owner_on(actor, conn)
        return await self.rows(
            conn,
            """SELECT c.id,c.title,c.channel,c.thread_id,c.project_id,p.title project_title
          FROM agent_rt.cnb_conversation c JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
          WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.is_group AND c.listen AND c.respond
          AND c.share_expires_at>now() AND c.approved_by=:owner AND p.status='active' AND p.retention_days IS NOT NULL
          AND c.channel LIKE 'zalo-%' AND (:channel='' OR c.channel=:channel) ORDER BY c.title,c.channel,c.id""",
            {"owner": actor.subject, "channel": channel or ""},
        )

    async def row_on(self, conn, actor, pid, *, lock=False):
        await ProjectBriefs(self.plugin).owner_on(actor, conn)
        rows = await self.rows(
            conn,
            """SELECT * FROM agent_rt.cnb_publication
          WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner AND id=:id"""
            + (" FOR UPDATE" if lock else ""),
            {"owner": actor.subject, "id": pid},
        )
        if not rows:
            raise CnbError(404, "Không tìm thấy thông báo riêng của bạn.")
        return rows[0]

    async def target_on(self, conn, actor, cid, *, lock=False):
        # Lock projects before conversations, as GroupChannels.configure does.
        rows = await self.rows(
            conn,
            """SELECT p.id FROM agent_rt.cnb_project p JOIN agent_rt.cnb_conversation c
          ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
          WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.id=:id"""
            + (" FOR SHARE OF p" if lock else ""),
            {"id": cid},
        )
        if not rows:
            raise CnbError(409, "Chọn nhóm đã cấu hình và bật tiếp nhận + trả lời.")
        found = await self.rows(
            conn,
            """SELECT c.id,c.title,c.channel,c.thread_id,c.project_id,c.revision conversation_revision,
          c.listen,c.respond,c.is_group,c.share_expires_at,c.approved_by,p.title project_title,p.revision project_revision,p.status project_status,p.retention_days
          FROM agent_rt.cnb_conversation c JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
          WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.id=:id"""
            + (" FOR UPDATE OF c" if lock else ""),
            {"id": cid},
        )
        t = found[0] if found else None
        if (
            not t
            or not t["is_group"]
            or not t["listen"]
            or not t["respond"]
            or t["approved_by"] != actor.subject
            or not t["share_expires_at"]
            or t["share_expires_at"] <= self.clock()
            or t["project_status"] != "active"
            or not t["retention_days"]
            or not re.fullmatch(r"zalo-[a-z0-9][a-z0-9-]*", t["channel"])
            or not re.fullmatch(r"[A-Za-z0-9_.-]{1,100}", t["thread_id"])
        ):
            raise CnbError(409, "Nhóm hoặc quyền chia sẻ đã đổi/hết hạn. Kiểm tra Nhóm Zalo trước khi duyệt.")
        return t

    async def origin_on(self, conn, actor, row, *, lock=False):
        if not row.get("origin_event_id"):
            return None
        if not getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False):
            raise CnbError(409, "Chat riêng của chủ đang tắt trên server; bản nháp từ tin riêng đã dừng.")
        events = await self.rows(
            conn,
            """SELECT conversation_id,sender_id,received_at,body FROM agent_rt.cnb_event
          WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""
            + (" FOR SHARE" if lock else ""),
            {"id": row["origin_event_id"]},
        )
        access = (
            await OwnerAccess(self.plugin).active(
                events[0]["conversation_id"], events[0]["sender_id"], conn=conn, lock=lock
            )
            if events
            else None
        )
        if (
            not access
            or access["owner_subject"] != actor.subject
            or access["revision"] != row["origin_access_revision"]
            or not events[0]["body"]
            or events[0]["received_at"] <= self.clock() - timedelta(days=access["retention_days"])
        ):
            raise CnbError(409, "Tin gốc hoặc quyền chat riêng đã đổi/hết hạn. Hãy tạo yêu cầu mới.")
        return access

    async def draft_on(self, conn, actor, values, *, origin=None):
        self.require_enabled()
        await ProjectBriefs(self.plugin).owner_on(actor, conn)
        if (
            not isinstance(values.get("public_text"), str)
            or len(values["public_text"]) > 1000
            or (not origin and not values["public_text"].strip())
        ):
            raise CnbError(422, "Nội dung phải có từ1đến1000ký tự.")
        await conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {
                "key": f"{self.plugin.tenant}:{self.plugin.agent}:publication:{actor.subject}:{values['request_key']}"
            },
        )
        now = self.clock()
        pid = uuid.uuid4().hex
        if values.get("conversation_id"):
            target = await self.target_on(conn, actor, values["conversation_id"])
            retention = target["retention_days"]
        else:
            if not origin:
                raise CnbError(422, "Chọn đúng nhóm trước khi lưu nháp.")
            retention = origin["retention_days"]
        origin_id = origin["event_id"] if origin else None
        previous = await self.rows(
            conn,
            """SELECT id,public_text,conversation_id,status FROM agent_rt.cnb_publication
          WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner AND request_key=:key""",
            {"owner": actor.subject, "key": values["request_key"]},
        )
        if previous:
            old = previous[0]
            if old["public_text"] != values["public_text"] or old["conversation_id"] != values.get(
                "conversation_id"
            ):
                raise CnbError(409, "Mã yêu cầu đã dùng cho bản nháp khác. Tải lại danh sách.")
            return {"id": old["id"], "status": old["status"], "duplicate": True}
        await conn.execute(
            text("""INSERT INTO agent_rt.cnb_publication(tenant_id,agent,id,owner_subject,request_key,
          conversation_id,public_text,origin_event_id,origin_access_revision,expires_at,retain_until)
          VALUES(:tenant,:agent,:id,:owner,:key,:conversation,:body,:event,:access,:expires,:retain)"""),
            {
                **self.scope,
                "id": pid,
                "owner": actor.subject,
                "key": values["request_key"],
                "conversation": values.get("conversation_id"),
                "body": values["public_text"],
                "event": origin_id,
                "access": origin["revision"] if origin else None,
                "expires": now + timedelta(days=1),
                "retain": min(
                    origin["received_at"] + timedelta(days=origin["retention_days"]),
                    now + timedelta(days=retention),
                )
                if origin
                else now + timedelta(days=retention),
            },
        )
        await self.plugin._audit(conn, actor, "publication.draft.created", "publication", pid)
        return {"id": pid, "status": "draft", "duplicate": False}

    async def draft_from_dm_on(self, conn, actor, row, policy):
        options = await self.targets(actor, conn=conn, channel=policy["channel"])
        parsed = parse_publication(row["body"], options)
        if not parsed or "clarify" in parsed:
            return parsed or {"clarify": "Bạn muốn gửi nội dung gì lên nhóm nào? Chưa gửi tin."}
        made = await self.draft_on(
            conn,
            actor,
            {**parsed, "request_key": "dm:" + row["event_id"]},
            origin={**policy, "event_id": row["event_id"], "received_at": row["received_at"]},
        )
        return {
            **made,
            "text": "Đã tạo bản nháp thông báo riêng, chưa gửi lên nhóm. Mở Web → CNB Assistant → Gửi lên nhóm, chọn đúng tài khoản/nhóm, xem nội dung rồi xác nhận chia sẻ và xếp gửi. Bản nháp theo thời hạn lưu tin gốc; chưa duyệt trong24giờ sẽ hết hiệu lực.",
        }

    async def create(self, actor, values):
        async with self.plugin.db.engine.begin() as conn:
            return await self.draft_on(conn, actor, values)

    async def list(self, actor, page=0):
        async with self.plugin.db.engine.connect() as conn:
            await ProjectBriefs(self.plugin).owner_on(actor, conn)
            rows = await self.rows(
                conn,
                """SELECT r.*,(SELECT q.id FROM agent_rt.cnb_group_question q WHERE q.tenant_id=r.tenant_id
              AND q.agent=r.agent AND q.publication_id=r.id) question_id,c.title current_title,c.channel current_channel,p.title current_project_title,
              e.body original_request FROM agent_rt.cnb_publication r LEFT JOIN agent_rt.cnb_conversation c
              ON (c.tenant_id,c.agent,c.id)=(r.tenant_id,r.agent,r.conversation_id) LEFT JOIN agent_rt.cnb_project p
              ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id) LEFT JOIN agent_rt.cnb_event e
              ON (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.origin_event_id)
              WHERE r.tenant_id=:tenant AND r.agent=:agent AND r.owner_subject=:owner AND r.retain_until>:at
              ORDER BY r.created_at DESC,r.id LIMIT 51 OFFSET :offset""",
                {"owner": actor.subject, "at": self.clock(), "offset": max(0, page) * 50},
            )
            runtime = await self.rows(
                conn,
                "SELECT last_tick_at,last_error_code FROM agent_rt.cnb_publication_runtime WHERE tenant_id=:tenant AND agent=:agent",
            )
        return {
            "items": rows[:50],
            "has_more": len(rows) > 50,
            "page": max(0, page),
            "enabled": self.enabled(),
            "runtime": runtime[0] if runtime else None,
        }

    def editable(self, row, revision):
        if row["status"] != "draft" or row["revision"] != revision:
            raise CnbError(409, "Bản nháp đã thay đổi hoặc đã xếp gửi. Tải lại trước khi sửa/duyệt.")
        if min(row["expires_at"], row["retain_until"]) <= self.clock():
            raise CnbError(409, "Bản nháp đã hết hạn. Tạo yêu cầu mới.")

    async def edit(self, actor, pid, values):
        self.require_enabled()
        if (
            not isinstance(values.get("public_text"), str)
            or not 1 <= len(values["public_text"].strip()) <= 1000
        ):
            raise CnbError(422, "Nội dung phải có từ1đến1000ký tự.")
        async with self.plugin.db.engine.begin() as conn:
            row = await self.row_on(conn, actor, pid, lock=True)
            linked = await self.rows(
                conn,
                "SELECT id FROM agent_rt.cnb_group_question WHERE tenant_id=:tenant AND agent=:agent AND publication_id=:id",
                {"id": pid},
            )
            if linked:
                raise CnbError(
                    409,
                    "Câu hỏi theo dõi giữ nguyên người, nhóm và mã đối chiếu. Hủy trao đổi rồi tạo mới để sửa.",
                )
            self.editable(row, values["revision"])
            await self.origin_on(conn, actor, row)
            target = await self.target_on(conn, actor, values["conversation_id"])
            await conn.execute(
                text("""UPDATE agent_rt.cnb_publication SET conversation_id=:conversation,public_text=:body,
              revision=revision+1,preview='{}',review_digest=NULL,previewed_at=NULL,retain_until=least(retain_until,:retain)
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                {
                    **self.scope,
                    "id": pid,
                    "conversation": target["id"],
                    "body": values["public_text"],
                    "retain": self.clock() + timedelta(days=target["retention_days"]),
                },
            )
            await self.plugin._audit(conn, actor, "publication.draft.edited", "publication", pid)
        return {"id": pid, "revision": values["revision"] + 1}

    async def preview(self, actor, pid, revision):
        self.require_enabled()
        async with self.plugin.db.engine.begin() as conn:
            row = await self.row_on(conn, actor, pid, lock=True)
            self.editable(row, revision)
            from .group_questions import GroupQuestions

            await GroupQuestions(self.plugin, clock=self.clock).publication_guard_on(conn, actor, row)
            await self.origin_on(conn, actor, row)
            t = await self.target_on(conn, actor, row["conversation_id"])
            if not row["public_text"].strip():
                raise CnbError(422, "Nhập nội dung trước khi xem bản gửi.")
            preview = {
                k: t[k]
                for k in (
                    "id",
                    "title",
                    "channel",
                    "thread_id",
                    "project_id",
                    "project_title",
                    "conversation_revision",
                    "project_revision",
                )
            }
            preview.update(
                public_text=row["public_text"],
                revision=revision + 1,
                valid_until=min(
                    self.clock() + timedelta(minutes=15), row["expires_at"], row["retain_until"]
                ).isoformat(),
            )
            digest = hashlib.sha256(
                json.dumps(preview, sort_keys=True, ensure_ascii=False).encode()
            ).hexdigest()
            await conn.execute(
                text("""UPDATE agent_rt.cnb_publication SET preview=CAST(:preview AS jsonb),review_digest=:digest,
              previewed_at=:at,revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                {
                    **self.scope,
                    "id": pid,
                    "preview": json.dumps(preview, ensure_ascii=False),
                    "digest": digest,
                    "at": self.clock(),
                },
            )
        return {"id": pid, "revision": revision + 1, "preview": preview, "review_digest": digest}

    async def validate_on(self, conn, actor, row, *, lock=False):
        from .group_questions import GroupQuestions

        await GroupQuestions(self.plugin, clock=self.clock).publication_guard_on(conn, actor, row, lock=lock)
        await self.origin_on(conn, actor, row, lock=lock)
        t = await self.target_on(conn, actor, row["conversation_id"], lock=lock)
        p = row["preview"]
        for key in ("id", "channel", "thread_id", "project_id", "conversation_revision", "project_revision"):
            if p.get(key) != t[key]:
                raise CnbError(409, "Đích hoặc quyền đã thay đổi sau khi xem trước. Tạo/duyệt bản mới.")
        if p.get("public_text") != row["public_text"]:
            raise CnbError(409, "Nội dung khác bản đã xem trước.")
        return t

    async def approve(self, actor, pid, values):
        self.require_enabled()
        if not values["confirm_all_members"]:
            raise CnbError(422, "Cần xác nhận chia sẻ đúng nội dung cho toàn bộ thành viên nhóm.")
        async with self.plugin.db.engine.begin() as conn:
            row = await self.row_on(conn, actor, pid, lock=True)
            # Retry the same completed approval, never queue a second send.
            if row["status"] != "draft":
                if row["review_digest"] and secrets.compare_digest(
                    row["review_digest"], values["review_digest"]
                ):
                    return {"id": pid, "status": row["status"], "duplicate": True}
                raise CnbError(409, "Thông báo đã thay đổi. Tải lại danh sách.")
            self.editable(row, values["revision"])
            if (
                not row["review_digest"]
                or not secrets.compare_digest(row["review_digest"], values["review_digest"])
                or not row["previewed_at"]
                or row["previewed_at"] <= self.clock() - timedelta(minutes=15)
            ):
                raise CnbError(
                    409, "Bản xem trước đã đổi hoặc hết hạn. Xem lại nội dung/đích trước khi duyệt."
                )
            t = await self.validate_on(conn, actor, row)
            runtime = await self.rows(
                conn,
                "SELECT last_tick_at,last_error_code FROM agent_rt.cnb_publication_runtime WHERE tenant_id=:tenant AND agent=:agent",
            )
            if (
                not runtime
                or runtime[0]["last_error_code"]
                or runtime[0]["last_tick_at"] <= self.clock() - timedelta(minutes=1)
            ):
                raise CnbError(
                    409,
                    "Bộ gửi chưa có nhịp hoạt động mới hoặc đang lỗi. Bản nháp chưa xếp gửi; kiểm tra server rồi duyệt lại.",
                )
            delivery = (
                "cnb-"
                + hashlib.sha256(
                    f"{self.plugin.tenant}:{self.plugin.agent}:publication:{pid}:{row['revision']}".encode()
                ).hexdigest()
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_publication SET status='queued',approved_at=:at,approved_by=:owner,
              expires_at=:expires,next_attempt_at=:at,delivery_id=:delivery,revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                {
                    **self.scope,
                    "id": pid,
                    "owner": actor.subject,
                    "at": self.clock(),
                    "expires": min(
                        self.clock() + timedelta(minutes=2), t["share_expires_at"], row["retain_until"]
                    ),
                    "delivery": delivery,
                },
            )
            await self.plugin._audit(conn, actor, "publication.approved", "publication", pid)
        return {"id": pid, "status": "queued", "duplicate": False}

    async def cancel(self, actor, pid, revision):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.row_on(conn, actor, pid, lock=True)
            if row["status"] not in ("draft", "queued") or row["revision"] != revision:
                raise CnbError(409, "Không thể hủy bản đang gửi/đã gửi hoặc đã thay đổi.")
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_publication SET status='canceled',revision=revision+1,finished_at=:at,error_code='owner_canceled' WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                ),
                {**self.scope, "id": pid, "at": self.clock()},
            )
            await self.plugin._audit(conn, actor, "publication.canceled", "publication", pid)
        return {"id": pid, "status": "canceled"}


class PublicationWorker:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.service = Publications(plugin, clock=clock)
        self.scope = self.service.scope

    async def metadata(self, error=None):
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_publication_runtime(tenant_id,agent,last_tick_at,last_error_code)
              VALUES(:tenant,:agent,:at,:error) ON CONFLICT(tenant_id,agent) DO UPDATE SET last_tick_at=:at,last_error_code=:error"""),
                {**self.scope, "at": self.service.clock(), "error": error},
            )

    async def prune(self):
        async with self.plugin.db.engine.begin() as conn:
            # A prior interrupted call may have reached Zalo. Never replay it automatically.
            await conn.execute(
                text("""UPDATE agent_rt.cnb_publication SET status='unknown',finished_at=:at,
              error_code='worker_interrupted',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND status='sending'"""),
                {**self.scope, "at": self.service.clock()},
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_publication SET status='expired',finished_at=:at,
              error_code='approval_expired',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent
              AND status IN ('draft','queued') AND expires_at<=:at"""),
                {**self.scope, "at": self.service.clock()},
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_publication SET public_text='',preview='{}',review_digest=NULL,revision=revision+1,
              status=CASE WHEN status IN ('draft','queued') THEN 'expired' ELSE status END,error_code='content_expired'
              WHERE tenant_id=:tenant AND agent=:agent AND retain_until<=:at AND (public_text<>'' OR preview<>'{}'::jsonb)"""),
                {**self.scope, "at": self.service.clock()},
            )

    async def recent_on(self, conn, cid):
        return (
            await conn.execute(
                text("""SELECT max(finished_at) FROM (
          SELECT r.finished_at FROM agent_rt.cnb_group_reply r JOIN agent_rt.cnb_event e
          ON (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.event_id)
          WHERE r.tenant_id=:tenant AND r.agent=:agent AND e.conversation_id=:id AND r.status IN ('provider_sent','unknown')
          UNION ALL SELECT finished_at FROM agent_rt.cnb_publication WHERE tenant_id=:tenant AND agent=:agent
          AND conversation_id=:id AND status IN ('provider_sent','unknown')) recent"""),
                {**self.scope, "id": cid},
            )
        ).scalar_one()

    async def update_on(self, conn, pid, status, error=None):
        await conn.execute(
            text("""UPDATE agent_rt.cnb_publication SET status=:status,finished_at=:at,
          error_code=:error,revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
            {**self.scope, "id": pid, "status": status, "at": self.service.clock(), "error": error},
        )

    async def stage(self, pid, actor):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.service.row_on(conn, actor, pid)
            try:
                await self.service.validate_on(conn, actor, row, lock=True)
            except CnbError:
                row = await self.service.row_on(conn, actor, pid, lock=True)
                if row["status"] == "queued":
                    await self.update_on(conn, pid, "canceled", "policy_changed")
                return {"status": "canceled"}
            current = await self.service.row_on(conn, actor, pid, lock=True)
            if current["status"] != "queued":
                return {"status": current["status"]}
            if min(current["expires_at"], current["retain_until"]) <= self.service.clock():
                await self.update_on(conn, pid, "expired", "approval_expired")
                return {"status": "expired"}
            recent = await self.recent_on(conn, current["conversation_id"])
            if recent and recent > self.service.clock() - timedelta(seconds=15):
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_publication SET next_attempt_at=:at WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                    ),
                    {**self.scope, "id": pid, "at": recent + timedelta(seconds=15)},
                )
                return {"status": "deferred"}
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_publication SET status='sending',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                ),
                {**self.scope, "id": pid},
            )
        return {"status": "sending", "id": pid}

    async def deliver(self, pid, actor, *, send=None):
        async with self.plugin.db.engine.begin() as conn:
            try:
                row = await self.service.row_on(conn, actor, pid)
            except CnbError:
                return {"status": "idle"}
            if row["status"] != "sending":
                return {"status": row["status"]}
            try:
                target = await self.service.validate_on(conn, actor, row, lock=True)
            except CnbError:
                current = await self.service.row_on(conn, actor, pid, lock=True)
                if current["status"] == "sending":
                    await self.update_on(conn, pid, "canceled", "policy_changed")
                return {"status": "canceled"}
            row = await self.service.row_on(conn, actor, pid, lock=True)
            if row["status"] != "sending":
                return {"status": row["status"]}
            # Cancel tracking and send share the publication lock. Re-read the question after
            # taking it; a cancellation may have committed while we acquired parent locks.
            from .group_questions import GroupQuestions

            try:
                await GroupQuestions(self.plugin, clock=self.service.clock).publication_guard_on(
                    conn, actor, row, lock=True
                )
            except CnbError:
                await self.update_on(conn, pid, "canceled", "question_changed")
                return {"status": "canceled"}
            if min(row["expires_at"], row["retain_until"]) <= self.service.clock():
                await self.update_on(conn, pid, "expired", "approval_expired")
                return {"status": "expired"}
            recent = await self.recent_on(conn, row["conversation_id"])
            if recent and recent > self.service.clock() - timedelta(seconds=15):
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_publication SET status='queued',next_attempt_at=:at WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                    ),
                    {**self.scope, "id": pid, "at": recent + timedelta(seconds=15)},
                )
                return {"status": "deferred"}
            body = {
                "delivery_id": row["delivery_id"],
                "thread_id": target["thread_id"],
                "text": row["public_text"],
            }
            try:
                result = (
                    await send(body)
                    if send
                    else await ConnectorAdmin(self.plugin.ctx).call(
                        actor,
                        "POST",
                        "/accounts/" + target["channel"].removeprefix("zalo-") + "/scoped-reply",
                        body,
                    )
                )
                status = "provider_sent" if result.get("status") == "provider_sent" else "unknown"
            except Exception:
                status = "unknown"
            await self.update_on(conn, pid, status)
            await self.plugin._audit(conn, actor, "publication." + status, "publication", pid)
        return {"status": status, "id": pid}

    async def tick(self, *, send=None):
        if not self.service.enabled():
            return {"status": "disabled"}
        async with self.plugin.db.engine.connect() as guard:
            key = {"key": f"{self.plugin.tenant}:{self.plugin.agent}:publication-worker"}
            locked = (
                await guard.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:key,0))"), key)
            ).scalar_one()
            if not locked:
                return {"status": "busy"}
            try:
                await self.prune()
                await self.metadata()
                rows = await self.plugin._all(
                    """SELECT id,owner_subject FROM agent_rt.cnb_publication
                  WHERE tenant_id=:tenant AND agent=:agent AND status='queued' AND next_attempt_at<=:at
                  ORDER BY created_at,id LIMIT 1""",
                    {"at": self.service.clock()},
                )
                if not rows:
                    return {"status": "idle"}
                row = rows[0]
                actor = ActorContext(row["owner_subject"], "owner")
                prepared = await self.stage(row["id"], actor)
                return (
                    await self.deliver(row["id"], actor, send=send)
                    if prepared["status"] == "sending"
                    else prepared
                )
            finally:
                await guard.execute(text("SELECT pg_advisory_unlock(hashtextextended(:key,0))"), key)

    async def run(self):
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                await self.metadata("publication_worker_failed")
            await asyncio.sleep(3)
