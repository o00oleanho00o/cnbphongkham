from __future__ import annotations

import hashlib
import logging
import uuid
from datetime import UTC, datetime
from typing import Any
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy import text

from agent_app.plugins import PluginContext, PluginError
from agentcore.channels import InboundMessage, ObservedMessage

from .domain import ActorContext, CnbError
from .project_briefs import ProjectBriefs

logger = logging.getLogger(__name__)
MAX_EVENT_TEXT = 100_000
MAX_SOURCE_TEXT = 2_000_000


class CnbPlugin:
    def __init__(self, ctx: PluginContext) -> None:
        self.ctx = ctx
        if ctx.database is None:
            raise PluginError(ctx.name, "CNB requires its PostgreSQL database")
        self.db = ctx.database

    @property
    def tenant(self) -> str:
        return self.db.tenant_id

    @property
    def agent(self) -> str:
        return self.db.agent

    def owner(self, subject: str, *, project_id: str | None = None) -> ActorContext:
        return ActorContext(subject=subject, role="owner", project_id=project_id)

    async def accept(self, message: InboundMessage | ObservedMessage) -> dict[str, object]:
        """Persist one allowed connector event before its HTTP callback is acknowledged.

        An unmapped thread is intentionally ignored after authentication: its body never reaches CNB storage.
        ``False`` therefore means "accepted by the transport, not admitted to this workspace".
        """
        metadata = dict(message.metadata)
        source_at = metadata.get("source_at", "")
        is_group = (
            message.is_group
            if isinstance(message, ObservedMessage)
            else metadata.get("thread_type") == "group"
        )
        sender_id = message.user_id if isinstance(message, InboundMessage) else message.sender_id
        sender_name = (
            metadata.get("sender_name", "") if isinstance(message, InboundMessage) else message.sender_name
        )
        origin = "inbound" if isinstance(message, InboundMessage) else message.origin
        async with self.db.engine.connect() as conn:
            row = (
                (
                    await conn.execute(
                        text("""SELECT c.id,c.project_id,c.listen FROM agent_rt.cnb_conversation c
              JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
              WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.channel=:channel AND c.thread_id=:thread AND c.is_group=:group
              AND p.status='active' AND p.retention_days IS NOT NULL"""),
                        {
                            "tenant": self.tenant,
                            "agent": self.agent,
                            "channel": message.channel,
                            "thread": message.conversation_id,
                            "group": is_group,
                        },
                    )
                )
                .mappings()
                .first()
            )
        if row is None or not row["listen"]:
            return {"accepted": False, "reason": "unmapped_or_disabled"}
        if not is_group:
            from .owner_access import OwnerAccess

            managed = await self._all(
                "SELECT conversation_id FROM agent_rt.cnb_owner_dm WHERE tenant_id=:tenant AND agent=:agent AND conversation_id=:id",
                {"id": row["id"]},
            )
            if managed and (origin != "inbound" or not await OwnerAccess(self).active(row["id"], sender_id)):
                return {"accepted": False, "reason": "owner_dm_not_authorized"}
        result = await self.persist_event(
            project_id=str(row["project_id"]),
            conversation_id=str(row["id"]),
            message_id=message.message_id,
            sender_id=sender_id,
            sender_name=sender_name,
            origin=origin,
            body=message.text,
            source_at=source_at,
            require_listen=True,
        )
        if isinstance(message, InboundMessage) and is_group:
            async with self.db.engine.begin() as conn:
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_group_reply(tenant_id,agent,event_id,conversation_revision)
                  SELECT :tenant,:agent,:event,c.revision FROM agent_rt.cnb_conversation c
                  WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.id=:id AND c.listen AND c.respond
                  AND c.share_expires_at>now() ON CONFLICT DO NOTHING"""),
                    {
                        "tenant": self.tenant,
                        "agent": self.agent,
                        "event": result["event_id"],
                        "id": str(row["id"]),
                    },
                )
        elif isinstance(message, InboundMessage) and not is_group:
            async with self.db.engine.begin() as conn:
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_owner_dm_reply(tenant_id,agent,event_id,access_revision)
                  SELECT :tenant,:agent,:event,a.revision FROM agent_rt.cnb_owner_dm a
                  WHERE a.tenant_id=:tenant AND a.agent=:agent AND a.conversation_id=:id
                  AND a.enabled AND a.expires_at>now() ON CONFLICT DO NOTHING"""),
                    {
                        "tenant": self.tenant,
                        "agent": self.agent,
                        "event": result["event_id"],
                        "id": row["id"],
                    },
                )
        return {"accepted": True, **result}

    async def dashboard(self, actor: ActorContext, project_id: str = "") -> dict[str, Any]:
        actor.require_owner()
        await ProjectBriefs(self).verify(actor, [])
        rows = await self._all(
            """WITH projects AS (SELECT id FROM agent_rt.cnb_project WHERE tenant_id=:tenant AND agent=:agent
              AND status='active' AND (:project='' OR id=:project)) SELECT
              (SELECT count(*) FROM projects) projects,
              (SELECT count(*) FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent
                AND status IN ('pending','review') AND project_id IN (SELECT id FROM projects)) pending_events,
              (SELECT count(*) FROM agent_rt.cnb_task WHERE tenant_id=:tenant AND agent=:agent
                AND state NOT IN ('completed','canceled') AND project_id IN (SELECT id FROM projects)) open_tasks,
              (SELECT count(*) FROM agent_rt.cnb_inbox WHERE tenant_id=:tenant AND agent=:agent
                AND state='open' AND project_id IN (SELECT id FROM projects)) inbox""",
            {"project": project_id or ""},
        )
        if project_id and not rows[0]["projects"]:
            raise CnbError(404, "Dự án không còn hoạt động hoặc nằm ngoài workspace này.")
        return dict(rows[0]) if rows else {"projects": 0, "pending_events": 0, "open_tasks": 0, "inbox": 0}

    async def projects(self, actor: ActorContext) -> list[dict[str, Any]]:
        actor.require_owner()
        return await self._all(
            """SELECT id,title,customer,kind,status,timezone,retention_days,revision,created_at
               FROM agent_rt.cnb_project WHERE tenant_id=:tenant AND agent=:agent ORDER BY status,title""",
            {},
        )

    async def create_project(self, actor: ActorContext, values: dict[str, Any]) -> dict[str, Any]:
        actor.require_owner()
        title = str(values.get("title", "")).strip()
        if not title or len(title) > 200:
            raise CnbError(422, "Tên project phải có từ 1 đến 200 ký tự.")
        try:
            ZoneInfo(str(values.get("timezone", "Asia/Ho_Chi_Minh")))
        except (ZoneInfoNotFoundError, ValueError) as err:
            raise CnbError(422, "Timezone không hợp lệ.") from err
        project_id = uuid.uuid4().hex
        retention = values.get("retention_days")
        if retention is not None and (not isinstance(retention, int) or not 1 <= retention <= 3650):
            raise CnbError(422, "retention_days phải nằm trong 1 đến 3650.")
        async with self.db.engine.begin() as conn:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_project
                  (tenant_id,agent,id,title,customer,kind,timezone,retention_days)
                  VALUES (:tenant,:agent,:id,:title,:customer,:kind,:timezone,:retention)"""),
                {
                    "tenant": self.tenant,
                    "agent": self.agent,
                    "id": project_id,
                    "title": title,
                    "customer": str(values.get("customer", "")).strip(),
                    "kind": values.get("kind", "project"),
                    "timezone": values.get("timezone", "Asia/Ho_Chi_Minh"),
                    "retention": retention,
                },
            )
            await self._audit(conn, actor, "project.created", "project", project_id)
        return {"id": project_id, "title": title, "revision": 1}

    async def update_project(
        self, actor: ActorContext, project_id: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        actor.require_owner()
        title = str(values.get("title", "")).strip()
        revision = values.get("revision")
        if not title or not isinstance(revision, int):
            raise CnbError(422, "Cần title và revision hiện tại.")
        async with self.db.engine.begin() as conn:
            result = await conn.execute(
                text("""UPDATE agent_rt.cnb_project SET title=:title, customer=:customer,
              status=:status, retention_days=:retention, revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND revision=:revision"""),
                {
                    "tenant": self.tenant,
                    "agent": self.agent,
                    "id": project_id,
                    "title": title,
                    "customer": str(values.get("customer", "")).strip(),
                    "status": values.get("status", "active"),
                    "retention": values.get("retention_days"),
                    "revision": revision,
                },
            )
            if result.rowcount != 1:
                raise CnbError(409, "Project không tồn tại hoặc đã được sửa; hãy tải lại.")
            await self._audit(conn, actor, "project.updated", "project", project_id)
        return {"id": project_id, "revision": revision + 1}

    async def events(
        self, actor: ActorContext, *, project_id: str | None = None, limit: int = 50
    ) -> list[dict[str, Any]]:
        actor.require_owner()
        params: dict[str, Any] = {"project": project_id, "limit": max(1, min(100, limit))}
        return await self._all(
            """SELECT id,project_id,conversation_id,message_id,sender_id,sender_name,origin,source_at,received_at,status,attempts
               FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent
               AND (CAST(:project AS text) IS NULL OR project_id=CAST(:project AS text)) ORDER BY received_at DESC LIMIT :limit""",
            params,
        )

    async def ingest_admin_event(self, actor: ActorContext, values: dict[str, Any]) -> dict[str, Any]:
        actor.require_owner()
        project_id = str(values.get("project_id", ""))
        conversation_id = str(values.get("conversation_id", ""))
        message_id = str(values.get("message_id", ""))
        body = str(values.get("body", ""))
        if not project_id or not conversation_id or not message_id or not body:
            raise CnbError(422, "Cần project_id, conversation_id, message_id và body.")
        return await self.persist_event(
            project_id=project_id,
            conversation_id=conversation_id,
            message_id=message_id,
            sender_id=str(values.get("sender_id", "owner")),
            sender_name=str(values.get("sender_name", "")),
            origin="inbound",
            body=body,
            source_at=str(values.get("source_at", "")),
            require_listen=False,
            actor=actor,
        )

    async def persist_event(
        self,
        *,
        project_id: str,
        conversation_id: str,
        message_id: str,
        sender_id: str,
        sender_name: str,
        origin: str,
        body: str,
        source_at: str,
        require_listen: bool,
        actor: ActorContext | None = None,
    ) -> dict[str, Any]:
        if len(body) > MAX_EVENT_TEXT:
            raise CnbError(413, "Sự kiện quá lớn.")
        async with self.db.engine.begin() as conn:
            conversation = (
                (
                    await conn.execute(
                        text("""SELECT c.listen,p.status,p.retention_days FROM agent_rt.cnb_conversation c
              JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
              WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.id=:id AND c.project_id=:project
              FOR SHARE OF c,p"""),
                        {
                            "tenant": self.tenant,
                            "agent": self.agent,
                            "id": conversation_id,
                            "project": project_id,
                        },
                    )
                )
                .mappings()
                .first()
            )
            if (
                conversation is None
                or conversation["status"] != "active"
                or (require_listen and (not conversation["listen"] or conversation["retention_days"] is None))
            ):
                raise CnbError(403, "Kênh chưa được owner cho phép lắng nghe.")
            event_id = uuid.uuid4().hex
            try:
                result = await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_event
                  (tenant_id,agent,id,project_id,conversation_id,message_id,sender_id,sender_name,origin,source_at,body)
                  VALUES (:tenant,:agent,:id,:project,:conversation,:message,:sender,:name,:origin,:source_at,:body)
                  ON CONFLICT (tenant_id,agent,conversation_id,message_id) DO NOTHING"""),
                    {
                        "tenant": self.tenant,
                        "agent": self.agent,
                        "id": event_id,
                        "project": project_id,
                        "conversation": conversation_id,
                        "message": message_id,
                        "sender": sender_id,
                        "name": sender_name,
                        "origin": origin,
                        "source_at": _parse_time(source_at),
                        "body": body,
                    },
                )
            except Exception as err:
                logger.warning("cnb durable ingress failed (%s)", type(err).__name__)
                raise CnbError(503, "Không ghi được sự kiện bền vững; connector phải retry.") from err
            if result.rowcount == 0:
                existing = (
                    (
                        await conn.execute(
                            text("""SELECT id,status FROM agent_rt.cnb_event WHERE tenant_id=:tenant
                  AND agent=:agent AND conversation_id=:conversation AND message_id=:message"""),
                            {
                                "tenant": self.tenant,
                                "agent": self.agent,
                                "conversation": conversation_id,
                                "message": message_id,
                            },
                        )
                    )
                    .mappings()
                    .first()
                )
                return {
                    "event_id": existing["id"] if existing else event_id,
                    "duplicate": True,
                    "status": existing["status"] if existing else "pending",
                }
            if actor is not None:
                await self._audit(conn, actor, "event.accepted", "event", event_id)
            return {"event_id": event_id, "duplicate": False, "status": "pending"}

    async def source(self, actor: ActorContext, values: dict[str, Any]) -> dict[str, Any]:
        actor.require_owner()
        project_id = str(values.get("project_id", ""))
        body = str(values.get("body", ""))
        title = str(values.get("title", "")).strip()
        if not project_id or not title or not body:
            raise CnbError(422, "Cần project_id, title và body.")
        if len(body) > MAX_SOURCE_TEXT:
            raise CnbError(413, "Tài liệu vượt giới hạn 2 MB.")
        digest = hashlib.sha256(body.encode("utf-8")).hexdigest()
        source_id = uuid.uuid4().hex
        async with self.db.engine.begin() as conn:
            duplicate = (
                await conn.execute(
                    text("""SELECT id FROM agent_rt.cnb_source WHERE tenant_id=:tenant AND agent=:agent
              AND project_id=:project AND content_hash=:hash"""),
                    {"tenant": self.tenant, "agent": self.agent, "project": project_id, "hash": digest},
                )
            ).scalar_one_or_none()
            if duplicate:
                return {"id": duplicate, "duplicate": True}
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_source (tenant_id,agent,id,project_id,title,format,body,content_hash,created_by)
              VALUES (:tenant,:agent,:id,:project,:title,:format,:body,:hash,:by)"""),
                {
                    "tenant": self.tenant,
                    "agent": self.agent,
                    "id": source_id,
                    "project": project_id,
                    "title": title,
                    "format": values.get("format", "text"),
                    "body": body,
                    "hash": digest,
                    "by": actor.subject,
                },
            )
            from .documents import DocumentService

            await DocumentService(self).index_on(conn, project_id, source_id)
            await self._audit(conn, actor, "source.imported", "source", source_id)
        return {
            "id": source_id,
            "duplicate": False,
            "content_hash": digest,
            "status": "private_reference_ready",
        }

    async def conversations(self, actor: ActorContext) -> list[dict[str, Any]]:
        actor.require_owner()
        return await self._all(
            """SELECT id,project_id,channel,thread_id,is_group,title,listen,respond,revision,approved_at,reply_note,share_expires_at
          FROM agent_rt.cnb_conversation WHERE tenant_id=:tenant AND agent=:agent ORDER BY title,thread_id""",
            {},
        )

    async def create_conversation(self, actor: ActorContext, values: dict[str, Any]) -> dict[str, Any]:
        actor.require_owner()
        project_id = str(values.get("project_id", ""))
        channel = str(values.get("channel", ""))
        thread_id = str(values.get("thread_id", ""))
        if not project_id or not channel or not thread_id:
            raise CnbError(422, "Cần project_id, channel và thread_id.")
        if values.get("respond", False):
            raise CnbError(403, "CNB chưa bật outbound response; chỉ owner có thể duyệt sau security gate.")
        if values.get("listen"):
            policy = await self._all(
                """SELECT retention_days FROM agent_rt.cnb_project
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND status='active' """,
                {"id": project_id},
            )
            if not policy or policy[0]["retention_days"] is None:
                raise CnbError(422, "Cần project active và retention policy trước khi lắng nghe.")
        conversation_id = uuid.uuid4().hex
        async with self.db.engine.begin() as conn:
            try:
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_conversation
                  (tenant_id,agent,id,project_id,channel,thread_id,is_group,title,listen,respond,approved_by)
                  VALUES (:tenant,:agent,:id,:project,:channel,:thread,:group,:title,:listen,false,:by)"""),
                    {
                        "tenant": self.tenant,
                        "agent": self.agent,
                        "id": conversation_id,
                        "project": project_id,
                        "channel": channel,
                        "thread": thread_id,
                        "group": bool(values.get("is_group", False)),
                        "title": str(values.get("title", "")),
                        "listen": bool(values.get("listen", False)),
                        "by": actor.subject,
                    },
                )
            except Exception as err:
                raise CnbError(409, "Thread đã được mapping hoặc project không tồn tại.") from err
            await self._audit(conn, actor, "conversation.created", "conversation", conversation_id)
        return {"id": conversation_id, "listen": bool(values.get("listen", False)), "respond": False}

    async def update_conversation(
        self, actor: ActorContext, conversation_id: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        actor.require_owner()
        revision = values.get("revision")
        if not isinstance(revision, int) or revision < 1:
            raise CnbError(422, "Cần revision hiện tại của conversation.")
        if values.get("respond", False):
            raise CnbError(403, "CNB chưa bật outbound response.")
        async with self.db.engine.begin() as conn:
            params = {"tenant": self.tenant, "agent": self.agent, "id": conversation_id}
            current = (
                (
                    await conn.execute(
                        text("""SELECT c.revision,p.status,p.retention_days
                FROM agent_rt.cnb_conversation c JOIN agent_rt.cnb_project p
                ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
                WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.id=:id FOR UPDATE OF c,p"""),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if current is None or current["revision"] != revision:
                raise CnbError(409, "Conversation đã thay đổi hoặc không còn tồn tại.")
            if values.get("listen") and (current["status"] != "active" or current["retention_days"] is None):
                raise CnbError(422, "Cần project active và retention policy trước khi lắng nghe.")
            result = await conn.execute(
                text("""UPDATE agent_rt.cnb_conversation SET title=:title,listen=:listen,respond=false,
                  revision=revision+1,approved_by=:by,approved_at=now()
                  WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND revision=:revision"""),
                {
                    "tenant": self.tenant,
                    "agent": self.agent,
                    "id": conversation_id,
                    "revision": revision,
                    "title": str(values.get("title", "")).strip(),
                    "listen": bool(values.get("listen", False)),
                    "by": actor.subject,
                },
            )
            if result.rowcount != 1:
                raise CnbError(409, "Conversation đã thay đổi hoặc không còn tồn tại.")
            await self._audit(conn, actor, "conversation.updated", "conversation", conversation_id)
        return {
            "id": conversation_id,
            "revision": revision + 1,
            "listen": bool(values.get("listen", False)),
            "respond": False,
        }

    async def connector_listen_policy(self, actor: ActorContext, account_id: str) -> dict[str, Any]:
        """Capture allowlists derive only from explicitly approved mappings with a retention policy."""
        actor.require_owner()
        rows = await self._all(
            """SELECT c.id,c.thread_id,c.is_group,c.respond,c.share_expires_at FROM agent_rt.cnb_conversation c
            JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
            WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.channel=:channel AND c.listen
            AND p.status='active' AND p.retention_days IS NOT NULL""",
            {"channel": "zalo-" + account_id},
        )
        from .owner_access import OwnerAccess

        private = []
        permitted_users = []
        for row in rows:
            if not row["is_group"]:
                managed = await self._all(
                    "SELECT conversation_id FROM agent_rt.cnb_owner_dm WHERE tenant_id=:tenant AND agent=:agent AND conversation_id=:id",
                    {"id": row["id"]},
                )
                effective = await OwnerAccess(self).active(row["id"], row["thread_id"])
                if not managed or effective:
                    permitted_users.append(row["thread_id"])
                if effective:
                    private.append(row["thread_id"])
        return {
            "listen_group_ids": sorted({r["thread_id"] for r in rows if r["is_group"]}),
            "listen_user_ids": sorted(set(permitted_users)),
            "respond_to_groups": any(
                r["is_group"]
                and r["respond"]
                and r["share_expires_at"]
                and r["share_expires_at"] > datetime.now(UTC)
                for r in rows
            ),
            "group_require_mention": True,
            "group_allowlist": {
                "mode": "list",
                "group_ids": sorted(
                    {
                        r["thread_id"]
                        for r in rows
                        if r["is_group"]
                        and r["respond"]
                        and r["share_expires_at"]
                        and r["share_expires_at"] > datetime.now(UTC)
                    }
                ),
            },
            "allowlist": {"mode": "list", "user_ids": sorted(set(private))},
            "auto_accept_friends": False,
            "auto_react_enabled": False,
        }

    async def inbox(
        self,
        actor: ActorContext,
        state: str = "open",
        project_id: str | None = None,
        *,
        kind: str = "",
        limit: int = 100,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        actor.require_owner()
        return await self._all(
            """SELECT id,project_id,reason,entity_type,entity_id,state,resolution,revision,created_at
          FROM agent_rt.cnb_inbox WHERE tenant_id=:tenant AND agent=:agent AND state=:state
          AND (CAST(:project AS text) IS NULL OR project_id=CAST(:project AS text))
          AND (:kind='' OR entity_type=:kind) ORDER BY created_at DESC,id LIMIT :limit OFFSET :offset""",
            {
                "state": state,
                "project": project_id,
                "kind": kind,
                "limit": max(1, min(100, limit)),
                "offset": max(0, offset),
            },
        )

    async def resolve_inbox(
        self, actor: ActorContext, project_id: str, item_id: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        actor.require_owner()
        if not values["reason"].strip():
            raise CnbError(422, "Cần lý do trước khi xử lý mục cần duyệt.")
        async with self.db.engine.begin() as conn:
            result = await conn.execute(
                text("""UPDATE agent_rt.cnb_inbox SET state=:state,resolution=:reason,revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id AND revision=:revision"""),
                {"tenant": self.tenant, "agent": self.agent, "project": project_id, "id": item_id, **values},
            )
            if result.rowcount != 1:
                raise CnbError(409, "Inbox đã thay đổi hoặc không còn trong scope này.")
            await self._audit(conn, actor, "inbox.resolved", "inbox", item_id)
        return {"id": item_id, "state": values["state"], "revision": values["revision"] + 1}

    async def tasks(
        self,
        actor: ActorContext,
        state: str = "",
        project_id: str | None = None,
        *,
        limit: int = 100,
        offset: int = 0,
        q: str = "",
        task_id: str = "",
    ) -> list[dict[str, Any]]:
        actor.require_owner()
        return await self._all(
            """SELECT id,project_id,title,kind,assignee_id,request_id,due_at,state,revision,created_at
          FROM agent_rt.cnb_task WHERE tenant_id=:tenant AND agent=:agent AND (:state='' OR state=:state)
          AND (CAST(:project AS text) IS NULL OR project_id=CAST(:project AS text))
          AND (:task_id='' OR id=:task_id)
          AND title ILIKE :q ORDER BY due_at NULLS LAST,created_at DESC,id LIMIT :limit OFFSET :offset""",
            {
                "state": state,
                "project": project_id,
                "q": "%" + q[:200] + "%",
                "task_id": task_id,
                "limit": max(1, min(100, limit)),
                "offset": max(0, offset),
            },
        )

    async def _all(self, query: str, params: dict[str, Any]) -> list[dict[str, Any]]:
        params = {"tenant": self.tenant, "agent": self.agent, **params}
        async with self.db.engine.connect() as conn:
            return [dict(row) for row in (await conn.execute(text(query), params)).mappings().all()]

    async def _audit(
        self, conn: Any, actor: ActorContext, action: str, entity_type: str, entity_id: str
    ) -> None:
        await conn.execute(
            text(
                "INSERT INTO agent_rt.cnb_audit (tenant_id,agent,actor,action,entity_type,entity_id) VALUES (:tenant,:agent,:actor,:action,:type,:id)"
            ),
            {
                "tenant": self.tenant,
                "agent": self.agent,
                "actor": actor.subject,
                "action": action,
                "type": entity_type,
                "id": entity_id,
            },
        )


def _parse_time(value: str) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
        return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)
    except ValueError:
        return None
