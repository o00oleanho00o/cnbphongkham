"""Bounded ingress processing through the host's supervised jobs. No model or delivery capability."""

from __future__ import annotations

import asyncio
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from .domain import ActorContext, CnbError
from .intake import IntakeService

if TYPE_CHECKING:
    from .plugin import CnbPlugin

POLL_SECONDS = 30


class ProcessingService:
    def __init__(self, plugin: CnbPlugin) -> None:
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}
        self.intake = IntakeService(plugin)

    @property
    def configured_enabled(self) -> bool:
        return bool(getattr(self.plugin.ctx, "config", {}).get("background_intake_enabled", False))

    async def _ensure(self, conn: Any) -> None:
        await conn.execute(
            text("""INSERT INTO agent_rt.cnb_processing_state(tenant_id,agent)
            VALUES (:tenant,:agent) ON CONFLICT DO NOTHING"""),
            self.scope,
        )

    async def settings(self, actor: ActorContext) -> dict[str, Any]:
        actor.require_owner()
        async with self.plugin.db.engine.begin() as conn:
            await self._ensure(conn)
            row = (
                (
                    await conn.execute(
                        text("""SELECT paused,revision,heartbeat_at,last_finished_at,
                last_processed,last_failed,last_error_code FROM agent_rt.cnb_processing_state
                WHERE tenant_id=:tenant AND agent=:agent"""),
                        self.scope,
                    )
                )
                .mappings()
                .one()
            )
        return {
            **row,
            "configured_enabled": self.configured_enabled,
            "poll_seconds": POLL_SECONDS,
            "external_sends_enabled": False,
            "classifier": "conservative-marker-intake",
        }

    async def set_paused(self, actor: ActorContext, revision: int, paused: bool) -> dict[str, Any]:
        actor.require_owner()
        async with self.plugin.db.engine.begin() as conn:
            await self._ensure(conn)
            result = await conn.execute(
                text("""UPDATE agent_rt.cnb_processing_state SET paused=:paused,revision=revision+1
                WHERE tenant_id=:tenant AND agent=:agent AND revision=:revision"""),
                {**self.scope, "paused": paused, "revision": revision},
            )
            if result.rowcount != 1:
                raise CnbError(409, "Cấu hình worker đã đổi, hãy tải lại.")
            await self.plugin._audit(
                conn, actor, "processing.paused" if paused else "processing.resumed", "processing", "ingress"
            )
        return {"paused": paused, "revision": revision + 1}

    async def tick(self) -> dict[str, Any]:
        if not self.configured_enabled:
            return {"status": "disabled", "processed": 0}
        async with self.plugin.db.engine.begin() as conn:
            await self._ensure(conn)
            state = (
                (
                    await conn.execute(
                        text("""SELECT paused FROM agent_rt.cnb_processing_state
                WHERE tenant_id=:tenant AND agent=:agent FOR UPDATE SKIP LOCKED"""),
                        self.scope,
                    )
                )
                .mappings()
                .first()
            )
            if state is None:
                return {"status": "busy", "processed": 0}
            if state["paused"]:
                await conn.execute(
                    text("""UPDATE agent_rt.cnb_processing_state SET heartbeat_at=clock_timestamp()
                    WHERE tenant_id=:tenant AND agent=:agent"""),
                    self.scope,
                )
                return {"status": "paused", "processed": 0}
            # Database locks expire with this connection. A crashed process leaves no durable running claim.
            async with asyncio.timeout(12):
                result = await self.intake.run_batch(limit=30, max_seconds=5)
            await conn.execute(
                text("""UPDATE agent_rt.cnb_processing_state SET heartbeat_at=clock_timestamp(),
                last_finished_at=clock_timestamp(),last_processed=:processed,last_failed=:failed,last_error_code=NULL
                WHERE tenant_id=:tenant AND agent=:agent"""),
                {**self.scope, "processed": result["processed"], "failed": result["failed"]},
            )
        return {"status": "finished", **result}

    async def run(self) -> None:
        try:
            while True:
                # Local retention also runs when the public research feature is subsequently disabled.
                from .research import PublicResearch

                await PublicResearch(self.plugin).expire()
                await self.tick()
                await asyncio.sleep(POLL_SECONDS)
        except asyncio.CancelledError:
            raise
        except Exception:
            # Host JobRunner persists str(error) in its status. Never propagate SQL parameters or payloads.
            try:
                async with self.plugin.db.engine.begin() as conn:
                    await self._ensure(conn)
                    await conn.execute(
                        text("""UPDATE agent_rt.cnb_processing_state SET last_error_code='worker_failed'
                        WHERE tenant_id=:tenant AND agent=:agent"""),
                        self.scope,
                    )
            except Exception:
                pass
            raise RuntimeError("CNB ingress worker stopped; inspect Activity.") from None

    async def activity(
        self, actor: ActorContext, project_id: str, state: str = "", page: int = 0
    ) -> dict[str, Any]:
        actor.require_owner()
        if state not in {"", "pending", "processed", "review", "dead_letter"}:
            raise CnbError(422, "Trạng thái event không hợp lệ.")
        rows = await self.plugin._all(
            """SELECT e.id,e.conversation_id,c.title conversation_title,e.message_id,
            e.sender_id,e.sender_name,e.origin,e.source_at,e.received_at,e.processed_at,e.next_attempt_at,
            e.status,e.attempts,e.last_error,e.revision FROM agent_rt.cnb_event e
            JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
            WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.project_id=:project AND (:state='' OR e.status=:state)
            ORDER BY e.received_at DESC,e.id LIMIT 51 OFFSET :offset""",
            {"project": project_id, "state": state, "offset": max(0, page) * 50},
        )
        counts = await self.plugin._all(
            """SELECT status,count(*) count FROM agent_rt.cnb_event
            WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project GROUP BY status""",
            {"project": project_id},
        )
        return {
            "events": rows[:50],
            "has_more": len(rows) > 50,
            "page": max(0, page),
            "counts": {r["status"]: r["count"] for r in counts},
            "worker": await self.settings(actor),
            "coverage": "Chỉ các sự kiện được cho phép và đã nhận; không khẳng định lịch sử Zalo đầy đủ.",
        }

    async def event(self, actor: ActorContext, project_id: str, event_id: str) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT id,body,source_at,received_at,status,revision FROM agent_rt.cnb_event
            WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id""",
            {"project": project_id, "id": event_id},
        )
        if not rows:
            raise CnbError(404, "Không tìm thấy event trong project này.")
        attempts = await self.plugin._all(
            """SELECT event_revision,attempt_number,outcome,error_code,finished_at
            FROM agent_rt.cnb_event_attempt WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND event_id=:id
            ORDER BY event_revision DESC LIMIT 30""",
            {"project": project_id, "id": event_id},
        )
        retries = await self.plugin._all(
            """SELECT event_revision,actor,reason,at FROM agent_rt.cnb_event_retry
            WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND event_id=:id
            ORDER BY event_revision DESC LIMIT 30""",
            {"project": project_id, "id": event_id},
        )
        return {**rows[0], "attempt_history": attempts, "retry_history": retries}

    async def retry(
        self, actor: ActorContext, project_id: str, event_id: str, revision: int, reason: str
    ) -> dict[str, Any]:
        actor.require_owner()
        if not reason.strip():
            raise CnbError(422, "Cần lý do trước khi thử lại.")
        async with self.plugin.db.engine.begin() as conn:
            params = {**self.scope, "project": project_id, "id": event_id, "revision": revision}
            row = (
                (
                    await conn.execute(
                        text("""SELECT e.status,e.revision,c.listen,p.status project_status,p.retention_days
                FROM agent_rt.cnb_event e JOIN agent_rt.cnb_conversation c
                ON (c.tenant_id,c.agent,c.id)=(e.tenant_id,e.agent,e.conversation_id)
                JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(e.tenant_id,e.agent,e.project_id)
                WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.project_id=:project AND e.id=:id
                FOR UPDATE OF e,p FOR SHARE OF c"""),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if row is None:
                raise CnbError(404, "Không tìm thấy event trong project này.")
            if row["revision"] != revision or row["status"] not in {"dead_letter", "review"}:
                raise CnbError(409, "Event đã đổi hoặc chưa ở trạng thái cần thử lại.")
            if not row["listen"] or row["project_status"] != "active" or row["retention_days"] is None:
                raise CnbError(403, "Chính sách listen/retention hiện tại không cho phép xử lý lại.")
            await conn.execute(
                text("""UPDATE agent_rt.cnb_event SET status='pending',attempts=0,last_error=NULL,
                next_attempt_at=now(),processed_at=NULL,revision=revision+1
                WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                params,
            )
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_event_retry
                (tenant_id,agent,project_id,event_id,event_revision,actor,reason)
                VALUES (:tenant,:agent,:project,:id,:next_revision,:actor,:reason)"""),
                {**params, "next_revision": revision + 1, "actor": actor.subject, "reason": reason.strip()},
            )
            await self.plugin._audit(conn, actor, "event.retry_requested", "event", event_id)
        return {"id": event_id, "status": "pending", "revision": revision + 1, "external_message_sent": False}
