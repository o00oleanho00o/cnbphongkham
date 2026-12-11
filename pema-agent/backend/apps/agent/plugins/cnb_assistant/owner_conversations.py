"""Persistent owner/project-scoped Web chat; no customer or generic legacy history."""

from __future__ import annotations

import json
import uuid

from sqlalchemy import text

from .chat import OwnerChat
from .domain import CnbError
from .report_intents import report_request
from .reports import ReportService


class OwnerConversations:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def sessions(self, actor, project):
        actor.require_owner()
        return {
            "sessions": await self.plugin._all(
                """SELECT id,title,created_at,updated_at FROM agent_rt.cnb_chat_session
          WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND owner_subject=:owner
          ORDER BY updated_at DESC,id LIMIT 100""",
                {"project": project, "owner": actor.subject},
            )
        }

    async def create(self, actor, project):
        actor.require_owner()
        projects = await self.plugin.projects(actor)
        if not any(p["id"] == project and p["status"] == "active" for p in projects):
            raise CnbError(404, "Dự án không còn hoạt động.")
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
        actor.require_owner()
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
        turns = await self.plugin._all(
            """SELECT * FROM (SELECT id,question,answer,status,created_at,citations,report_refs FROM agent_rt.cnb_chat_turn
          WHERE tenant_id=:tenant AND agent=:agent AND session_id=:id ORDER BY created_at DESC,id DESC LIMIT 200) recent ORDER BY created_at,id""",
            {"id": sid},
        )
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
                    "SELECT id,answer,status,question,citations,report_refs FROM agent_rt.cnb_chat_turn WHERE tenant_id=:tenant AND agent=:agent AND session_id=:id AND request_id=:request",
                    {"id": sid, "request": request_id},
                )
                if prior:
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
            await ReportService(self.plugin).verify_refs(
                actor, result.get("report_refs", []), conn=conn, lock=True
            )
            saved = await conn.execute(
                text("""UPDATE agent_rt.cnb_chat_turn SET answer=:answer,
              citations=CAST(:citations AS jsonb),report_refs=CAST(:reports AS jsonb),status='completed'
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND status='running'"""),
                {
                    **self.scope,
                    "id": tid,
                    "answer": result["text"],
                    "citations": json.dumps(result.get("citations", [])),
                    "reports": json.dumps(result.get("report_refs", [])),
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
