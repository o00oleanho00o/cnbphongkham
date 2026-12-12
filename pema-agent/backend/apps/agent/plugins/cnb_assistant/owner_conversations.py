"""Persistent owner/project-scoped Web chat; no customer or generic legacy history."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from .chat import OwnerChat
from .documents import DocumentService
from .domain import CnbError
from .project_briefs import ProjectBriefs
from .report_intents import report_request
from .reports import ReportService


class OwnerConversations:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def project_on(self, actor, project, *, conn=None, lock=False):
        if conn is None:
            async with self.plugin.db.engine.connect() as opened:
                return await self.project_on(actor, project, conn=opened, lock=lock)
        await ProjectBriefs(self.plugin).verify(actor, [], conn=conn)
        row = (
            (
                await conn.execute(
                    text(
                        "SELECT id,revision,retention_days FROM agent_rt.cnb_project WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND status='active' AND retention_days IS NOT NULL"
                        + (" FOR SHARE" if lock else "")
                    ),
                    {**self.scope, "id": project},
                )
            )
            .mappings()
            .first()
        )
        if not row:
            raise CnbError(404, "Dự án không còn hoạt động hoặc chưa đặt thời hạn lưu cho chat riêng.")
        return row

    async def validate_turn(self, actor, project, row):
        actor.require_owner()
        row = dict(row)
        if row["status"] == "redacted":
            row.update(question="", answer="", citations=[], report_refs=[], project_refs=[])
            return row
        try:
            if row["created_at"] + timedelta(days=project["retention_days"]) <= datetime.now(UTC):
                raise CnbError(410, "Lượt chat hết thời hạn lưu.")
            if row["status"] == "completed":
                if any(ref["project_id"] != project["id"] for ref in row.get("project_refs", [])):
                    raise CnbError(409, "Nguồn chat khác phạm vi dự án.")
                await ProjectBriefs(self.plugin).verify(actor, row.get("project_refs", []))
                await DocumentService(self.plugin).verify_citations(
                    actor, project["id"], row.get("citations", [])
                )
                await ReportService(self.plugin).verify_refs(actor, row.get("report_refs", []))
        except CnbError:
            async with self.plugin.db.engine.begin() as conn:
                await conn.execute(
                    text("""UPDATE agent_rt.cnb_chat_turn SET question='',answer='',citations='[]',report_refs='[]',project_refs='[]',status='redacted'
                  WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                    {**self.scope, "id": row["id"]},
                )
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_chat_session SET title='Cuộc trò chuyện đã ẩn' WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND owner_subject=:owner"
                    ),
                    {**self.scope, "id": row["session_id"], "owner": actor.subject},
                )
            row.update(
                question="", answer="", citations=[], report_refs=[], project_refs=[], status="redacted"
            )
        return row

    async def sessions(self, actor, project):
        p = await self.project_on(actor, project)
        rows = await self.plugin._all(
            """SELECT s.id,s.title,s.created_at,s.updated_at,t.id turn_id,t.session_id,t.question,t.status,
          t.created_at turn_at,t.citations,t.project_refs,t.report_refs FROM agent_rt.cnb_chat_session s
          LEFT JOIN LATERAL (SELECT * FROM agent_rt.cnb_chat_turn WHERE tenant_id=s.tenant_id AND agent=s.agent AND session_id=s.id ORDER BY created_at,id LIMIT 1) t ON true
          WHERE s.tenant_id=:tenant AND s.agent=:agent AND s.project_id=:project AND s.owner_subject=:owner
          ORDER BY s.updated_at DESC,s.id LIMIT 100""",
            {"project": project, "owner": actor.subject},
        )
        result = []
        for row in rows:
            title = row["title"]
            if row["turn_id"]:
                turn = await self.validate_turn(
                    actor, p, {**row, "id": row["turn_id"], "created_at": row["turn_at"]}
                )
                if turn["status"] == "redacted":
                    title = "Cuộc trò chuyện đã ẩn"
            result.append({k: row[k] for k in ("id", "created_at", "updated_at")} | {"title": title})
        return {"sessions": result}

    async def create(self, actor, project):
        await self.project_on(actor, project)
        sid = uuid.uuid4().hex
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text(
                    "INSERT INTO agent_rt.cnb_chat_session(tenant_id,agent,id,project_id,owner_subject) VALUES(:tenant,:agent,:id,:project,:owner)"
                ),
                {**self.scope, "id": sid, "project": project, "owner": actor.subject},
            )
        return {"id": sid}

    async def _session(self, actor, project, sid):
        await self.project_on(actor, project)
        rows = await self.plugin._all(
            """SELECT id,title FROM agent_rt.cnb_chat_session WHERE tenant_id=:tenant AND agent=:agent
          AND id=:id AND project_id=:project AND owner_subject=:owner""",
            {"id": sid, "project": project, "owner": actor.subject},
        )
        if not rows:
            raise CnbError(404, "Không tìm thấy cuộc trò chuyện trong dự án này.")
        return rows[0]

    async def turns(self, actor, project, sid):
        session = await self._session(actor, project, sid)
        p = await self.project_on(actor, project)
        turns = await self.plugin._all(
            """SELECT * FROM (SELECT id,session_id,question,answer,status,created_at,citations,report_refs,project_refs FROM agent_rt.cnb_chat_turn
          WHERE tenant_id=:tenant AND agent=:agent AND session_id=:id ORDER BY created_at DESC,id DESC LIMIT 200) recent ORDER BY created_at,id""",
            {"id": sid},
        )
        turns = [await self.validate_turn(actor, p, row) for row in turns]
        if any(row["status"] == "redacted" for row in turns):
            session = {**session, "title": "Cuộc trò chuyện đã ẩn"}
        return {"session": session, "turns": turns}

    async def ask(self, actor, project, sid, message, request_id, *, allow_actions=False, model=None):
        await self._session(actor, project, sid)
        # Session-level DB lock avoids two concurrent model turns and duplicate writes.
        async with self.plugin.db.engine.connect() as guard:
            locked = (
                await guard.execute(
                    text("SELECT pg_try_advisory_lock(hashtext(:key))"),
                    {"key": f"{self.plugin.tenant}:{sid}"},
                )
            ).scalar()
            if not locked:
                raise CnbError(409, "Chat đang xử lý câu trước. Vui lòng chờ.")
            try:
                prior = await self.plugin._all(
                    "SELECT * FROM agent_rt.cnb_chat_turn WHERE tenant_id=:tenant AND agent=:agent AND session_id=:id AND request_id=:request",
                    {"id": sid, "request": request_id},
                )
                if prior:
                    prior = [await self.validate_turn(actor, await self.project_on(actor, project), prior[0])]
                    if prior[0]["status"] == "redacted":
                        raise CnbError(
                            409,
                            "Nguồn của lượt trước không còn hợp lệ. Gửi câu hỏi mới để dùng dữ liệu hiện tại.",
                        )
                    if prior[0]["question"] != message:
                        raise CnbError(409, "Mã yêu cầu đã dùng cho nội dung khác.")
                    if prior[0]["status"] == "completed":
                        await ReportService(self.plugin).verify_refs(actor, prior[0]["report_refs"])
                        return {
                            "text": prior[0]["answer"],
                            "citations": prior[0]["citations"],
                            "report_refs": prior[0]["report_refs"],
                            "duplicate": True,
                        }
                    raise CnbError(
                        409, "Yêu cầu trước chưa hoàn tất. Kiểm tra lịch sử và gửi lại bằng lượt mới."
                    )
                history = (await self.turns(actor, project, sid))["turns"][-8:]
                eligible_history = []
                inherited_reports = []
                inherited_citations = []
                inherited_projects = []
                for item in history:
                    if item["status"] != "completed" or (report_request(message) and item["report_refs"]):
                        continue
                    try:
                        await ReportService(self.plugin).verify_refs(actor, item["report_refs"])
                    except CnbError:
                        continue
                    eligible_history.append(item)
                    inherited_reports.extend(
                        ref for ref in item["report_refs"] if ref not in inherited_reports
                    )
                    inherited_citations.extend(c for c in item["citations"] if c not in inherited_citations)
                    inherited_projects.extend(
                        ref for ref in item["project_refs"] if ref not in inherited_projects
                    )
                tid = uuid.uuid4().hex
                async with self.plugin.db.engine.begin() as conn:
                    await conn.execute(
                        text(
                            "INSERT INTO agent_rt.cnb_chat_turn(tenant_id,agent,id,session_id,request_id,question,status) VALUES(:tenant,:agent,:id,:session,:request,:question,'running')"
                        ),
                        {**self.scope, "id": tid, "session": sid, "request": request_id, "question": message},
                    )
                try:
                    result = await OwnerChat(self.plugin).chat(
                        actor,
                        project,
                        message,
                        allow_actions=allow_actions,
                        model=model,
                        history=[
                            {"question": t["question"], "answer": t["answer"]} for t in eligible_history
                        ],
                    )
                    result["report_refs"] = inherited_reports + [
                        r for r in result.get("report_refs", []) if r not in inherited_reports
                    ]
                    result["citations"] = inherited_citations + [
                        c for c in result.get("citations", []) if c not in inherited_citations
                    ]
                    result["project_refs"] = inherited_projects + [
                        r for r in result.get("project_refs", []) if r not in inherited_projects
                    ]
                    await self._save(actor, sid, tid, message, result)
                except BaseException:
                    async with self.plugin.db.engine.begin() as conn:
                        await conn.execute(
                            text(
                                "UPDATE agent_rt.cnb_chat_turn SET status='failed' WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND status='running'"
                            ),
                            {**self.scope, "id": tid},
                        )
                    raise
                return {
                    **result,
                    "session_id": sid,
                    "turn_id": tid,
                    "history_mode": "persisted_owner_project",
                }
            finally:
                await guard.execute(
                    text("SELECT pg_advisory_unlock(hashtext(:key))"), {"key": f"{self.plugin.tenant}:{sid}"}
                )

    async def _save(self, actor, sid, tid, message, result):
        async with self.plugin.db.engine.begin() as conn:
            pid = (
                await conn.execute(
                    text(
                        "SELECT project_id FROM agent_rt.cnb_chat_session WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND owner_subject=:owner"
                    ),
                    {**self.scope, "id": sid, "owner": actor.subject},
                )
            ).scalar_one()
            # Origin/access rows precede project/report locks in deletion and send paths.
            await ReportService(self.plugin).verify_refs(
                actor, result.get("report_refs", []), conn=conn, lock=True
            )
            p = await self.project_on(actor, pid, conn=conn, lock=True)
            refs = result.get("project_refs", [])
            anchor = {"project_id": pid, "revision": p["revision"]}
            if anchor not in refs:
                refs = [*refs, anchor]
            if any(ref["project_id"] != pid for ref in refs):
                raise CnbError(409, "Nguồn câu trả lời không thuộc cuộc trò chuyện này.")
            await ProjectBriefs(self.plugin).verify(actor, refs, conn=conn, lock=True)
            await DocumentService(self.plugin).verify_citations(
                actor, pid, result.get("citations", []), conn=conn
            )
            result["project_refs"] = refs
            saved = await conn.execute(
                text("""UPDATE agent_rt.cnb_chat_turn SET answer=:answer,
              citations=CAST(:citations AS jsonb),report_refs=CAST(:reports AS jsonb),project_refs=CAST(:refs AS jsonb),status='completed'
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND status='running'"""),
                {
                    **self.scope,
                    "id": tid,
                    "answer": result["text"],
                    "citations": json.dumps(result.get("citations", [])),
                    "reports": json.dumps(result.get("report_refs", [])),
                    "refs": json.dumps(refs),
                },
            )
            if saved.rowcount != 1:
                raise CnbError(409, "Nguồn đã bị xóa trong lúc chat. Câu trả lời không được lưu.")
            await conn.execute(
                text("""UPDATE agent_rt.cnb_chat_session
              SET title=CASE WHEN title='Cuộc trò chuyện mới' THEN :title ELSE title END,updated_at=now()
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                {**self.scope, "id": sid, "title": message[:80]},
            )
