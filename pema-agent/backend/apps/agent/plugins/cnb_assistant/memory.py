"""Owner-only Context Studio and typed memory; source text is always evidence, never policy."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from .domain import ActorContext, CnbError

if TYPE_CHECKING:
    from .plugin import CnbPlugin


class MemoryService:
    def __init__(self, plugin: CnbPlugin) -> None:
        self.plugin = plugin
        self.db = plugin.db
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def sources(
        self, actor: ActorContext, project_id: str, *, q: str = "", page: int = 0
    ) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT id,project_id,title,format,content_hash,version,visibility,created_at,revision
          FROM agent_rt.cnb_source WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project
          AND (title ILIKE :q OR body ILIKE :q) ORDER BY created_at DESC,id LIMIT 51 OFFSET :offset""",
            {"project": project_id, "q": "%" + q[:200] + "%", "offset": max(0, page) * 50},
        )
        return {"sources": rows[:50], "has_more": len(rows) > 50, "page": max(0, page)}

    async def source(self, actor: ActorContext, project_id: str, source_id: str) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT id,project_id,title,format,body,content_hash,version,created_at,revision
          FROM agent_rt.cnb_source WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id""",
            {"project": project_id, "id": source_id},
        )
        if not rows:
            raise CnbError(404, "Không tìm thấy nguồn trong scope này.")
        return rows[0]

    async def evidence_preview(
        self, actor: ActorContext, project_id: str, source_id: str, *, page: int = 0
    ) -> dict[str, Any]:
        source = await self.source(actor, project_id, source_id)
        lines = source.pop("body").splitlines()
        start = max(0, page) * 50
        return {
            **source,
            "lines": [
                {"line": number + 1, "quote": line, "speaker_status": "unverified"}
                for number, line in enumerate(lines)
                if start <= number < start + 50
            ],
            "has_more": len(lines) > start + 50,
            "page": max(0, page),
            "analysis": "manual_review",
            "supported_formats": ["text", "txt", "md"],
        }

    async def propose_fact(
        self, actor: ActorContext, project_id: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        actor.require_owner()
        source = await self.source(actor, project_id, values["source_id"])
        line = values["line"]
        quote = values["quote"]
        statement = values["statement"].strip()
        evidence_line(source["body"], line, quote)
        if not statement:
            raise CnbError(422, "Nội dung memory không được trống.")
        fact_id = uuid.uuid4().hex
        inbox_id = uuid.uuid4().hex
        params = {
            **self.scope,
            "id": fact_id,
            "project": project_id,
            "source": source["id"],
            "line": line,
            "quote": quote,
            "statement": statement,
            "kind": values.get("kind", "claim"),
        }
        async with self.db.engine.begin() as conn:
            inserted = (
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_fact
              (tenant_id,agent,id,project_id,source_id,statement,quote,line,kind)
              VALUES (:tenant,:agent,:id,:project,:source,:statement,:quote,:line,:kind)
              ON CONFLICT(tenant_id,agent,source_id,line,kind) DO NOTHING RETURNING id"""),
                    params,
                )
            ).scalar_one_or_none()
            if inserted is None:
                existing = (
                    (
                        await conn.execute(
                            text("""SELECT id,status,revision FROM agent_rt.cnb_fact
                  WHERE tenant_id=:tenant AND agent=:agent AND source_id=:source AND line=:line AND kind=:kind"""),
                            params,
                        )
                    )
                    .mappings()
                    .one()
                )
                return {**dict(existing), "duplicate": True}
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_inbox
              (tenant_id,agent,id,project_id,reason,entity_type,entity_id)
              VALUES (:tenant,:agent,:inbox,:project,'memory_review','fact',:id)"""),
                {**params, "inbox": inbox_id},
            )
            await self.plugin._audit(conn, actor, "fact.proposed", "fact", fact_id)
        return {"id": fact_id, "status": "proposed", "revision": 1, "duplicate": False}

    async def facts(
        self, actor: ActorContext, project_id: str, *, q: str = "", status: str = "", page: int = 0
    ) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT id,project_id,source_id,statement,quote,line,kind,status,revision,
          reviewed_by,reviewed_at,corrected_by_owner FROM agent_rt.cnb_fact
          WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND statement ILIKE :q
          AND (:status='' OR status=:status) ORDER BY created_at DESC,id LIMIT 51 OFFSET :offset""",
            {"project": project_id, "q": "%" + q[:200] + "%", "status": status, "offset": max(0, page) * 50},
        )
        return {"facts": rows[:50], "has_more": len(rows) > 50, "page": max(0, page)}

    async def review_fact(
        self, actor: ActorContext, project_id: str, fact_id: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        actor.require_owner()
        async with self.db.engine.begin() as conn:
            current = (
                (
                    await conn.execute(
                        text("""SELECT source_id,statement,status,revision FROM agent_rt.cnb_fact
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id FOR UPDATE"""),
                        {**self.scope, "project": project_id, "id": fact_id},
                    )
                )
                .mappings()
                .first()
            )
            if current is None:
                raise CnbError(404, "Không tìm thấy memory trong scope này.")
            if current["revision"] != values["revision"]:
                raise CnbError(409, "Memory đã thay đổi. Tải lại trước khi duyệt.")
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_fact_revision
              (tenant_id,agent,fact_id,revision,statement,status,actor,reason)
              VALUES (:tenant,:agent,:id,:revision,:statement,:status,:by,:reason)"""),
                {
                    **self.scope,
                    "id": fact_id,
                    "revision": current["revision"],
                    "statement": current["statement"],
                    "status": current["status"],
                    "by": actor.subject,
                    "reason": values["reason"],
                },
            )
            statement = values.get("statement") or current["statement"]
            await conn.execute(
                text("""UPDATE agent_rt.cnb_fact SET status=:status, statement=:statement,
              reviewed_by=:by,reviewed_at=now(), corrected_by_owner=true,revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id"""),
                {
                    **self.scope,
                    "project": project_id,
                    "id": fact_id,
                    "status": values["status"],
                    "statement": statement,
                    "by": actor.subject,
                },
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_inbox SET state='resolved',resolution=:resolution,revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND entity_type='fact' AND entity_id=:id AND state='open'"""),
                {**self.scope, "project": project_id, "id": fact_id, "resolution": values.get("reason", "")},
            )
            await self.plugin._audit(conn, actor, "fact.reviewed", "fact", fact_id)
        return {"id": fact_id, "revision": values["revision"] + 1, "status": values["status"]}

    async def history(self, actor: ActorContext, project_id: str, fact_id: str) -> list[dict[str, Any]]:
        actor.require_owner()
        return await self.plugin._all(
            """SELECT r.revision,r.statement,r.status,r.actor,r.reason,r.at
          FROM agent_rt.cnb_fact_revision r JOIN agent_rt.cnb_fact f
          ON (f.tenant_id,f.agent,f.id)=(r.tenant_id,r.agent,r.fact_id)
          WHERE f.tenant_id=:tenant AND f.agent=:agent AND f.project_id=:project AND f.id=:id
          ORDER BY r.revision DESC""",
            {"project": project_id, "id": fact_id},
        )

    async def delete_source(
        self, actor: ActorContext, project_id: str, source_id: str, revision: int
    ) -> dict[str, Any]:
        actor.require_owner()
        async with self.db.engine.begin() as conn:
            params = {**self.scope, "project": project_id, "id": source_id, "revision": revision}
            found = (
                await conn.execute(
                    text("""SELECT id FROM agent_rt.cnb_source
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id AND revision=:revision FOR UPDATE"""),
                    params,
                )
            ).first()
            if found is None:
                raise CnbError(409, "Nguồn đã thay đổi hoặc không tồn tại.")
            await conn.execute(
                text("""DELETE FROM agent_rt.cnb_inbox WHERE tenant_id=:tenant AND agent=:agent
              AND project_id=:project AND ((entity_type='fact' AND entity_id IN
              (SELECT id FROM agent_rt.cnb_fact WHERE tenant_id=:tenant AND agent=:agent AND source_id=:id))
              OR (entity_type='task' AND entity_id IN
              (SELECT id FROM agent_rt.cnb_task WHERE tenant_id=:tenant AND agent=:agent AND source_id=:id)))"""),
                params,
            )
            await conn.execute(
                text("""DELETE FROM agent_rt.cnb_source WHERE tenant_id=:tenant AND agent=:agent
              AND project_id=:project AND id=:id"""),
                params,
            )
            await self.plugin._audit(conn, actor, "source.deleted", "source", source_id)
        return {"deleted": source_id}


def evidence_line(body: str, line: int, quote: str) -> None:
    lines = body.splitlines()
    if not 1 <= line <= len(lines) or not quote.strip() or quote not in lines[line - 1]:
        raise CnbError(422, "Quote phải có thật tại dòng nguồn được chọn.")
