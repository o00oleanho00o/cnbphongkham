"""Derived lexical document index for private owner reference, never a publication or fact grant."""

from __future__ import annotations

import re
import unicodedata

from sqlalchemy import text

from .domain import CnbError

STOP_WORDS = set(
    "toi ban em anh chi cua la va co cho ve nhung cac mot nay do voi trong tren hay gi nhu nao duoc khong o thi khi se da dang can muon biet du an thong tin hay hay tu the".split()
)


def fold(value: str) -> str:
    return "".join(
        c for c in unicodedata.normalize("NFD", value.lower()) if not unicodedata.combining(c)
    ).replace("đ", "d")


def document_chunks(body: str, *, target: int = 1800, maximum: int = 3600):
    """Keep original line locators, blank lines and speaker timestamps; split long lines without losing text."""
    lines = body.splitlines()
    parts = []
    start = 0
    pending = []
    length = 0

    def flush(end):
        nonlocal pending, length
        quote = "\n".join(pending)
        if quote.strip() and re.search(r"\w", quote):
            parts.append({"line_start": start + 1, "line_end": end, "quote": quote})
        pending = []
        length = 0

    for n, line in enumerate(lines):
        if len(line) > maximum:
            if pending:
                flush(n)
            for offset in range(0, len(line), maximum):
                quote = line[offset : offset + maximum]
                if quote.strip():
                    parts.append({"line_start": n + 1, "line_end": n + 1, "quote": quote})
            continue
        # End chunks at utterance boundaries when possible. No transcript turn is treated as a fact.
        if pending and (
            length + len(line) + 1 > maximum or (length >= target and re.match(r"\s*\[\d{1,2}:\d{2}", line))
        ):
            flush(n)
        if not pending:
            start = n
        pending.append(line)
        length += len(line) + 1
        if length >= target and not line.strip():
            flush(n + 1)
    if pending:
        flush(len(lines))
    return parts


class DocumentService:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def index_on(self, conn, project, source):
        params = {**self.scope, "project": project, "source": source}
        row = (
            (
                await conn.execute(
                    text("""SELECT s.id,s.title,s.body,s.content_hash,s.indexed_hash
          FROM agent_rt.cnb_source s WHERE s.tenant_id=:tenant AND s.agent=:agent
          AND s.project_id=:project AND s.id=:source FOR UPDATE"""),
                    params,
                )
            )
            .mappings()
            .first()
        )
        if not row:
            raise CnbError(404, "Nguồn không tồn tại trong dự án này.")
        if row["indexed_hash"] == row["content_hash"]:
            return
        chunks = document_chunks(row["body"])
        await conn.execute(
            text(
                "DELETE FROM agent_rt.cnb_source_chunk WHERE tenant_id=:tenant AND agent=:agent AND source_id=:source"
            ),
            params,
        )
        if chunks:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_source_chunk
              (tenant_id,agent,project_id,source_id,chunk_no,line_start,line_end,quote,search_text,source_hash)
              VALUES(:tenant,:agent,:project,:source,:number,:line_start,:line_end,:quote,:search,:hash)"""),
                [
                    {
                        **params,
                        **chunk,
                        "number": number,
                        "hash": row["content_hash"],
                        "search": fold(row["title"] + "\n" + chunk["quote"]),
                    }
                    for number, chunk in enumerate(chunks)
                ],
            )
        await conn.execute(
            text("""UPDATE agent_rt.cnb_source SET indexed_hash=content_hash,indexed_at=now(),line_count=:lines
          WHERE tenant_id=:tenant AND agent=:agent AND id=:source"""),
            {**params, "lines": len(row["body"].splitlines())},
        )

    async def ensure_project(self, actor, project):
        actor.require_owner()
        pending = await self.plugin._all(
            """SELECT s.id FROM agent_rt.cnb_source s
          JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(s.tenant_id,s.agent,s.project_id)
          WHERE s.tenant_id=:tenant AND s.agent=:agent AND s.project_id=:project
          AND p.status='active' AND p.retention_days IS NOT NULL
          AND s.created_at+make_interval(days=>p.retention_days)>now()
          AND s.indexed_hash IS DISTINCT FROM s.content_hash ORDER BY s.id LIMIT 5""",
            {"project": project},
        )
        for row in pending:
            async with self.plugin.db.engine.begin() as conn:
                await self.index_on(conn, project, row["id"])

    async def search(self, actor, project, query="", *, limit=6):
        actor.require_owner()
        await self.ensure_project(actor, project)
        terms = list(
            dict.fromkeys(
                t for t in re.findall(r"[a-z0-9]+", fold(query)) if len(t) > 1 and t not in STOP_WORDS
            )
        )[:12]
        params = {"project": project, "limit": max(1, min(8, limit)), "query": " | ".join(terms)}
        select = """SELECT c.source_id,s.title,c.line_start,c.line_end,c.quote,s.content_hash source_hash,
          'reference_unverified' status,'unverified' speaker_status
          FROM agent_rt.cnb_source_chunk c JOIN agent_rt.cnb_source s
          ON (s.tenant_id,s.agent,s.project_id,s.id)=(c.tenant_id,c.agent,c.project_id,c.source_id)
          JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(s.tenant_id,s.agent,s.project_id)
          WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.project_id=:project AND p.status='active'
          AND p.retention_days IS NOT NULL AND s.created_at+make_interval(days=>p.retention_days)>now()
          AND s.visibility='private' AND c.source_hash=s.content_hash"""
        if terms:
            select += " AND to_tsvector('simple',c.search_text) @@ to_tsquery('simple',:query) ORDER BY ts_rank_cd(to_tsvector('simple',c.search_text),to_tsquery('simple',:query)) DESC,s.created_at,c.chunk_no LIMIT :limit"
        else:
            # A general overview covers the beginning of each document before returning further chunks.
            select += " ORDER BY c.chunk_no,s.created_at LIMIT :limit"
        return {
            "passages": await self.plugin._all(select, params),
            "query": query[:200],
            "use": "owner_private_reference",
        }

    async def read(self, actor, project, source, *, line=1, lines=35):
        actor.require_owner()
        from .memory import MemoryService

        row = await MemoryService(self.plugin).source(actor, project, source)
        await self.verify_citations(
            actor, project, [{"source_id": source, "source_hash": row["content_hash"]}]
        )
        content = row["body"].splitlines()
        if line < 1 or line > len(content):
            raise CnbError(422, "Dòng không tồn tại trong tài liệu.")
        end = min(len(content), line + max(1, min(lines, 60)) - 1)
        quote = "\n".join(content[line - 1 : end])
        # Explicitly report a partial excerpt rather than claiming to have read an entire long document.
        return {
            "source_id": source,
            "title": row["title"],
            "line_start": line,
            "line_end": end,
            "quote": quote[:8000],
            "truncated": len(quote) > 8000,
            "source_hash": row["content_hash"],
            "status": "reference_unverified",
            "speaker_status": "unverified",
            "total_lines": len(content),
        }

    async def verify_citations(self, actor, project, citations, *, conn=None, lock=False):
        actor.require_owner()
        if len(citations) > 512 or any(c.get("project_id", project) != project for c in citations):
            raise CnbError(409, "Nguồn trích dẫn không thuộc phạm vi hoặc vượt giới hạn của lượt trao đổi.")
        if not citations:
            return
        if conn is None:
            async with self.plugin.db.engine.connect() as opened:
                return await self.verify_citations(actor, project, citations, conn=opened, lock=lock)
        rows = (
            (
                await conn.execute(
                    text(
                        """SELECT s.id,s.content_hash FROM agent_rt.cnb_source s
          JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(s.tenant_id,s.agent,s.project_id)
          WHERE s.tenant_id=:tenant AND s.agent=:agent AND s.project_id=:project AND s.id=ANY(CAST(:ids AS text[]))
          AND p.status='active' AND p.retention_days IS NOT NULL
          AND s.created_at+make_interval(days=>p.retention_days)>now() ORDER BY s.id"""
                        + (" FOR SHARE OF s,p" if lock else "")
                    ),
                    {
                        "tenant": self.plugin.tenant,
                        "agent": self.plugin.agent,
                        "project": project,
                        "ids": list({c["source_id"] for c in citations}),
                    },
                )
            )
            .mappings()
            .all()
        )
        hashes = {row["id"]: row["content_hash"] for row in rows}
        for citation in citations:
            if hashes.get(citation["source_id"]) != citation["source_hash"]:
                raise CnbError(409, "Nguồn đã đổi, bị xóa hoặc hết thời hạn lưu. Hãy hỏi lại.")
