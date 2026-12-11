"""Owner review controls. Stakeholder claims can only move work to reported_done."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from .domain import ActorContext, CnbError, transition_task
from .memory import MemoryService, evidence_line

if TYPE_CHECKING:
    from .plugin import CnbPlugin


class WorkService:
    def __init__(self, plugin: CnbPlugin) -> None:
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def create_task(self, actor, project_id, values):
        actor.require_owner()
        async with self.plugin.db.engine.begin() as conn:
            return await self.create_task_on(conn, actor, project_id, values)

    async def create_task_on(self, conn, actor, project_id, values):
        actor.require_owner()
        if not values["title"].strip():
            raise CnbError(422, "Tên task không được để trống.")
        if values.get("due_at") is not None and values["due_at"].tzinfo is None:
            raise CnbError(422, "Hạn task cần timezone; chưa rõ thì để trống.")
        source_id = values.get("source_id")
        quote = values.get("quote", "")
        line = values.get("line")
        if source_id:
            source = await MemoryService(self.plugin).source(actor, project_id, source_id)
            evidence_line(source["body"], line or 0, quote)
        task_id = uuid.uuid4().hex
        event_id = values.get("command_event_id")
        if event_id:
            verified = (
                await conn.execute(
                    text("""SELECT e.id FROM agent_rt.cnb_event e JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
            JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
            JOIN agent_rt.cnb_identity i ON i.tenant_id=e.tenant_id AND i.agent=e.agent AND i.account=substr(c.channel,6) AND i.provider='zalo' AND i.external_id=e.sender_id
            JOIN agent_rt.cnb_workspace_owner o ON (o.tenant_id,o.agent,o.person_id)=(i.tenant_id,i.agent,i.person_id)
            WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.id=:event AND e.project_id=:project
            AND e.origin='inbound' AND c.channel LIKE 'zalo-%' AND c.listen
            AND ((c.is_group AND c.respond) OR (NOT c.is_group AND c.thread_id=e.sender_id AND EXISTS
              (SELECT 1 FROM agent_rt.cnb_owner_dm a WHERE (a.tenant_id,a.agent,a.conversation_id)=(c.tenant_id,c.agent,c.id)
              AND a.enabled AND a.expires_at>now() AND a.identity_id=i.id AND a.owner_subject=:owner)))
            AND p.status='active' AND p.retention_days IS NOT NULL
            AND i.is_owner AND i.confirmed_by=:owner
            FOR SHARE OF e,c,p,i,o"""),
                    {**self.scope, "event": event_id, "project": project_id, "owner": actor.subject},
                )
            ).first()
            if not verified:
                raise CnbError(403, "Lệnh không đến từ UID chủ đã xác minh trong scope này.")
        inserted = await conn.execute(
            text("""INSERT INTO agent_rt.cnb_task
          (tenant_id,agent,id,project_id,title,kind,assignee_id,due_at,source_id,source_line,evidence_quote,command_event_id)
          VALUES (:tenant,:agent,:id,:project,:title,:kind,:assignee,:due,:source,:line,:quote,:event)
          ON CONFLICT(tenant_id,agent,command_event_id) DO NOTHING RETURNING id"""),
            {
                **self.scope,
                "id": task_id,
                "project": project_id,
                "title": values["title"].strip(),
                "kind": values.get("kind", "owner"),
                "assignee": values.get("assignee_id"),
                "due": values.get("due_at"),
                "source": source_id,
                "line": line,
                "quote": quote,
                "event": event_id,
            },
        )
        if inserted.scalar_one_or_none() is None:
            existing = (
                (
                    await conn.execute(
                        text(
                            "SELECT id,revision,state FROM agent_rt.cnb_task WHERE tenant_id=:tenant AND agent=:agent AND command_event_id=:event"
                        ),
                        {**self.scope, "event": event_id},
                    )
                )
                .mappings()
                .one()
            )
            return {
                **dict(existing),
                "duplicate": True,
                "assignment_message_sent": False,
            }
        await self.plugin._audit(conn, actor, "task.created", "task", task_id)
        return {"id": task_id, "revision": 1, "state": "open", "assignment_message_sent": False}

    async def change_task(
        self, actor: ActorContext, project_id: str, task_id: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        actor.require_owner()
        params = {**self.scope, "id": task_id, "project": project_id}
        async with self.plugin.db.engine.begin() as conn:
            current = (
                (
                    await conn.execute(
                        text("""SELECT state,revision FROM agent_rt.cnb_task
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id FOR UPDATE"""),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if current is None:
                raise CnbError(404, "Không tìm thấy task trong scope này.")
            if current["revision"] != values["revision"]:
                raise CnbError(409, "Task đã được sửa, hãy tải lại.")
            transition_task(current["state"], values["state"], actor, values["reason"])
            revision = current["revision"] + 1
            params.update(
                {
                    "state": values["state"],
                    "revision": revision,
                    "before": current["state"],
                    "reason": values["reason"],
                    "by": actor.subject,
                    "change": uuid.uuid4().hex,
                }
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_task SET state=:state,revision=:revision
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id"""),
                params,
            )
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_task_change
              (tenant_id,agent,id,project_id,task_id,revision,from_state,to_state,actor,reason)
              VALUES (:tenant,:agent,:change,:project,:id,:revision,:before,:state,:by,:reason)"""),
                params,
            )
            if values["state"] == "reported_done":
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_inbox
                  (tenant_id,agent,id,project_id,reason,entity_type,entity_id)
                  VALUES (:tenant,:agent,:inbox,:project,'completion_review','task',:id)
                  ON CONFLICT(tenant_id,agent,entity_type,entity_id,reason) DO UPDATE SET state='open',revision=cnb_inbox.revision+1"""),
                    {**params, "inbox": uuid.uuid4().hex},
                )
            elif current["state"] == "reported_done":
                await conn.execute(
                    text("""UPDATE agent_rt.cnb_inbox SET state='resolved',revision=revision+1,resolution=:reason
                  WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND entity_type='task' AND entity_id=:id"""),
                    params,
                )
            await self.plugin._audit(conn, actor, "task.transition", "task", task_id)
        return {"id": task_id, "state": values["state"], "revision": revision}

    async def timeline(self, actor: ActorContext, project_id: str, task_id: str) -> list[dict[str, Any]]:
        actor.require_owner()
        return await self.plugin._all(
            """SELECT revision,from_state,to_state,actor,reason,at FROM agent_rt.cnb_task_change
          WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND task_id=:id ORDER BY revision""",
            {"project": project_id, "id": task_id},
        )
