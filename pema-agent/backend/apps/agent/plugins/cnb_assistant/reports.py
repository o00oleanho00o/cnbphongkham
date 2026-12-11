"""Private deterministic reports over canonical work. Generation never implies delivery."""

from __future__ import annotations

import re
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from .domain import ActorContext, CnbError

if TYPE_CHECKING:
    from .plugin import CnbPlugin


class ReportService:
    def __init__(self, plugin: CnbPlugin) -> None:
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def generate(self, actor: ActorContext, project_id: str, period: str) -> dict[str, Any]:
        actor.require_owner()
        if not re.fullmatch(r"[A-Za-z0-9:._-]{1,80}", period):
            raise CnbError(422, "Kỳ báo cáo không hợp lệ.")
        async with self.plugin.db.engine.begin() as conn:
            params = {**self.scope, "project": project_id, "period": period, "id": uuid.uuid4().hex}
            # Also used by invalidation triggers: concurrent changes cannot leave a stale report valid.
            project = (
                (
                    await conn.execute(
                        text("""SELECT title FROM agent_rt.cnb_project
                WHERE tenant_id=:tenant AND agent=:agent AND id=:project AND status='active' FOR UPDATE"""),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if project is None:
                raise CnbError(404, "Không tìm thấy project active.")
            existing = (
                (
                    await conn.execute(
                        text("""SELECT id,status FROM agent_rt.cnb_report
                WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND period=:period"""),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if existing and existing["status"] == "private":
                return {
                    "id": existing["id"],
                    "status": "private",
                    "duplicate": True,
                    "delivery": "not_requested",
                }
            tasks = (
                (
                    await conn.execute(
                        text("""SELECT id,title,state,due_at FROM agent_rt.cnb_task
                WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project
                AND state NOT IN ('completed','canceled') ORDER BY due_at NULLS LAST,created_at,id LIMIT 100"""),
                        params,
                    )
                )
                .mappings()
                .all()
            )
            task_count = (
                await conn.execute(
                    text("""SELECT count(*) FROM agent_rt.cnb_task
                WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project
                AND state NOT IN ('completed','canceled')"""),
                    params,
                )
            ).scalar_one()
            requests = (
                await conn.execute(
                    text("""SELECT count(*) FROM agent_rt.cnb_request
                WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND state IN ('new','assessing','deferred')"""),
                    params,
                )
            ).scalar_one()
            body = f"Báo cáo riêng · {project['title']}\nKỳ: {period}\nRequest cần xem: {requests}\nViệc chưa xác nhận xong: {task_count}\n"
            for task in tasks:
                due = task["due_at"].isoformat() if task["due_at"] else "chưa đặt hạn"
                body += f"- [{task['state']}] {task['title']} · {due} (task:{task['id']})\n"
            if task_count > len(tasks):
                body += f"Hiển thị {len(tasks)}/{task_count} việc. Xem Công việc để đọc toàn bộ.\n"
            commitments = (
                (
                    await conn.execute(
                        text("""SELECT id,quote,source_id,source_line,status,due_at,
                count(*) OVER() total FROM agent_rt.cnb_commitment WHERE tenant_id=:tenant AND agent=:agent
                AND project_id=:project AND status IN ('recorded','active','missed')
                ORDER BY due_at NULLS LAST,created_at,id LIMIT 50"""),
                        params,
                    )
                )
                .mappings()
                .all()
            )
            total_commitments = commitments[0]["total"] if commitments else 0
            body += f"Cam kết có bằng chứng chưa đóng: {total_commitments}\n"
            for commitment in commitments:
                due = commitment["due_at"].isoformat() if commitment["due_at"] else "chưa rõ hạn"
                body += f"- [{commitment['status']}] {commitment['quote']} · {due} (source:{commitment['source_id']} line:{commitment['source_line']}, commitment:{commitment['id']})\n"
            if total_commitments > len(commitments):
                body += f"Hiển thị {len(commitments)}/{total_commitments} cam kết. Xem Công việc để đọc toàn bộ.\n"
            params["body"] = body
            if existing:
                params["id"] = existing["id"]
                await conn.execute(
                    text("""UPDATE agent_rt.cnb_report SET body=:body,status='private',
                    revision=revision+1,generated_at=now() WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                    params,
                )
            else:
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_report(tenant_id,agent,id,project_id,period,body)
                    VALUES (:tenant,:agent,:id,:project,:period,:body)"""),
                    params,
                )
            await self.plugin._audit(conn, actor, "report.generated", "report", params["id"])
        return {"id": params["id"], "status": "private", "duplicate": False, "delivery": "not_requested"}

    async def list(self, actor: ActorContext, project_id: str, page: int = 0) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT id,period,status,revision,generated_at FROM agent_rt.cnb_report
            WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project
            ORDER BY generated_at DESC,id LIMIT 51 OFFSET :offset""",
            {"project": project_id, "offset": max(0, page) * 50},
        )
        return {"reports": rows[:50], "has_more": len(rows) > 50, "page": max(0, page)}

    async def read(self, actor: ActorContext, project_id: str, report_id: str) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT r.id,r.period,r.body,r.status,r.revision,r.generated_at FROM agent_rt.cnb_report r
            JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(r.tenant_id,r.agent,r.project_id)
            WHERE r.tenant_id=:tenant AND r.agent=:agent AND r.project_id=:project AND r.id=:id
            AND r.status='private' AND p.status='active'""",
            {"project": project_id, "id": report_id},
        )
        if not rows:
            raise CnbError(404, "Báo cáo không còn hợp lệ hoặc ngoài scope này.")
        return {**rows[0], "delivery": "not_requested"}
