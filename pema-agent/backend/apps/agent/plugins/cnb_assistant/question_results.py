"""One optional private owner report per bounded question; never a group or staff route."""

from __future__ import annotations

import hashlib
from datetime import timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from .connector_auth import ConnectorAdmin
from .domain import ActorContext, CnbError
from .group_questions import GroupQuestions
from .owner_access import OwnerAccess

PENDING = ("awaiting_result", "queued")


class QuestionResults:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.questions = GroupQuestions(plugin, clock=clock)
        self.publications = self.questions.publications
        self.clock = self.questions.clock
        self.scope = self.questions.scope

    async def policy_on(self, conn, actor, identity_id, *, lock=False):
        policies = await self.publications.rows(
            conn,
            """SELECT a.conversation_id,c.thread_id FROM agent_rt.cnb_owner_dm a
            JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(a.tenant_id,a.agent,a.conversation_id)
            WHERE a.tenant_id=:tenant AND a.agent=:agent AND a.identity_id=:identity AND a.owner_subject=:owner""",
            {"identity": identity_id, "owner": actor.subject},
        )
        if not policies:
            return None
        policy = await OwnerAccess(self.plugin).active(
            policies[0]["conversation_id"], policies[0]["thread_id"], conn=conn, lock=lock
        )
        if not getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False):
            return None
        if not policy or policy["expires_at"] <= self.clock():
            return None
        return policy

    async def routes(self, actor, channel):
        if not getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False):
            actor.require_owner()
            return []
        options = (await OwnerAccess(self.plugin).policies(actor))["identities"]
        return [
            {k: r[k] for k in ("id", "account", "external_id", "expires_at", "retention_days")}
            for r in options
            if r["effective"] and "zalo-" + r["account"] == channel
        ]

    async def create_on(self, conn, actor, qid, values, target, deadline):
        route = values.get("result_route", "web")
        identity = values.get("result_identity_id")
        if route == "web" and not identity:
            return
        if route != "zalo" or not identity:
            raise CnbError(422, "Chọn chỉ lưu Web hoặc đúng UID chủ có chat riêng để nhận kết quả.")
        policy = await self.policy_on(conn, actor, identity, lock=True)
        if (
            not policy
            or policy["channel"] != target["channel"]
            or policy["expires_at"] < deadline + timedelta(minutes=15)
        ):
            raise CnbError(
                409,
                "Chat riêng của chủ cần cùng tài khoản Zalo và còn quyền ít nhất15phút sau hạn chờ. Kiểm tra Thiết lập trợ lý.",
            )
        retain_until = self.clock() + timedelta(days=min(target["retention_days"], policy["retention_days"]))
        if retain_until < deadline + timedelta(minutes=15):
            raise CnbError(
                409,
                "Thời gian chờ cần ngắn hơn thời hạn lưu của dự án và chat riêng ít nhất15phút. Chọn hạn chờ ngắn hơn trước khi báo Zalo.",
            )
        await conn.execute(
            text("""INSERT INTO agent_rt.cnb_question_delivery
            (tenant_id,agent,question_id,identity_id,access_revision,retain_until)
            VALUES(:tenant,:agent,:question,:identity,:revision,:retain)"""),
            {
                **self.scope,
                "question": qid,
                "identity": identity,
                "revision": policy["revision"],
                "retain": retain_until,
            },
        )

    async def row_on(self, conn, actor, qid, *, lock=False):
        await self.questions.row_on(conn, actor, qid)
        rows = await self.publications.rows(
            conn,
            "SELECT * FROM agent_rt.cnb_question_delivery WHERE tenant_id=:tenant AND agent=:agent AND question_id=:id"
            + (" FOR UPDATE" if lock else ""),
            {"id": qid},
        )
        if not rows:
            raise CnbError(404, "Trao đổi này chỉ lưu kết quả trên Web.")
        return rows[0]

    async def publication_guard_on(self, conn, actor, q, *, lock=False):
        rows = await self.publications.rows(
            conn,
            "SELECT * FROM agent_rt.cnb_question_delivery WHERE tenant_id=:tenant AND agent=:agent AND question_id=:id",
            {"id": q["id"]},
        )
        if not rows or rows[0]["status"] == "canceled":
            return
        row = rows[0]
        policy = await self.policy_on(conn, actor, row["identity_id"], lock=lock)
        target = await self.publications.target_on(conn, actor, q["conversation_id"])
        if (
            row["status"] != "awaiting_result"
            or row["retain_until"] <= self.clock()
            or not policy
            or policy["revision"] != row["access_revision"]
            or policy["channel"] != target["channel"]
            or policy["expires_at"] < q["deadline"] + timedelta(minutes=15)
        ):
            raise CnbError(
                409,
                "Quyền nhận kết quả riêng đã đổi. Kiểm tra Thiết lập trợ lý, hoặc tắt báo Zalo cho trao đổi này để chỉ lưu Web trước khi duyệt câu hỏi.",
            )

    async def finish_on(self, conn, row, status, code=None):
        await conn.execute(
            text("""UPDATE agent_rt.cnb_question_delivery SET status=:status,error_code=:code,
            finished_at=:at,revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND question_id=:id"""),
            {**self.scope, "id": row["question_id"], "status": status, "code": code, "at": self.clock()},
        )

    async def cancel(self, actor, qid, revision):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.row_on(conn, actor, qid, lock=True)
            if row["revision"] != revision or row["status"] not in PENDING:
                raise CnbError(409, "Lượt báo riêng đã đổi hoặc đang/đã gửi. Tải lại trạng thái.")
            await self.finish_on(conn, row, "canceled", "owner_canceled")
            await self.plugin._audit(conn, actor, "question_result.canceled", "group_question", qid)
        return {"question_id": qid, "status": "canceled"}

    async def prune(self):
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text("""UPDATE agent_rt.cnb_question_delivery SET status='unknown',finished_at=:at,
                error_code='worker_interrupted',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND status='sending'"""),
                {**self.scope, "at": self.clock()},
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_question_delivery SET identity_id=NULL,access_revision=NULL,
                event_id=NULL,event_hash=NULL,status=CASE WHEN status IN ('awaiting_result','queued') THEN 'expired' ELSE status END,
                error_code='retention_expired',revision=revision+1
                WHERE tenant_id=:tenant AND agent=:agent AND retain_until<=:at AND (identity_id IS NOT NULL OR event_hash IS NOT NULL)"""),
                {**self.scope, "at": self.clock()},
            )

    async def validate_on(self, conn, actor, row, *, lock=False):
        q = await self.questions.row_on(conn, actor, row["question_id"])
        if q["status"] not in ("answered", "expired") or not q["finished_at"]:
            raise CnbError(409, "Chưa có kết quả hợp lệ để báo riêng.")
        if min(q["retain_until"], row["retain_until"]) <= self.clock():
            raise CnbError(410, "Nội dung đã hết thời hạn lưu.")
        target = await self.publications.target_on(conn, actor, q["conversation_id"], lock=lock)
        _, recipient = await self.questions.valid_on(conn, actor, q, lock=lock)
        publication = await self.publications.row_on(conn, actor, q["publication_id"])
        if publication["status"] != "provider_sent":
            raise CnbError(409, "Chưa có xác nhận provider nhận câu hỏi; không báo đã hỏi người nhận.")
        policy = await self.policy_on(conn, actor, row["identity_id"], lock=lock)
        if (
            not policy
            or policy["revision"] != row["access_revision"]
            or policy["channel"] != target["channel"]
        ):
            raise CnbError(409, "Quyền hoặc đích chat riêng của chủ đã thay đổi.")
        if q["status"] == "answered":
            result = await self.questions.result_on(conn, actor, q, lock=lock)
            event = result["evidence"]
            body_hash = hashlib.sha256(event["body"].encode()).hexdigest()
            if row["status"] != "awaiting_result" and (
                row["event_id"] != event["id"] or row["event_hash"] != body_hash
            ):
                raise CnbError(409, "Nguồn phản hồi đã thay đổi sau khi chuẩn bị báo riêng.")
        else:
            event, body_hash = None, None
        if row["outcome"] and row["outcome"] != q["status"]:
            raise CnbError(409, "Kết quả trao đổi đã thay đổi.")
        return q, target, recipient, policy, event, body_hash

    async def stage(self, qid, actor):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.row_on(conn, actor, qid, lock=True)
            if row["status"] not in PENDING:
                return {"status": row["status"]}
            q = await self.questions.row_on(conn, actor, qid)
            if q["status"] in ("pending", "waiting"):
                return {"status": "waiting"}
            try:
                q, _, _, _, event, body_hash = await self.validate_on(conn, actor, row)
            except CnbError:
                await self.finish_on(conn, row, "blocked", "source_or_access_changed")
                return {"status": "blocked"}
            ready = row["ready_at"] or q["finished_at"]
            if ready <= self.clock() - timedelta(minutes=15):
                await self.finish_on(conn, row, "expired", "delivery_window_expired")
                return {"status": "expired"}
            await conn.execute(
                text("""UPDATE agent_rt.cnb_question_delivery SET status='sending',ready_at=:ready,
                event_id=:event,event_hash=:hash,outcome=:outcome,revision=revision+1
                WHERE tenant_id=:tenant AND agent=:agent AND question_id=:id"""),
                {
                    **self.scope,
                    "id": qid,
                    "ready": ready,
                    "event": event["id"] if event else None,
                    "hash": body_hash,
                    "outcome": q["status"],
                },
            )
        return {"status": "sending", "question_id": qid}

    def message(self, q, target, recipient, event):
        header = f"Kết quả trao đổi {q['code']}\nNhóm: {target['title'][:120]}\nNgười được hỏi: {recipient['name'][:80]}"
        if event:
            stamp = (
                event["received_at"]
                .astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
                .strftime("%d/%m/%Y %H:%M")
            )
            quote = event["body"][:600]
            suffix = "…" if len(event["body"]) > 600 or event["truncated"] else ""
            detail = f"\nNhận phản hồi lúc {stamp} (giờ Việt Nam).\nNguyên văn người trả lời, chưa kiểm chứng:\n{quote}{suffix}"
        else:
            detail = "\nĐã hết thời gian chờ; trợ lý chưa tiếp nhận phản hồi đáp ứng đúng UID và mã đối chiếu trong hạn."
        return header + detail + "\nXem nguồn và kết quả riêng trên Web → CNB Assistant → Hỏi & theo dõi."

    async def deliver(self, qid, actor, *, send=None):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.row_on(conn, actor, qid)
            if row["status"] != "sending":
                return {"status": row["status"]}
            try:
                q, target, recipient, policy, event, _ = await self.validate_on(conn, actor, row, lock=True)
            except CnbError:
                row = await self.row_on(conn, actor, qid, lock=True)
                if row["status"] == "sending":
                    await self.finish_on(conn, row, "blocked", "source_or_access_changed")
                return {"status": "blocked"}
            row = await self.row_on(conn, actor, qid, lock=True)
            if row["status"] != "sending":
                return {"status": row["status"]}
            if not row["ready_at"] or row["ready_at"] <= self.clock() - timedelta(minutes=15):
                await self.finish_on(conn, row, "expired", "delivery_window_expired")
                return {"status": "expired"}
            if not (await self.questions.runtime())["enabled"]:
                await self.finish_on(conn, row, "blocked", "engine_disabled")
                return {"status": "blocked"}
            body = {
                "delivery_id": "cnb-"
                + hashlib.sha256(
                    f"{self.plugin.tenant}:{self.plugin.agent}:question-result:{qid}".encode()
                ).hexdigest(),
                "thread_id": policy["thread_id"],
                "text": self.message(q, target, recipient, event),
            }
            try:
                outcome = (
                    await send(body)
                    if send
                    else await ConnectorAdmin(self.plugin.ctx).call(
                        actor,
                        "POST",
                        "/accounts/" + policy["channel"].removeprefix("zalo-") + "/owner-dm-reply",
                        body,
                    )
                )
                status = "provider_sent" if outcome.get("status") == "provider_sent" else "unknown"
            except Exception:
                status = "unknown"
            await self.finish_on(conn, row, status)
            await self.plugin._audit(conn, actor, "question_result." + status, "group_question", qid)
        return {"status": status, "question_id": qid}

    async def tick(self, *, send=None):
        if not self.questions.enabled():
            return {"status": "disabled"}
        async with self.plugin.db.engine.connect() as guard:
            key = {"key": f"{self.plugin.tenant}:{self.plugin.agent}:question-result-worker"}
            if not (
                await guard.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:key,0))"), key)
            ).scalar_one():
                return {"status": "busy"}
            try:
                await self.prune()
                if not (await self.questions.runtime())["enabled"]:
                    return {"status": "paused"}
                rows = await self.publications.rows(
                    guard,
                    """SELECT d.question_id,q.owner_subject FROM agent_rt.cnb_question_delivery d
                    JOIN agent_rt.cnb_group_question q ON (q.tenant_id,q.agent,q.id)=(d.tenant_id,d.agent,d.question_id)
                    WHERE d.tenant_id=:tenant AND d.agent=:agent AND d.status IN ('awaiting_result','queued')
                    AND q.status NOT IN ('pending','waiting') ORDER BY d.created_at,d.question_id LIMIT 1""",
                )
                if not rows:
                    return {"status": "idle"}
                row = rows[0]
                actor = ActorContext(row["owner_subject"], "owner")
                staged = await self.stage(row["question_id"], actor)
                return (
                    await self.deliver(row["question_id"], actor, send=send)
                    if staged["status"] == "sending"
                    else staged
                )
            finally:
                await guard.execute(text("SELECT pg_advisory_unlock(hashtextextended(:key,0))"), key)
