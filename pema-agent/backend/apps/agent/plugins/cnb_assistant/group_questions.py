"""Bounded group questions use reviewed publications and the existing CodeNode case engine."""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import secrets
import uuid
from datetime import timedelta

from sqlalchemy import text

from agentcore.cases import Decision

from .domain import ActorContext, CnbError
from .group_question_case import KIND, QuestionCaseState, correlation, published_question
from .project_briefs import ProjectBriefs
from .publications import Publications

ACTIVE = ("pending", "waiting")


class GroupQuestions:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.publications = Publications(plugin, clock=clock)
        self.scope = self.publications.scope
        self.clock = self.publications.clock

    def enabled(self):
        return bool(getattr(self.plugin.ctx, "config", {}).get("group_questions_enabled", False))

    async def runtime(self):
        cases = getattr(self.plugin.ctx, "cases", None)
        if not self.enabled() or cases is None:
            return {"enabled": False, "attached": False}
        return await cases.runtime(KIND)

    async def require_runtime(self):
        state = await self.runtime()
        if not state["enabled"] or not state["attached"]:
            raise CnbError(
                409, "Theo dõi đang tắt. Bật bộ theo dõi trên Web trước khi tạo hoặc duyệt câu hỏi."
            )

    async def row_on(self, conn, actor, qid, *, lock=False):
        await ProjectBriefs(self.plugin).owner_on(actor, conn)
        rows = await self.publications.rows(
            conn,
            """SELECT * FROM agent_rt.cnb_group_question
            WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner AND id=:id"""
            + (" FOR UPDATE" if lock else ""),
            {"owner": actor.subject, "id": qid},
        )
        if not rows:
            raise CnbError(404, "Không tìm thấy trao đổi riêng của bạn.")
        return rows[0]

    async def recipient_on(self, conn, actor, target, identity_id, *, lock=False):
        rows = await self.publications.rows(
            conn,
            """SELECT i.id,i.revision,i.external_id,i.account,p.name
            FROM agent_rt.cnb_identity i JOIN agent_rt.cnb_person p
            ON (p.tenant_id,p.agent,p.id)=(i.tenant_id,i.agent,i.person_id)
            WHERE i.tenant_id=:tenant AND i.agent=:agent AND i.id=:id AND i.provider='zalo'
            AND i.account=:account AND i.confirmed_by=:owner"""
            + (" FOR SHARE OF i" if lock else ""),
            {"id": identity_id, "account": target["channel"].removeprefix("zalo-"), "owner": actor.subject},
        )
        if not rows:
            raise CnbError(409, "Chọn UID đã xác minh thuộc đúng tài khoản Zalo của nhóm.")
        return rows[0]

    async def recipients(self, actor, conversation_id):
        async with self.plugin.db.engine.connect() as conn:
            await ProjectBriefs(self.plugin).owner_on(actor, conn)
            target = await self.publications.target_on(conn, actor, conversation_id)
            rows = await self.publications.rows(
                conn,
                """SELECT i.id,i.external_id,i.account,p.name,
                (SELECT max(e.received_at) FROM agent_rt.cnb_event e WHERE e.tenant_id=i.tenant_id
                 AND e.agent=i.agent AND e.conversation_id=:conversation AND e.sender_id=i.external_id
                 AND e.origin='inbound') last_seen_at
                FROM agent_rt.cnb_identity i JOIN agent_rt.cnb_person p
                ON (p.tenant_id,p.agent,p.id)=(i.tenant_id,i.agent,i.person_id)
                WHERE i.tenant_id=:tenant AND i.agent=:agent AND i.provider='zalo'
                AND i.account=:account AND i.confirmed_by=:owner ORDER BY p.name,i.id LIMIT 200""",
                {
                    "conversation": conversation_id,
                    "account": target["channel"].removeprefix("zalo-"),
                    "owner": actor.subject,
                },
            )
        from .question_results import QuestionResults

        return {
            "items": rows,
            "limit": 200,
            "owner_routes": await QuestionResults(self.plugin, clock=self.clock).routes(
                actor, target["channel"]
            ),
        }

    async def valid_on(self, conn, actor, row, *, lock=False):
        publication = await self.publications.row_on(conn, actor, row["publication_id"])
        await self.publications.origin_on(conn, actor, publication, lock=lock)
        target = await self.publications.target_on(conn, actor, row["conversation_id"])
        recipient = await self.recipient_on(conn, actor, target, row["recipient_identity_id"], lock=lock)
        if (
            target["project_id"] != row["project_id"]
            or target["conversation_revision"] != row["conversation_revision"]
            or target["project_revision"] != row["project_revision"]
            or recipient["revision"] != row["identity_revision"]
            or row["retain_until"] <= self.clock()
        ):
            raise CnbError(409, "Nhóm, dự án, danh tính hoặc thời hạn lưu đã đổi. Tạo yêu cầu mới.")
        if row.get("round_number", 1) == 2:
            await self.followup_guard_on(conn, actor, row, lock=lock)
        return target, recipient

    async def parent_source_on(self, conn, actor, parent, *, lock=False):
        if parent["round_number"] != 1 or parent["status"] != "answered" or not parent["reply_event_id"]:
            raise CnbError(409, "Chỉ hỏi tiếp một lần từ phản hồi có nguồn của câu hỏi đầu tiên.")
        _, identity = await self.valid_on(conn, actor, parent, lock=lock)
        events = await self.publications.rows(
            conn,
            """SELECT e.body FROM agent_rt.cnb_event e JOIN agent_rt.cnb_project p
          ON (p.tenant_id,p.agent,p.id)=(e.tenant_id,e.agent,e.project_id)
          WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.id=:event AND e.project_id=:project
          AND e.conversation_id=:conversation AND e.sender_id=:sender AND e.origin='inbound' AND e.body<>''
          AND e.received_at+make_interval(days=>p.retention_days)>:at"""
            + (" FOR SHARE OF e" if lock else ""),
            {
                "event": parent["reply_event_id"],
                "project": parent["project_id"],
                "conversation": parent["conversation_id"],
                "sender": identity["external_id"],
                "at": self.clock(),
            },
        )
        if not events:
            raise CnbError(410, "Nguồn trao đổi trước đã xóa hoặc hết thời hạn lưu.")
        return hashlib.sha256(events[0]["body"].encode()).hexdigest()

    async def followup_guard_on(self, conn, actor, row, *, lock=False):
        if not row["parent_question_id"]:
            raise CnbError(409, "Trao đổi trước không còn khả dụng; câu hỏi tiếp đã dừng.")
        parent = await self.row_on(conn, actor, row["parent_question_id"])
        digest = await self.parent_source_on(conn, actor, parent, lock=lock)
        # Source locks precede the final parent read. No parent row lock: source deletion
        # updates its FK first and must not deadlock against a parent -> source lock order.
        current = await self.row_on(conn, actor, parent["id"])
        if (
            current["status"] != "answered"
            or current["revision"] != row["parent_revision"]
            or current["reply_event_id"] != row["parent_reply_event_id"]
            or digest != row["parent_reply_hash"]
            or current["conversation_id"] != row["conversation_id"]
            or current["recipient_identity_id"] != row["recipient_identity_id"]
            or current["retain_until"] <= self.clock()
        ):
            raise CnbError(409, "Nguồn hoặc phạm vi trao đổi trước đã đổi; không tiếp tục câu hỏi này.")

    async def followup(self, actor, parent_id, values):
        async with self.plugin.db.engine.connect() as conn:
            parent = await self.row_on(conn, actor, parent_id)
        return await self.create(
            actor,
            {
                k: v
                for k, v in {
                    **values,
                    "conversation_id": parent["conversation_id"],
                    "identity_id": parent["recipient_identity_id"],
                }.items()
                if k != "parent_revision"
            },
            parent_id=parent_id,
            parent_revision=values["parent_revision"],
        )

    async def create(self, actor, values, *, parent_id=None, parent_revision=None):
        async with self.plugin.db.engine.begin() as conn:
            return await self.create_on(
                conn, actor, values, parent_id=parent_id, parent_revision=parent_revision
            )

    async def create_on(self, conn, actor, values, *, parent_id=None, parent_revision=None, origin=None):
        if origin is None:
            await self.require_runtime()
        elif not self.enabled() or parent_id:
            raise CnbError(409, "Soạn câu hỏi từ chat riêng chưa được bật cho yêu cầu này.")
        question = values["question"].strip()
        if not 1 <= len(question) <= 600 or not 15 <= values["wait_minutes"] <= 1440:
            raise CnbError(422, "Câu hỏi cần 1–600 ký tự; thời gian chờ từ 15 phút đến 1 ngày.")
        digest = hashlib.sha256(
            json.dumps(
                {
                    **values,
                    "question": question,
                    **({"parent_id": parent_id, "parent_revision": parent_revision} if parent_id else {}),
                    **(
                        {"origin_event_id": origin["event_id"], "origin_access_revision": origin["revision"]}
                        if origin
                        else {}
                    ),
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        await ProjectBriefs(self.plugin).owner_on(actor, conn)
        await conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": f"{self.plugin.tenant}:{self.plugin.agent}:group-questions"},
        )
        old = await self.publications.rows(
            conn,
            """SELECT q.*,p.public_text,p.revision publication_revision FROM agent_rt.cnb_group_question q JOIN agent_rt.cnb_publication p
            ON (p.tenant_id,p.agent,p.id)=(q.tenant_id,q.agent,q.publication_id)
            WHERE q.tenant_id=:tenant AND q.agent=:agent AND q.owner_subject=:owner AND q.request_key=:key""",
            {"owner": actor.subject, "key": values["request_key"]},
        )
        if old:
            previous = old[0]
            # A retry must carry the same business request, never silently reuse another draft.
            if (
                previous["conversation_id"] != values["conversation_id"]
                or previous["recipient_identity_id"] != values["identity_id"]
                or previous["request_digest"] != digest
            ):
                raise CnbError(409, "Mã yêu cầu đã dùng cho trao đổi khác. Tải lại trước khi tạo mới.")
            return {
                "id": previous["id"],
                "publication_id": previous["publication_id"],
                "publication_revision": previous["publication_revision"],
                "duplicate": True,
            }
        parent = None
        parent_hash = None
        if parent_id:
            parent = await self.row_on(conn, actor, parent_id)
            if parent["revision"] != parent_revision:
                raise CnbError(409, "Phản hồi trước đã đổi. Đọc lại nguồn trước khi hỏi tiếp.")
            parent_hash = await self.parent_source_on(conn, actor, parent)
            siblings = await self.publications.rows(
                conn,
                "SELECT id FROM agent_rt.cnb_group_question WHERE tenant_id=:tenant AND agent=:agent AND parent_question_id=:parent",
                {"parent": parent_id},
            )
            if siblings:
                raise CnbError(
                    409,
                    "Trao đổi này đã có câu hỏi tiếp. Mở lịch sử để xem; không tạo vòng hoặc nhánh mới.",
                )
            if (
                parent["conversation_id"] != values["conversation_id"]
                or parent["recipient_identity_id"] != values["identity_id"]
            ):
                raise CnbError(409, "Câu hỏi tiếp phải giữ đúng người và nhóm của trao đổi trước.")
        target = await self.publications.target_on(conn, actor, values["conversation_id"])
        if origin:
            await self.publications.origin_on(
                conn,
                actor,
                {"origin_event_id": origin["event_id"], "origin_access_revision": origin["revision"]},
                lock=True,
            )
            if target["channel"] != origin["channel"]:
                raise CnbError(409, "Nhóm phải thuộc cùng tài khoản Zalo với chat riêng hiện tại.")
        identity = await self.recipient_on(conn, actor, target, values["identity_id"])
        counts = await self.publications.rows(
            conn,
            """SELECT count(*) FILTER(WHERE status IN ('pending','waiting')) live,
            count(*) FILTER(WHERE recipient_identity_id=:identity AND created_at>:day) recent
            FROM agent_rt.cnb_group_question WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner""",
            {"owner": actor.subject, "identity": identity["id"], "day": self.clock() - timedelta(days=1)},
        )
        if counts[0]["live"] >= 20 or counts[0]["recent"] >= 2:
            raise CnbError(409, "Đã đạt giới hạn 20 trao đổi đang mở hoặc 2 câu hỏi/người trong 24 giờ.")
        now = self.clock()
        qid, code = uuid.uuid4().hex, secrets.token_hex(4).upper()
        public_text = published_question(re.sub(r"[\r\n]+", " ", identity["name"]), question, code)
        made = await self.publications.draft_on(
            conn,
            actor,
            {
                "conversation_id": target["id"],
                "public_text": public_text,
                "request_key": "question:" + qid,
            },
            origin=origin,
        )
        deadline = now + timedelta(minutes=values["wait_minutes"])
        retain = now + timedelta(days=target["retention_days"])
        if parent:
            retain = min(retain, parent["retain_until"])
        if origin:
            retain = min(retain, origin["received_at"] + timedelta(days=origin["retention_days"]))
        if (
            origin
            and deadline + timedelta(minutes=15 if values.get("result_route") == "zalo" else 0) > retain
        ):
            raise CnbError(
                409,
                "Thời hạn lưu tin gốc không đủ cho hạn chờ và báo kết quả. Tạo câu hỏi mới trên Web với hạn phù hợp.",
            )
        if parent and deadline > parent["created_at"] + timedelta(days=2):
            raise CnbError(422, "Hạn chờ câu hỏi tiếp phải nằm trong 48 giờ từ câu hỏi đầu tiên.")
        if (
            parent
            and deadline + timedelta(minutes=15 if values.get("result_route") == "zalo" else 0)
            > parent["retain_until"]
        ):
            raise CnbError(
                409, "Thời hạn lưu trao đổi trước không đủ cho hạn chờ mới. Chọn thời gian chờ ngắn hơn."
            )
        await conn.execute(
            text("""INSERT INTO agent_rt.cnb_group_question
            (tenant_id,agent,id,owner_subject,request_key,request_digest,project_id,conversation_id,conversation_revision,
            project_revision,recipient_identity_id,identity_revision,publication_id,code,created_at,deadline,retain_until,
            round_number,parent_question_id,parent_revision,parent_reply_event_id,parent_reply_hash)
            VALUES(:tenant,:agent,:id,:owner,:key,:digest,:project,:conversation,:cr,:pr,:identity,:ir,:publication,:code,:at,:deadline,:retain,
            :round,:parent,:parent_revision,:parent_event,:parent_hash)"""),
            {
                **self.scope,
                "id": qid,
                "owner": actor.subject,
                "key": values["request_key"],
                "digest": digest,
                "project": target["project_id"],
                "conversation": target["id"],
                "cr": target["conversation_revision"],
                "pr": target["project_revision"],
                "identity": identity["id"],
                "ir": identity["revision"],
                "publication": made["id"],
                "code": code,
                "at": now,
                "deadline": deadline,
                "retain": retain,
                "round": 2 if parent else 1,
                "parent": parent_id,
                "parent_revision": parent_revision,
                "parent_event": parent["reply_event_id"] if parent else None,
                "parent_hash": parent_hash,
            },
        )
        await self.plugin._audit(conn, actor, "group_question.created", "group_question", qid)
        if parent or origin:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_publication SET retain_until=least(retain_until,:retain) WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                ),
                {**self.scope, "id": made["id"], "retain": retain},
            )
        from .question_results import QuestionResults

        await QuestionResults(self.plugin, clock=self.clock).create_on(
            conn, actor, qid, values, target, deadline
        )
        if parent or origin:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_question_delivery SET retain_until=least(retain_until,:retain) WHERE tenant_id=:tenant AND agent=:agent AND question_id=:id"
                ),
                {**self.scope, "id": qid, "retain": retain},
            )
        return {"id": qid, "publication_id": made["id"], "publication_revision": 1, "duplicate": False}

    async def publication_guard_on(self, conn, actor, publication, *, lock=False):
        rows = await self.publications.rows(
            conn,
            "SELECT * FROM agent_rt.cnb_group_question WHERE tenant_id=:tenant AND agent=:agent AND publication_id=:publication",
            {"publication": publication["id"]},
        )
        if not rows:
            return
        row = rows[0]
        if (
            row["owner_subject"] != actor.subject
            or row["status"] not in ACTIVE
            or row["deadline"] <= self.clock()
        ):
            raise CnbError(409, "Trao đổi đã dừng hoặc hết hạn; không gửi câu hỏi.")
        await self.require_runtime()
        await self.valid_on(conn, actor, row, lock=lock)
        from .question_results import QuestionResults

        await QuestionResults(self.plugin, clock=self.clock).publication_guard_on(conn, actor, row, lock=lock)
        runtime = await self.publications.rows(
            conn, "SELECT * FROM agent_rt.cnb_question_runtime WHERE tenant_id=:tenant AND agent=:agent"
        )
        if (
            not runtime
            or runtime[0]["last_error_code"]
            or runtime[0]["last_tick_at"] <= self.clock() - timedelta(minutes=1)
        ):
            raise CnbError(409, "Bộ theo dõi chưa có nhịp hoạt động mới. Kiểm tra server rồi duyệt lại.")

    async def finish_on(self, conn, row, status, error=None, reply=None):
        await conn.execute(
            text("""UPDATE agent_rt.cnb_group_question SET status=:status,error_code=:error,
            reply_event_id=:reply,finished_at=:at,revision=revision+1
            WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
            {
                **self.scope,
                "id": row["id"],
                "status": status,
                "error": error,
                "reply": reply,
                "at": self.clock(),
            },
        )

    async def advance(self, state, at):
        actor = ActorContext(state.owner_subject, "owner")
        async with self.plugin.db.engine.begin() as conn:
            try:
                row = await self.row_on(conn, actor, state.question_id, lock=True)
            except CnbError:
                return Decision(done="question:unavailable")
            if row["status"] not in ACTIVE:
                return Decision(done="question:" + row["status"])
            try:
                _, identity = await self.valid_on(conn, actor, row)
                publication = await self.publications.row_on(conn, actor, row["publication_id"])
            except CnbError:
                await self.finish_on(conn, row, "unavailable", "policy_changed")
                return Decision(done="question:unavailable")
            status = publication["status"]
            if status in ("canceled", "expired", "unknown"):
                outcome = {"canceled": "canceled", "expired": "expired", "unknown": "unknown"}[status]
                await self.finish_on(conn, row, outcome, "publication_" + status)
                return Decision(done="question:" + outcome)
            if status == "provider_sent":
                replies = await self.publications.rows(
                    conn,
                    """SELECT id FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent
                    AND project_id=:project AND conversation_id=:conversation AND sender_id=:sender AND origin='inbound'
                    AND received_at>=:sent AND received_at<=:deadline AND received_at<=:at
                    AND (source_at IS NULL OR (source_at>=:sent AND source_at<=:deadline AND source_at<=:at))
                    AND lower(ltrim(body)) LIKE :prefix AND length(trim(substring(ltrim(body) FROM 13)))>0
                    ORDER BY received_at,id LIMIT 1""",
                    {
                        "project": row["project_id"],
                        "conversation": row["conversation_id"],
                        "sender": identity["external_id"],
                        "sent": publication["finished_at"],
                        "deadline": row["deadline"],
                        "at": at,
                        "prefix": correlation(row["code"]).lower() + " %",
                    },
                )
                if replies:
                    await self.finish_on(conn, row, "answered", reply=replies[0]["id"])
                    await self.plugin._audit(
                        conn, actor, "group_question.answered", "group_question", row["id"]
                    )
                    return Decision(done="question:answered")
                if row["status"] != "waiting":
                    await conn.execute(
                        text(
                            "UPDATE agent_rt.cnb_group_question SET status='waiting',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                        ),
                        {**self.scope, "id": row["id"]},
                    )
            # A restart may process a reply after the deadline. Its source/receipt times above,
            # not the processing time, decide eligibility. Never accept a late-arriving reply.
            if row["deadline"] <= at:
                await self.finish_on(conn, row, "expired", "deadline")
                return Decision(done="question:expired")
        return Decision(wait_for="clock", wake_at=min(at + timedelta(seconds=30), row["deadline"]))

    async def list(self, actor, page=0):
        async with self.plugin.db.engine.connect() as conn:
            await ProjectBriefs(self.plugin).owner_on(actor, conn)
            rows = await self.publications.rows(
                conn,
                """SELECT q.*,p.status publication_status,p.public_text,p.revision publication_revision,
                c.title group_title,c.channel,c.thread_id,j.title project_title,n.name recipient_name,i.external_id recipient_uid,
                p.origin_event_id IS NOT NULL from_owner_dm,
                (SELECT child.id FROM agent_rt.cnb_group_question child WHERE child.tenant_id=q.tenant_id AND child.agent=q.agent AND child.parent_question_id=q.id) followup_id,
                e.id answer_source_id,e.body<>'' answer_present,e.received_at answer_received_at,j.retention_days current_retention,
                coalesce(d.status,'web_only') notification_status,coalesce(d.revision,0) notification_revision,
                d.finished_at notification_finished_at,d.error_code notification_error_code,
                di.account notification_account,di.external_id notification_uid
                FROM agent_rt.cnb_group_question q JOIN agent_rt.cnb_publication p
                ON (p.tenant_id,p.agent,p.id)=(q.tenant_id,q.agent,q.publication_id)
                JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(q.tenant_id,q.agent,q.conversation_id)
                JOIN agent_rt.cnb_project j ON (j.tenant_id,j.agent,j.id)=(q.tenant_id,q.agent,q.project_id)
                LEFT JOIN agent_rt.cnb_identity i ON (i.tenant_id,i.agent,i.id)=(q.tenant_id,q.agent,q.recipient_identity_id)
                LEFT JOIN agent_rt.cnb_person n ON (n.tenant_id,n.agent,n.id)=(i.tenant_id,i.agent,i.person_id)
                LEFT JOIN agent_rt.cnb_event e ON (e.tenant_id,e.agent,e.id)=(q.tenant_id,q.agent,q.reply_event_id)
                LEFT JOIN agent_rt.cnb_question_delivery d ON (d.tenant_id,d.agent,d.question_id)=(q.tenant_id,q.agent,q.id)
                LEFT JOIN agent_rt.cnb_identity di ON (di.tenant_id,di.agent,di.id)=(d.tenant_id,d.agent,d.identity_id)
                WHERE q.tenant_id=:tenant AND q.agent=:agent AND q.owner_subject=:owner AND q.retain_until>:at
                ORDER BY q.created_at DESC,q.id LIMIT 51 OFFSET :offset""",
                {"owner": actor.subject, "at": self.clock(), "offset": max(0, page) * 50},
            )
            for row in rows:
                try:
                    await self.valid_on(conn, actor, row)
                    if row["status"] == "answered" and (
                        not row["answer_source_id"]
                        or not row["answer_present"]
                        or row["answer_received_at"] + timedelta(days=row["current_retention"])
                        <= self.clock()
                    ):
                        raise CnbError(409, "Nguồn đã xóa.")
                except CnbError:
                    row.update(status="unavailable", public_text="", recipient_uid=None)
                if row["status"] in ACTIVE:
                    if row["publication_status"] in ("canceled", "expired", "unknown"):
                        row["status"] = row["publication_status"]
                    elif row["deadline"] <= self.clock():
                        row["status"] = "closing"
            runtime = await self.publications.rows(
                conn,
                "SELECT last_tick_at,last_error_code FROM agent_rt.cnb_question_runtime WHERE tenant_id=:tenant AND agent=:agent",
            )
        return {
            "items": rows[:50],
            "page": max(0, page),
            "has_more": len(rows) > 50,
            "configured": self.enabled(),
            "engine": await self.runtime(),
            "runtime": runtime[0] if runtime else None,
        }

    async def result(self, actor, qid):
        async with self.plugin.db.engine.connect() as conn:
            row = await self.row_on(conn, actor, qid)
            return await self.result_on(conn, actor, row)

    async def result_on(self, conn, actor, row, *, lock=False):
        await self.valid_on(conn, actor, row)
        if row["status"] != "answered" or not row["reply_event_id"]:
            raise CnbError(409, "Chưa có phản hồi hợp lệ hoặc nguồn đã bị xóa.")
        events = await self.publications.rows(
            conn,
            """SELECT e.id,e.project_id,e.conversation_id,e.message_id,e.sender_id,e.source_at,e.received_at,
                left(e.body,10000) body,length(e.body)>10000 truncated
                FROM agent_rt.cnb_event e JOIN agent_rt.cnb_project p
                ON (p.tenant_id,p.agent,p.id)=(e.tenant_id,e.agent,e.project_id)
                WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.id=:event AND e.project_id=:project
                AND e.conversation_id=:conversation AND e.received_at+make_interval(days=>p.retention_days)>:at AND e.body<>''"""
            + (" FOR SHARE OF e" if lock else ""),
            {
                "event": row["reply_event_id"],
                "project": row["project_id"],
                "conversation": row["conversation_id"],
                "at": self.clock(),
            },
        )
        if not events:
            raise CnbError(410, "Nguồn phản hồi đã xóa hoặc hết thời hạn lưu.")
        children = await self.publications.rows(
            conn,
            "SELECT id FROM agent_rt.cnb_group_question WHERE tenant_id=:tenant AND agent=:agent AND parent_question_id=:id",
            {"id": row["id"]},
        )
        return {
            "question_id": row["id"],
            "revision": row["revision"],
            "round_number": row["round_number"],
            "followup_id": children[0]["id"] if children else None,
            "status": "claim",
            "evidence": events[0],
        }

    async def cancel(self, actor, qid, revision):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.row_on(conn, actor, qid)
            publication = await self.publications.row_on(conn, actor, row["publication_id"], lock=True)
            row = await self.row_on(conn, actor, qid, lock=True)
            if row["status"] not in ACTIVE or row["revision"] != revision:
                raise CnbError(409, "Trao đổi đã thay đổi hoặc đã dừng. Tải lại danh sách.")
            if publication["status"] in ("draft", "queued"):
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_publication SET status='canceled',finished_at=:at,error_code='question_canceled',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                    ),
                    {**self.scope, "id": publication["id"], "at": self.clock()},
                )
            await self.finish_on(conn, row, "canceled", "owner_canceled")
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_question_delivery SET status='canceled',finished_at=:at,error_code='question_canceled',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND question_id=:id AND status IN ('awaiting_result','queued')"
                ),
                {**self.scope, "id": qid, "at": self.clock()},
            )
            await self.plugin._audit(conn, actor, "group_question.canceled", "group_question", qid)
        return {"id": qid, "status": "canceled", "publication_status": publication["status"]}


class QuestionCoordinator:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.service = GroupQuestions(plugin, clock=clock)

    async def metadata(self, error=None):
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_question_runtime(tenant_id,agent,last_tick_at,last_error_code)
                VALUES(:tenant,:agent,:at,:error) ON CONFLICT(tenant_id,agent) DO UPDATE SET last_tick_at=:at,last_error_code=:error"""),
                {**self.service.scope, "at": self.service.clock(), "error": error},
            )

    async def tick(self):
        if not self.service.enabled():
            return {"status": "disabled"}
        async with self.plugin.db.engine.connect() as guard:
            key = {"key": f"{self.plugin.tenant}:{self.plugin.agent}:question-coordinator"}
            if not (
                await guard.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:key,0))"), key)
            ).scalar_one():
                return {"status": "busy"}
            try:
                await self.metadata()
                if not (await self.service.runtime())["enabled"]:
                    return {"status": "paused"}
                rows = await self.plugin._all(
                    """SELECT id,owner_subject,engine_id FROM agent_rt.cnb_group_question
                    WHERE tenant_id=:tenant AND agent=:agent AND status IN ('pending','waiting') ORDER BY created_at,id LIMIT 20""",
                    {},
                )
                for row in rows:
                    if row["engine_id"] is None:
                        case = await self.plugin.ctx.cases.open(
                            KIND,
                            row["id"],
                            channel="cnb-question",
                            conversation_id=row["id"],
                            user_id=row["owner_subject"],
                            state=QuestionCaseState(
                                question_id=row["id"], owner_subject=row["owner_subject"]
                            ),
                        )
                        async with self.plugin.db.engine.begin() as conn:
                            await conn.execute(
                                text(
                                    "UPDATE agent_rt.cnb_group_question SET engine_id=:engine WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND engine_id IS NULL"
                                ),
                                {**self.service.scope, "id": row["id"], "engine": case.id},
                            )
                    else:
                        case = await self.plugin.ctx.cases.read(KIND, row["engine_id"])
                        if case is None or case.status in ("done", "stopped", "needs_human"):
                            async with self.plugin.db.engine.begin() as conn:
                                current = await self.service.row_on(
                                    conn, ActorContext(row["owner_subject"], "owner"), row["id"], lock=True
                                )
                                if current["status"] in ACTIVE:
                                    await self.service.finish_on(
                                        conn, current, "unavailable", "engine_stopped"
                                    )
                return {"status": "ready", "checked": len(rows)}
            finally:
                await guard.execute(text("SELECT pg_advisory_unlock(hashtextextended(:key,0))"), key)

    async def run(self):
        from .question_results import QuestionResults

        while True:
            try:
                await self.tick()
                await QuestionResults(self.plugin).tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                await self.metadata("question_coordinator_failed")
            await asyncio.sleep(5)
