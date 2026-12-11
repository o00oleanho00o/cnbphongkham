"""Conservative deterministic ingress intake. This module cannot send or promise anything.

Clear request markers create pending assessment work; all other content stays reviewable evidence.
Completion claims are routed to owner review without guessing which task was completed.
"""

from __future__ import annotations

import hashlib
import re
import time
import uuid
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any
from zoneinfo import ZoneInfo

from sqlalchemy import text

from .domain import ActorContext, CnbError

if TYPE_CHECKING:
    from .plugin import CnbPlugin

REQUEST = re.compile(r"(?:^|[.!?\n]\s*)(?:nhờ|vui lòng|yêu cầu|cần)\b", re.IGNORECASE)
REPORTED_DONE = re.compile(r"\b(?:đã xong|đã hoàn thành|làm xong|hoàn tất)\b", re.IGNORECASE)
MAX_ATTEMPTS = 3
RETRY_SECONDS = (5, 30, 120)


class IntakeService:
    def __init__(self, plugin: CnbPlugin) -> None:
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def process_one(self, project_id: str | None = None) -> dict[str, Any] | None:
        """One bounded transaction, with a DB row lock so two processes cannot derive work twice."""
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(text("SET LOCAL statement_timeout='5s'"))
            event = (
                (
                    await conn.execute(
                        text("""SELECT e.* FROM agent_rt.cnb_event e
              WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.status='pending'
              AND e.next_attempt_at<=now()
              AND (CAST(:project AS text) IS NULL OR e.project_id=CAST(:project AS text))
              ORDER BY e.next_attempt_at,e.received_at,e.id LIMIT 1 FOR UPDATE OF e SKIP LOCKED"""),
                        {**self.scope, "project": project_id},
                    )
                )
                .mappings()
                .first()
            )
            if event is None:
                return None
            event = dict(event)
            params = {**self.scope, "event": event["id"], "project": event["project_id"]}
            # Re-read current policy under locks. Pausing cannot return while this derivation still runs.
            policy = (
                (
                    await conn.execute(
                        text("""SELECT c.listen,p.status,p.timezone,p.retention_days
                FROM agent_rt.cnb_conversation c JOIN agent_rt.cnb_project p
                ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
                WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.project_id=:project AND c.id=:conversation
                FOR UPDATE OF p FOR SHARE OF c"""),
                        {**params, "conversation": event["conversation_id"]},
                    )
                )
                .mappings()
                .first()
            )
            if (
                policy is None
                or not policy["listen"]
                or policy["status"] != "active"
                or policy["retention_days"] is None
            ):
                await conn.execute(
                    text("""UPDATE agent_rt.cnb_event SET status='review',last_error='policy_changed',revision=revision+1
                  WHERE tenant_id=:tenant AND agent=:agent AND id=:event"""),
                    params,
                )
                return {"event_id": event["id"], "status": "review", "reason": "policy_changed"}
            event["timezone"] = policy["timezone"]
            attempt = event["attempts"] + 1
            revision = event["revision"] + 1
            error_code = None
            kind = "observation"
            try:
                # Roll back all derived records on a poison event, while preserving its retry state.
                async with conn.begin_nested():
                    kind = await self._derive(conn, event, params)
                state, outcome = "processed", "processed"
            except Exception:
                error_code = "intake_failed"
                state = "dead_letter" if attempt >= MAX_ATTEMPTS else "pending"
                outcome = "dead_letter" if state == "dead_letter" else "retry"
            params.update(
                {
                    "state": state,
                    "attempt": attempt,
                    "revision": revision,
                    "error": error_code,
                    "outcome": outcome,
                    "retry_at": datetime.now(UTC)
                    + timedelta(seconds=RETRY_SECONDS[min(attempt, MAX_ATTEMPTS) - 1]),
                }
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_event SET status=:state,attempts=:attempt,
                revision=:revision,last_error=:error,next_attempt_at=:retry_at,
                processed_at=CASE WHEN :state='processed' THEN clock_timestamp() ELSE NULL END
                WHERE tenant_id=:tenant AND agent=:agent AND id=:event"""),
                params,
            )
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_event_attempt
                (tenant_id,agent,project_id,event_id,event_revision,attempt_number,outcome,error_code)
                VALUES (:tenant,:agent,:project,:event,:revision,:attempt,:outcome,:error)"""),
                params,
            )
            await self.plugin._audit(
                conn,
                ActorContext("system:scoped-intake", "observer"),
                "event." + outcome,
                "event",
                event["id"],
            )
        return {
            "event_id": event["id"],
            "status": state,
            "kind": kind,
            "error_code": error_code,
            "external_message_sent": False,
        }

    async def _derive(self, conn: Any, event: dict[str, Any], params: dict[str, Any]) -> str:
        """Runs inside a savepoint held by process_one; cannot deliver or call an external model."""
        private = (
            await conn.execute(
                text(
                    "SELECT conversation_id FROM agent_rt.cnb_owner_dm WHERE tenant_id=:tenant AND agent=:agent AND conversation_id=:conversation"
                ),
                {**params, "conversation": event["conversation_id"]},
            )
        ).first()
        if private:
            return "private_owner_turn"
        kind = "observation"
        if event["origin"] == "inbound" and REQUEST.search(event["body"]):
            kind = "request"
            request_id = uuid.uuid4().hex
            task_id = uuid.uuid4().hex
            title = event["body"].strip()[:500]
            moment = event["source_at"] or event["received_at"]
            day = moment.astimezone(ZoneInfo(event["timezone"])).date().isoformat()
            fingerprint = "\n".join(
                (
                    event["conversation_id"],
                    event["sender_id"],
                    day,
                    " ".join(event["body"].split()).casefold(),
                )
            )
            dedupe = hashlib.sha256(fingerprint.encode()).hexdigest()
            params.update(
                {
                    "request": request_id,
                    "task": task_id,
                    "title": title,
                    "inbox": uuid.uuid4().hex,
                    "dedupe": dedupe,
                }
            )
            inserted = (
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_request(tenant_id,agent,id,project_id,title,event_id,dedupe_key)
              VALUES (:tenant,:agent,:request,:project,:title,:event,:dedupe) ON CONFLICT DO NOTHING RETURNING id"""),
                    params,
                )
            ).scalar_one_or_none()
            if inserted:
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_task(tenant_id,agent,id,project_id,title,kind,request_id)
                  VALUES (:tenant,:agent,:task,:project,:title,'assessment',:request)"""),
                    params,
                )
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_inbox(tenant_id,agent,id,project_id,reason,entity_type,entity_id)
                  VALUES (:tenant,:agent,:inbox,:project,'request_assessment','request',:request)"""),
                    params,
                )
            else:
                params["request"] = (
                    await conn.execute(
                        text("""SELECT id FROM agent_rt.cnb_request
                  WHERE tenant_id=:tenant AND agent=:agent AND (dedupe_key=:dedupe OR event_id=:event)"""),
                        params,
                    )
                ).scalar_one()
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_request_event(tenant_id,agent,project_id,request_id,event_id)
              VALUES (:tenant,:agent,:project,:request,:event) ON CONFLICT DO NOTHING"""),
                params,
            )
        elif event["origin"] == "inbound" and REPORTED_DONE.search(event["body"]):
            kind = "completion_claim"
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_inbox(tenant_id,agent,id,project_id,reason,entity_type,entity_id)
              VALUES (:tenant,:agent,:inbox,:project,'completion_claim','event',:event)
              ON CONFLICT(tenant_id,agent,entity_type,entity_id,reason) DO NOTHING"""),
                {**params, "inbox": uuid.uuid4().hex},
            )
        return kind

    async def run_batch(
        self, limit: int = 30, project_id: str | None = None, *, max_seconds: float = 5
    ) -> dict[str, Any]:
        results = []
        started = time.monotonic()
        for _ in range(max(1, min(100, limit))):
            if time.monotonic() - started >= max_seconds:
                break
            result = await self.process_one(project_id)
            if result is None:
                break
            results.append(result)
        return {
            "processed": sum(r["status"] == "processed" for r in results),
            "handled": len(results),
            "failed": sum(bool(r.get("error_code")) for r in results),
            "results": results,
            "classifier": "conservative-marker-intake",
            "llm_calls": 0,
        }

    async def requests(self, actor: ActorContext, project_id: str, page: int = 0) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT id,title,event_id,state,revision,created_at FROM agent_rt.cnb_request
          WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project ORDER BY created_at DESC,id LIMIT 51 OFFSET :offset""",
            {"project": project_id, "offset": max(0, page) * 50},
        )
        return {"requests": rows[:50], "has_more": len(rows) > 50, "page": max(0, page)}

    async def decide(
        self, actor: ActorContext, project_id: str, request_id: str, revision: int, state: str, reason: str
    ) -> dict[str, Any]:
        actor.require_owner()
        allowed = {
            "new": {"assessing", "rejected", "deferred"},
            "assessing": {"accepted", "rejected", "deferred"},
            "accepted": {"fulfilled", "closed", "deferred"},
            "deferred": {"assessing", "closed"},
            "fulfilled": {"closed"},
            "rejected": {"closed"},
            "closed": set(),
        }
        async with self.plugin.db.engine.begin() as conn:
            params = {**self.scope, "project": project_id, "id": request_id}
            current = (
                (
                    await conn.execute(
                        text("""SELECT state,revision FROM agent_rt.cnb_request
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id FOR UPDATE"""),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if current is None:
                raise CnbError(404, "Không tìm thấy request trong scope này.")
            if current["revision"] != revision or state not in allowed[current["state"]]:
                raise CnbError(409, "Request đã thay đổi hoặc chuyển trạng thái không hợp lệ.")
            params.update({"state": state, "reason": reason})
            await conn.execute(
                text("""UPDATE agent_rt.cnb_request SET state=:state,revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id"""),
                params,
            )
            if state in {"accepted", "rejected", "deferred", "fulfilled", "closed"}:
                await conn.execute(
                    text("""UPDATE agent_rt.cnb_inbox SET state='resolved',revision=revision+1,resolution=:reason
                  WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND entity_type='request' AND entity_id=:id"""),
                    params,
                )
            await self.plugin._audit(conn, actor, "request.decided", "request", request_id)
        return {
            "id": request_id,
            "state": state,
            "revision": revision + 1,
            "commercial_commitment_created": False,
            "external_message_sent": False,
        }
