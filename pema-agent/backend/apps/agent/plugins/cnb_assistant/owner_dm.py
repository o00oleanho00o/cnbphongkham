"""Durable, consented private owner turns. This worker cannot route to a group."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from .chat import OwnerChat
from .connector_auth import ConnectorAdmin
from .digest_intents import digest_request, parse_digest
from .digests import Digests
from .domain import ActorContext, CnbError
from .owner_access import OwnerAccess
from .owner_commands import ANNOUNCE, COMMAND, NAMED_ANNOUNCE, OwnerCommands
from .project_briefs import ProjectBriefs
from .publication_intents import publication_request
from .publications import Publications
from .question_drafts import QuestionDrafts
from .question_intents import question_request
from .report_intents import report_request
from .reports import ReportService
from .research import PublicResearch
from .research_intents import parse_research, research_request


class OwnerDM:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}
        self.access = OwnerAccess(plugin)

    async def prune(self):
        await self.access.expire()
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text("""DELETE FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent AND id IN
              (SELECT e.id FROM agent_rt.cnb_event e JOIN agent_rt.cnb_owner_dm a
              ON (a.tenant_id,a.agent,a.conversation_id)=(e.tenant_id,e.agent,e.conversation_id)
              WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.received_at<now()-make_interval(days=>a.retention_days)
              ORDER BY e.received_at LIMIT 100)"""),
                self.scope,
            )

    async def load(self, event=None):
        rows = await self.plugin._all(
            """SELECT r.*,e.body,e.sender_id,e.source_at,e.received_at,e.project_id,e.conversation_id,
          c.title conversation_title,p.timezone FROM agent_rt.cnb_owner_dm_reply r
          JOIN agent_rt.cnb_event e ON (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.event_id)
          JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
          JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
          WHERE r.tenant_id=:tenant AND r.agent=:agent AND r.status='pending' AND (:event='' OR r.event_id=:event)
          ORDER BY r.created_at,r.event_id LIMIT 1""",
            {"event": event or ""},
        )
        return rows[0] if rows else None

    @staticmethod
    def valid(row, policy):
        now = datetime.now(UTC)
        return bool(
            policy
            and row["access_revision"] == policy["revision"]
            and row["created_at"] > now - timedelta(minutes=3)
            and (row["source_at"] is None or row["source_at"] > now - timedelta(minutes=15))
        )

    async def cancel(self, conn, event, code="access_changed"):
        await conn.execute(
            text("""UPDATE agent_rt.cnb_owner_dm_reply SET status='canceled',prepared_text=NULL,citations='[]',
          project_refs='[]',report_refs='[]',error_code=:code,finished_at=now() WHERE tenant_id=:tenant AND agent=:agent AND event_id=:event AND status='pending'"""),
            {**self.scope, "event": event, "code": code},
        )

    async def prepare_one(self, *, model=None):
        row = await self.load()
        if not row:
            return {"status": "idle"}
        policy = await self.access.active(row["conversation_id"], row["sender_id"])
        if not self.valid(row, policy):
            async with self.plugin.db.engine.begin() as conn:
                await self.cancel(conn, row["event_id"])
            return {"status": "canceled"}
        if row["prepared_text"] is not None:
            if not row["scope_checked"]:
                async with self.plugin.db.engine.begin() as conn:
                    await self.cancel(conn, row["event_id"], "scope_unverified")
                return {"status": "canceled"}
            return {"status": "prepared", "event_id": row["event_id"]}
        actor = ActorContext(policy["owner_subject"], "owner")
        citations = []
        project_refs = []
        report_refs = []
        research_command = research_request(row["body"])
        research_proposal = parse_research(row["body"]) if research_command else None
        question_command = not research_command and question_request(row["body"])
        digest_command = not research_command and not question_command and digest_request(row["body"])
        command = (
            not research_command
            and not question_command
            and not digest_command
            and bool(COMMAND.search(row["body"]))
        )
        announce = (
            not question_command
            and not research_command
            and not digest_command
            and bool(
                ANNOUNCE.search(row["body"])
                or NAMED_ANNOUNCE.search(row["body"])
                or publication_request(row["body"])
            )
        )
        publication_draft_id = None
        digest_schedule_id = None
        digest_proposal = None
        if research_command:
            answer = (research_proposal or {}).get(
                "clarify"
            ) or "Mình sẽ lưu nháp để bạn kiểm tra nội dung công khai trên Web; chưa tra cứu Web."
        elif digest_command:
            digest_proposal = parse_digest(
                row["body"], await self.plugin.projects(actor), timezone=row["timezone"]
            )
            answer = digest_proposal.get("clarify") or (
                "Mình đã nhận yêu cầu lịch báo cáo. Mình sẽ lưu ở trạng thái tắt để bạn xem trước trên Web → Lịch báo cáo."
            )
        elif question_command:
            answer = "Mình chỉ soạn nháp câu hỏi để bạn duyệt trên Web → Hỏi & theo dõi; chưa gửi câu hỏi."
        elif announce:
            answer = "Để thông báo ngay trong nhóm, bạn mở đúng nhóm rồi @ mình và ghi “nhắc mọi người …”. Mình chưa gửi sang nhóm nào từ chat riêng này."
            if Publications(self.plugin).enabled():
                answer = "Bạn muốn gửi lên nhóm nào và nội dung gì? Ghi “Nhắc lên nhóm [tên nhóm]: [nội dung]” để tạo bản nháp, rồi duyệt trên Web → Gửi lên nhóm. Mình chưa gửi tin lên nhóm."
        elif not command:
            history = await self.plugin._all(
                """SELECT e.body question,r.prepared_text answer,r.citations,r.project_refs,r.report_refs FROM agent_rt.cnb_owner_dm_reply r
              JOIN agent_rt.cnb_event e ON (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.event_id)
              WHERE r.tenant_id=:tenant AND r.agent=:agent AND e.conversation_id=:id
              AND r.status='provider_sent' AND r.access_revision=:revision AND r.prepared_text IS NOT NULL AND r.scope_checked AND r.publication_draft_id IS NULL AND r.digest_schedule_id IS NULL AND NOT r.research_command
              ORDER BY r.created_at DESC,r.event_id DESC LIMIT 8""",
                {"id": row["conversation_id"], "revision": policy["revision"]},
            )
            eligible_history = []
            for item in history:
                if report_request(row["body"]) and item["report_refs"]:
                    continue
                try:
                    await ProjectBriefs(self.plugin).verify(actor, item["project_refs"])
                    await ReportService(self.plugin).verify_refs(actor, item["report_refs"])
                except CnbError:
                    continue
                eligible_history.append(item)
                project_refs.extend(ref for ref in item["project_refs"] if ref not in project_refs)
                report_refs.extend(ref for ref in item["report_refs"] if ref not in report_refs)
                for citation in item["citations"]:
                    if citation not in citations:
                        citations.append(citation)
            try:
                result = await OwnerChat(self.plugin).chat(
                    actor,
                    row["project_id"],
                    row["body"][:10000],
                    workspace=True,
                    origin_event_id=row["event_id"],
                    model=model,
                    history=[
                        {"question": item["question"], "answer": item["answer"]}
                        for item in reversed(eligible_history)
                    ],
                )
                answer = result["text"]
                citations.extend(c for c in result["citations"] if c not in citations)
                project_refs.extend(ref for ref in result.get("project_refs", []) if ref not in project_refs)
                report_refs.extend(ref for ref in result.get("report_refs", []) if ref not in report_refs)
            except Exception:
                answer = "Mình chưa xử lý được câu hỏi này. Bạn kiểm tra cấu hình Model hoặc nguồn trên Web rồi hỏi lại; chưa có tin nào được gửi sang nhóm hay người khác."
            if len(answer) > 3500:
                answer = (
                    answer[:3400].rsplit(" ", 1)[0]
                    + "\n[Câu trả lời đã rút gọn. Bạn hỏi tiếp phần cần làm rõ nhé.]"
                )
            if report_refs:
                receipts = "\n".join(
                    f"• {r['project_title']} · {r['label']} · phiên bản {r['revision']}"
                    for r in report_refs[-4:]
                )
                answer = (
                    answer[:2400]
                    + "\nBản lưu riêng trên Web → CNB Assistant → chọn dự án → Báo cáo:\n"
                    + receipts[:700]
                )
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text(
                    "SELECT id FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent AND id=:id FOR UPDATE"
                ),
                {**self.scope, "id": row["event_id"]},
            )
            current = await self.access.active(row["conversation_id"], row["sender_id"], conn=conn, lock=True)
            if not self.valid(row, current):
                await self.cancel(conn, row["event_id"])
                return {"status": "canceled"}
            if research_command:
                if research_proposal and research_proposal.get("proposal"):
                    try:
                        async with conn.begin_nested():
                            draft = await PublicResearch(self.plugin).draft_on(
                                conn, actor, row, current, research_proposal["proposal"]
                            )
                        answer = f"Đã lưu nháp nghiên cứu; chưa truy cập Web hoặc gửi câu tìm ra ngoài. Mở Web → Nghiên cứu Web → chọn dự án «{draft['project_title']}», mở nháp từ chat riêng, kiểm tra/chỉnh câu tìm rồi xác nhận nội dung công khai để tra cứu."
                    except CnbError as err:
                        answer = (
                            str(err)
                            + " Chưa tạo nháp hoặc truy cập Web. Kiểm tra Nghiên cứu Web trên giao diện quản lý."
                        )
            elif question_command:
                try:
                    async with conn.begin_nested():
                        draft = await QuestionDrafts(self.plugin).prepare_on(conn, actor, row, current)
                    answer = draft.get("clarify") or draft["text"]
                    publication_draft_id = draft.get("id")
                except CnbError as err:
                    answer = str(err) + " Mình chưa tạo hoặc gửi câu hỏi. Kiểm tra Hỏi & theo dõi trên Web."
            elif digest_command and digest_proposal and digest_proposal.get("proposal"):
                proposal = digest_proposal["proposal"]
                try:
                    async with conn.begin_nested():
                        made = await Digests(self.plugin).save_on(
                            conn,
                            actor,
                            {
                                "title": "Lịch từ chat riêng · " + row["body"][:90].strip(),
                                **proposal,
                                "route": "zalo",
                                "identity_id": current["identity_id"],
                                "quiet_enabled": True,
                                "quiet_start": "22:00",
                                "quiet_end": "07:00",
                                "request_key": "dm-digest-" + row["event_id"],
                            },
                            origin={
                                "origin_event_id": row["event_id"],
                                "origin_access_revision": current["revision"],
                                "origin_retain_until": row["received_at"]
                                + timedelta(days=current["retention_days"]),
                                "origin_content_hash": hashlib.sha256(row["body"].encode()).hexdigest(),
                            },
                        )
                    digest_schedule_id = made.get("id")
                    answer = (
                        "Đã lưu lịch báo cáo ở trạng thái tắt, nhận qua chính chat Zalo này và lưu Web; chưa bắt đầu gửi. "
                        "Mở Web → Lịch báo cáo, chọn Xem trước & bật để kiểm tra ba lần chạy kế tiếp, dự án, kỳ và thời hạn của tin gốc rồi bật lịch."
                    )
                except CnbError as err:
                    answer = str(err) + " Mình chưa tạo lịch. Mở Web → Lịch báo cáo để kiểm tra và tạo lại."
            elif announce and publication_request(row["body"]) and Publications(self.plugin).enabled():
                draft = await Publications(self.plugin).draft_from_dm_on(conn, actor, row, current)
                answer = draft.get("clarify") or draft["text"]
                publication_draft_id = draft.get("id")
            try:
                await ProjectBriefs(self.plugin).verify(actor, project_refs, conn=conn, lock=True)
                await ReportService(self.plugin).verify_refs(actor, report_refs, conn=conn, lock=True)
            except CnbError:
                await self.cancel(conn, row["event_id"], "project_changed")
                return {"status": "canceled"}
            if command and not announce:
                result = await OwnerCommands(self.plugin).prepare(row, conn)
                answer = result["text"]
                if answer.startswith("Đã lưu việc"):
                    answer += (
                        "\nViệc được lưu ở Cá nhân · chủ workspace; bạn chọn dự án khác trên Web nếu cần."
                    )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_owner_dm_reply SET prepared_text=:answer,citations=CAST(:citations AS jsonb),project_refs=CAST(:refs AS jsonb),report_refs=CAST(:reports AS jsonb),publication_draft_id=:publication,digest_schedule_id=:digest_schedule,research_command=:research_command,scope_checked=true
              WHERE tenant_id=:tenant AND agent=:agent AND event_id=:event AND status='pending' AND prepared_text IS NULL"""),
                {
                    **self.scope,
                    "event": row["event_id"],
                    "answer": answer or "Mình chưa có câu trả lời. Bạn hỏi lại cụ thể hơn nhé.",
                    "citations": json.dumps(citations, ensure_ascii=False),
                    "refs": json.dumps(project_refs),
                    "reports": json.dumps(report_refs, ensure_ascii=False),
                    "publication": publication_draft_id,
                    "digest_schedule": digest_schedule_id,
                    "research_command": bool(research_command),
                },
            )
        return {"status": "prepared", "event_id": row["event_id"]}

    async def deliver(self, event, *, send=None):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.load(event)
            if not row or row["prepared_text"] is None:
                return {"status": "idle"}
            if not row["scope_checked"]:
                await self.cancel(conn, event, "scope_unverified")
                return {"status": "canceled"}
            policy = await self.access.active(row["conversation_id"], row["sender_id"], conn=conn, lock=True)
            if not self.valid(row, policy):
                await self.cancel(conn, event)
                return {"status": "canceled"}
            try:
                await ProjectBriefs(self.plugin).verify(
                    ActorContext(policy["owner_subject"], "owner"), row["project_refs"], conn=conn, lock=True
                )
                await ReportService(self.plugin).verify_refs(
                    ActorContext(policy["owner_subject"], "owner"), row["report_refs"], conn=conn, lock=True
                )
            except CnbError:
                await self.cancel(conn, event, "project_changed")
                return {"status": "canceled"}
            for citation in row["citations"]:
                source = (
                    await conn.execute(
                        text("""SELECT s.content_hash FROM agent_rt.cnb_source s JOIN agent_rt.cnb_project p
                  ON (p.tenant_id,p.agent,p.id)=(s.tenant_id,s.agent,s.project_id) WHERE s.tenant_id=:tenant AND s.agent=:agent
                  AND s.id=:id AND s.project_id=:project AND p.status='active' FOR SHARE OF s,p"""),
                        {**self.scope, "id": citation["source_id"], "project": citation["project_id"]},
                    )
                ).scalar_one_or_none()
                if source != citation["source_hash"]:
                    await self.cancel(conn, event, "source_changed")
                    return {"status": "canceled"}
            locked = (
                await conn.execute(
                    text(
                        "SELECT event_id FROM agent_rt.cnb_owner_dm_reply WHERE tenant_id=:tenant AND agent=:agent AND event_id=:event AND status='pending' FOR UPDATE SKIP LOCKED"
                    ),
                    {**self.scope, "event": event},
                )
            ).first()
            if not locked:
                return {"status": "idle"}
            row = await self.load(event)
            if not row or row["prepared_text"] is None:
                return {"status": "idle"}
            body = {
                "delivery_id": "cnb-"
                + hashlib.sha256(
                    f"{self.plugin.tenant}:{self.plugin.agent}:owner-dm:{event}".encode()
                ).hexdigest(),
                "thread_id": policy["thread_id"],
                "text": row["prepared_text"],
            }
            try:
                result = (
                    await send(body)
                    if send
                    else await ConnectorAdmin(self.plugin.ctx).call(
                        actor=ActorContext(policy["owner_subject"], "owner"),
                        method="POST",
                        path="/accounts/" + policy["channel"].removeprefix("zalo-") + "/owner-dm-reply",
                        body=body,
                    )
                )
                status = "provider_sent" if result.get("status") == "provider_sent" else "unknown"
            except Exception:
                status = "unknown"
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_owner_dm_reply SET status=:status,finished_at=now() WHERE tenant_id=:tenant AND agent=:agent AND event_id=:event"
                ),
                {**self.scope, "event": event, "status": status},
            )
            return {"status": status}

    async def tick(self, *, model=None, send=None):
        async with self.plugin.db.engine.connect() as guard:
            params = {"key": f"{self.plugin.tenant}:{self.plugin.agent}:owner-dm-worker"}
            locked = (
                await guard.execute(text("SELECT pg_try_advisory_lock(hashtext(:key))"), params)
            ).scalar()
            if not locked:
                return {"status": "busy"}
            try:
                await self.prune()
                prepared = await self.prepare_one(model=model)
                return (
                    await self.deliver(prepared["event_id"], send=send)
                    if "event_id" in prepared
                    else prepared
                )
            finally:
                await guard.execute(text("SELECT pg_advisory_unlock(hashtext(:key))"), params)

    async def run(self):
        try:
            while True:
                await self.tick()
                await asyncio.sleep(3)
        except asyncio.CancelledError:
            raise
        except Exception:
            raise RuntimeError("CNB private owner reply worker stopped; inspect owner DM settings.") from None
