"""Private owner profile and separately projected public assistant identity."""

from __future__ import annotations

from sqlalchemy import text

from .domain import CnbError

DEFAULTS = {
    "owner_name": "",
    "owner_role": "",
    "address_owner_as": "",
    "private_context": "",
    "assistant_name": "CNB Assistant",
    "assistant_role": "Trợ lý điều hành cá nhân",
    "tone": "professional",
    "private_instructions": "",
    "revision": 0,
}
FIELDS = tuple(k for k in DEFAULTS if k != "revision")


class AssistantProfile:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def get(self, actor):
        actor.require_owner()
        rows = await self.plugin._all(
            "SELECT "
            + ",".join(FIELDS)
            + ",revision,updated_at,owner_subject FROM agent_rt.cnb_assistant_profile WHERE tenant_id=:tenant AND agent=:agent",
            {},
        )
        if not rows:
            return dict(DEFAULTS)
        result = dict(rows[0])
        if result.pop("owner_subject") != actor.subject:
            raise CnbError(403, "Hồ sơ riêng thuộc chủ workspace đã thiết lập.")
        return result

    async def public(self, owner):
        rows = await self.plugin._all(
            "SELECT assistant_name,assistant_role,tone FROM agent_rt.cnb_assistant_profile WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner",
            {"owner": owner},
        )
        return (
            dict(rows[0]) if rows else {k: DEFAULTS[k] for k in ("assistant_name", "assistant_role", "tone")}
        )

    async def save(self, actor, values):
        actor.require_owner()
        params = {
            **self.scope,
            **values,
            "owner": actor.subject,
            "lock": f"{self.plugin.tenant}:{self.plugin.agent}:assistant-profile",
        }
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:lock, 0))"), params)
            existing = (
                (
                    await conn.execute(
                        text(
                            "SELECT revision,owner_subject FROM agent_rt.cnb_assistant_profile WHERE tenant_id=:tenant AND agent=:agent FOR UPDATE"
                        ),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if existing and existing["owner_subject"] != actor.subject:
                raise CnbError(403, "Workspace đã có hồ sơ chủ. Không thể tạo chủ thứ hai.")
            revision = existing["revision"] if existing else None
            if (revision or 0) != values["revision"]:
                raise CnbError(409, "Thiết lập đã thay đổi. Tải lại trước khi lưu.")
            if revision is None:
                await conn.execute(
                    text(
                        "INSERT INTO agent_rt.cnb_assistant_profile(tenant_id,agent,owner_subject,"
                        + ",".join(FIELDS)
                        + ") VALUES(:tenant,:agent,:owner,"
                        + ",".join(":" + k for k in FIELDS)
                        + ")"
                    ),
                    params,
                )
            else:
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_assistant_profile SET "
                        + ",".join(k + "=:" + k for k in FIELDS)
                        + ",revision=revision+1,updated_at=now() WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner"
                    ),
                    params,
                )
            await self.plugin._audit(conn, actor, "assistant.profile.updated", "profile", actor.subject)
        return await self.get(actor)
