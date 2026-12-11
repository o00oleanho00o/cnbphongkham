"""Owner-only Context Studio and typed memory; source text is always evidence, never policy."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from .documents import DocumentService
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
        await DocumentService(self.plugin).ensure_project(actor, project_id)
        rows = await self.plugin._all(
            """SELECT id,project_id,title,format,content_hash,version,visibility,created_at,revision,
          indexed_at,line_count,length(body) character_count,
          (SELECT count(*) FROM agent_rt.cnb_source_chunk c WHERE (c.tenant_id,c.agent,c.source_id)=(s.tenant_id,s.agent,s.id)) chunk_count
          FROM agent_rt.cnb_source s WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project
          AND (title ILIKE :q OR body ILIKE :q) ORDER BY created_at DESC,id LIMIT 51 OFFSET :offset""",
            {"project": project_id, "q": "%" + q[:200] + "%", "offset": max(0, page) * 50},
        )
        return {"sources": rows[:50], "has_more": len(rows) > 50, "page": max(0, page)}

    async def source(self, actor: ActorContext, project_id: str, source_id: str) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT id,project_id,title,format,body,content_hash,version,created_at,revision,indexed_at,line_count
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
            "total_lines": len(lines),
            "character_count": len("\n".join(lines)),
            "reference_ready": True,
        }

    async def propose_fact(
        self, actor: ActorContext, project_id: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        actor.require_owner()
        source = await self.source(actor, project_id, values["source_id"])
        line = values["line"]
        quote = values["quote"]
        statement = values["statement"].strip()
        end = values.get("line_end") or line
        evidence_line(source["body"], line, quote, end=end)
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
            "end": end,
            "quote": quote,
            "statement": statement,
            "kind": values.get("kind", "claim"),
        }
        async with self.db.engine.begin() as conn:
            inserted = (
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_fact
              (tenant_id,agent,id,project_id,source_id,statement,quote,line,line_end,kind)
              VALUES (:tenant,:agent,:id,:project,:source,:statement,:quote,:line,:end,:kind)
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
        self,
        actor: ActorContext,
        project_id: str,
        *,
        q: str = "",
        status: str = "",
        page: int = 0,
        source_id: str = "",
    ) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT f.id,f.project_id,f.source_id,f.statement,f.quote,f.line,f.line_end,f.kind,f.status,f.revision,
          f.reviewed_by,f.reviewed_at,f.corrected_by_owner,s.title source_title,s.content_hash source_hash
          FROM agent_rt.cnb_fact f JOIN agent_rt.cnb_source s ON (s.tenant_id,s.agent,s.id)=(f.tenant_id,f.agent,f.source_id)
          WHERE f.tenant_id=:tenant AND f.agent=:agent AND f.project_id=:project AND f.statement ILIKE :q
          AND (:status='' OR f.status=:status) AND (:source='' OR f.source_id=:source)
          ORDER BY f.created_at DESC,f.id LIMIT 51 OFFSET :offset""",
            {
                "project": project_id,
                "q": "%" + q[:200] + "%",
                "status": status,
                "source": source_id,
                "offset": max(0, page) * 50,
            },
        )
        return {"facts": rows[:50], "has_more": len(rows) > 50, "page": max(0, page)}

    async def review_fact(self, actor, project_id, fact_id, values):
        actor.require_owner()
        async with self.db.engine.begin() as conn:
            return await self._review_on(conn, actor, project_id, fact_id, values)

    async def review_batch(self, actor, project_id, items, status, reason):
        actor.require_owner()
        if not items or len(items) > 50 or len({i["id"] for i in items}) != len(items):
            raise CnbError(422, "Chọn từ 1 đến 50 ý khác nhau để duyệt.")
        if status not in ("confirmed", "rejected") or not reason.strip():
            raise CnbError(422, "Cần trạng thái và lý do duyệt hợp lệ.")
        async with self.db.engine.begin() as conn:
            rows = (
                (
                    await conn.execute(
                        text("""SELECT id,revision,status FROM agent_rt.cnb_fact
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=ANY(:ids)
              ORDER BY id FOR UPDATE"""),
                        {**self.scope, "project": project_id, "ids": [i["id"] for i in items]},
                    )
                )
                .mappings()
                .all()
            )
            current = {r["id"]: r for r in rows}
            if any(
                i["id"] not in current
                or current[i["id"]]["revision"] != i["revision"]
                or current[i["id"]]["status"] != "proposed"
                for i in items
            ):
                raise CnbError(
                    409, "Có ý đã thay đổi hoặc không còn chờ duyệt. Chưa duyệt ý nào; hãy tải lại."
                )
            reviewed = []
            for item in sorted(items, key=lambda i: i["id"]):
                reviewed.append(
                    await self._review_on(
                        conn,
                        actor,
                        project_id,
                        item["id"],
                        {"revision": item["revision"], "status": status, "reason": reason},
                    )
                )
        return {"reviewed": reviewed, "count": len(reviewed), "sharing_granted": False}

    async def _review_on(self, conn, actor, project_id, fact_id, values):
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


def evidence_line(body: str, line: int, quote: str, *, end: int | None = None) -> None:
    lines = body.splitlines()
    end = end or line
    if (
        not 1 <= line <= end <= len(lines)
        or not quote.strip()
        or quote not in "\n".join(lines[line - 1 : end])
    ):
        raise CnbError(422, "Quote phải có thật tại đoạn nguồn được chọn.")
