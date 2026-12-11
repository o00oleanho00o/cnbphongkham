"""Record evidenced existing promises. This service cannot make or send a new external promise."""

from __future__ import annotations

import hashlib
import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from .domain import ActorContext, CnbError
from .memory import evidence_line

if TYPE_CHECKING:
    from .plugin import CnbPlugin

CHANGES = {
    "recorded": {"active", "canceled", "renegotiated"},
    "active": {"fulfilled", "missed", "renegotiated", "canceled"},
    "missed": {"fulfilled", "renegotiated", "canceled"},
    "fulfilled": {"active"},
    "canceled": {"recorded"},
    "renegotiated": set(),
}


class CommitmentService:
    def __init__(self, plugin: CnbPlugin) -> None:
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def create(self, actor: ActorContext, project_id: str, values: dict[str, Any]) -> dict[str, Any]:
        actor.require_owner()
        due = values.get("due_at")
        if due is not None and (due.tzinfo is None or not values.get("due_confirmed", False)):
            raise CnbError(422, "Hạn cần timezone và owner xác nhận đã có trong nguồn; chưa rõ thì để trống.")
        digest = hashlib.sha256(
            f"{values['source_id']}:{values['line']}:{values['quote']}".encode()
        ).hexdigest()
        params = {
            **self.scope,
            "project": project_id,
            "source": values["source_id"],
            "line": values["line"],
            "quote": values["quote"],
            "hash": digest,
            "id": uuid.uuid4().hex,
            "promisor": values.get("promisor_id"),
            "beneficiary": str(values.get("beneficiary", "")).strip(),
            "due": due,
            "due_confirmed": bool(due is not None and values.get("due_confirmed")),
            "by": actor.subject,
        }
        async with self.plugin.db.engine.begin() as conn:
            source = (
                (
                    await conn.execute(
                        text("""SELECT s.body FROM agent_rt.cnb_source s
                JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(s.tenant_id,s.agent,s.project_id)
                WHERE s.tenant_id=:tenant AND s.agent=:agent AND s.project_id=:project AND s.id=:source
                AND p.status='active' FOR UPDATE OF p FOR SHARE OF s"""),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if source is None:
                raise CnbError(404, "Không tìm thấy nguồn trong project active này.")
            evidence_line(source["body"], values["line"], values["quote"])
            result = (
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_commitment
                (tenant_id,agent,id,project_id,source_id,source_line,quote,evidence_hash,promisor_id,beneficiary,due_at,due_confirmed,recorded_by)
                VALUES (:tenant,:agent,:id,:project,:source,:line,:quote,:hash,:promisor,:beneficiary,:due,:due_confirmed,:by)
                ON CONFLICT DO NOTHING RETURNING id"""),
                    params,
                )
            ).scalar_one_or_none()
            if result is None:
                row = (
                    (
                        await conn.execute(
                            text("""SELECT id,status,revision FROM agent_rt.cnb_commitment
                    WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND evidence_hash=:hash"""),
                            params,
                        )
                    )
                    .mappings()
                    .one()
                )
                return {
                    **row,
                    "duplicate": True,
                    "new_external_promise_made": False,
                    "external_message_sent": False,
                }
            await self.plugin._audit(conn, actor, "commitment.recorded", "commitment", params["id"])
        return {
            "id": params["id"],
            "status": "recorded",
            "revision": 1,
            "duplicate": False,
            "new_external_promise_made": False,
            "external_message_sent": False,
        }

    async def list(
        self, actor: ActorContext, project_id: str, *, status: str = "", q: str = "", page: int = 0
    ) -> dict[str, Any]:
        actor.require_owner()
        if status and status not in CHANGES:
            raise CnbError(422, "Trạng thái cam kết không hợp lệ.")
        rows = await self.plugin._all(
            """SELECT c.id,c.source_id,c.source_line,c.quote,c.promisor_id,p.name promisor_name,
            c.beneficiary,c.due_at,c.due_confirmed,c.status,c.revision,c.created_at,
            (c.due_at<now() AND c.status IN ('recorded','active')) overdue
            FROM agent_rt.cnb_commitment c LEFT JOIN agent_rt.cnb_person p
            ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.promisor_id)
            WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.project_id=:project
            AND (:status='' OR c.status=:status) AND c.quote ILIKE :q
            ORDER BY c.due_at NULLS LAST,c.created_at DESC,c.id LIMIT 51 OFFSET :offset""",
            {"project": project_id, "status": status, "q": "%" + q[:200] + "%", "offset": max(0, page) * 50},
        )
        return {
            "commitments": [
                {**row, "allowed_transitions": sorted(CHANGES[row["status"]])} for row in rows[:50]
            ],
            "page": max(0, page),
            "has_more": len(rows) > 50,
        }

    async def change(
        self, actor: ActorContext, project_id: str, commitment_id: str, values: dict[str, Any]
    ) -> dict[str, Any]:
        actor.require_owner()
        if not values.get("reason", "").strip():
            raise CnbError(422, "Cần lý do và bằng chứng owner review.")
        params = {**self.scope, "project": project_id, "id": commitment_id}
        async with self.plugin.db.engine.begin() as conn:
            row = (
                (
                    await conn.execute(
                        text("""SELECT status,revision FROM agent_rt.cnb_commitment
                WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id FOR UPDATE"""),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if row is None:
                raise CnbError(404, "Không tìm thấy cam kết trong project này.")
            if row["revision"] != values["revision"] or values["status"] not in CHANGES[row["status"]]:
                raise CnbError(409, "Cam kết đã thay đổi hoặc chuyển trạng thái không hợp lệ.")
            params.update(
                {
                    "status": values["status"],
                    "revision": row["revision"] + 1,
                    "before": row["status"],
                    "by": actor.subject,
                    "reason": values["reason"].strip(),
                    "change": uuid.uuid4().hex,
                }
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_commitment SET status=:status,revision=:revision
                WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id"""),
                params,
            )
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_commitment_change
                (tenant_id,agent,id,project_id,commitment_id,revision,from_status,to_status,actor,reason)
                VALUES (:tenant,:agent,:change,:project,:id,:revision,:before,:status,:by,:reason)"""),
                params,
            )
            await self.plugin._audit(conn, actor, "commitment.reviewed", "commitment", commitment_id)
        return {
            "id": commitment_id,
            "status": values["status"],
            "revision": params["revision"],
            "external_message_sent": False,
        }

    async def history(self, actor: ActorContext, project_id: str, commitment_id: str) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT revision,from_status,to_status,actor,reason,at
            FROM agent_rt.cnb_commitment_change WHERE tenant_id=:tenant AND agent=:agent
            AND project_id=:project AND commitment_id=:id ORDER BY revision DESC LIMIT 100""",
            {"project": project_id, "id": commitment_id},
        )
        return {"changes": rows}
