"""People are records, never web users. Only manual owner verification can link an identity."""

from __future__ import annotations

import uuid
from typing import TYPE_CHECKING, Any

from sqlalchemy import text

from .domain import ActorContext, CnbError

if TYPE_CHECKING:
    from .plugin import CnbPlugin


class PeopleService:
    def __init__(self, plugin: CnbPlugin) -> None:
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def workspace_owner(self, actor: ActorContext) -> dict[str, Any]:
        actor.require_owner()
        owners = await self.plugin._all(
            """SELECT o.person_id,p.name FROM agent_rt.cnb_workspace_owner o
          JOIN agent_rt.cnb_person p ON (p.tenant_id,p.agent,p.id)=(o.tenant_id,o.agent,o.person_id)
          WHERE o.tenant_id=:tenant AND o.agent=:agent""",
            {},
        )
        identities = await self.plugin._all(
            """SELECT id,provider,account,external_id,revision FROM agent_rt.cnb_identity
          WHERE tenant_id=:tenant AND agent=:agent AND is_owner ORDER BY account,id""",
            {},
        )
        return {"owner": dict(owners[0]) if owners else None, "identities": identities, "scope": "workspace"}

    async def people(self, actor: ActorContext, q: str = "", page: int = 0) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT id,name,aliases,role_label,revision FROM agent_rt.cnb_person
          WHERE tenant_id=:tenant AND agent=:agent AND (name ILIKE :q OR aliases ILIKE :q)
          ORDER BY name,id LIMIT 51 OFFSET :offset""",
            {"q": "%" + q[:200] + "%", "offset": max(0, page) * 50},
        )
        return {"people": rows[:50], "has_more": len(rows) > 50, "page": max(0, page)}

    async def create(
        self, actor: ActorContext, name: str, aliases: str = "", role_label: str = "stakeholder"
    ) -> dict[str, Any]:
        actor.require_owner()
        if not name.strip():
            raise CnbError(422, "Cần tên person.")
        person_id = uuid.uuid4().hex
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_person(tenant_id,agent,id,name,aliases,role_label)
              VALUES (:tenant,:agent,:id,:name,:aliases,:role)"""),
                {**self.scope, "id": person_id, "name": name.strip(), "aliases": aliases, "role": role_label},
            )
            await self.plugin._audit(conn, actor, "person.created", "person", person_id)
        return {"id": person_id, "name": name.strip(), "revision": 1}

    async def identities(self, actor: ActorContext, page: int = 0) -> dict[str, Any]:
        actor.require_owner()
        rows = await self.plugin._all(
            """SELECT i.id,i.provider,i.account,i.external_id,i.person_id,p.name,i.is_owner,
          i.confirmed_by,i.confirmed_at,i.revision FROM agent_rt.cnb_identity i LEFT JOIN agent_rt.cnb_person p
          ON (p.tenant_id,p.agent,p.id)=(i.tenant_id,i.agent,i.person_id)
          WHERE i.tenant_id=:tenant AND i.agent=:agent ORDER BY i.confirmed_at DESC,i.id LIMIT 51 OFFSET :offset""",
            {"offset": max(0, page) * 50},
        )
        return {"identities": rows[:50], "has_more": len(rows) > 50, "page": max(0, page)}

    async def confirm(self, actor: ActorContext, values: dict[str, Any]) -> dict[str, Any]:
        actor.require_owner()
        if values.get("is_owner") and not values.get("confirm_ownership"):
            raise CnbError(422, "Owner phải xác nhận trực tiếp UID này thuộc mình trong Web.")
        identity_id = uuid.uuid4().hex
        async with self.plugin.db.engine.begin() as conn:
            params = {
                **self.scope,
                **values,
                "is_owner": bool(values.get("is_owner", False)),
                "id": identity_id,
                "by": actor.subject,
                "lock": f"{self.plugin.tenant}:{self.plugin.agent}:workspace-owner",
            }
            if values.get("is_owner"):
                await conn.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:lock, 0))"), params)
                owner_person = (
                    await conn.execute(
                        text(
                            "SELECT person_id FROM agent_rt.cnb_workspace_owner WHERE tenant_id=:tenant AND agent=:agent FOR UPDATE"
                        ),
                        params,
                    )
                ).scalar_one_or_none()
                if owner_person and owner_person != values["person_id"]:
                    raise CnbError(
                        409,
                        "Workspace chỉ có một chủ. Chọn cùng hồ sơ chủ đã xác minh; không tạo chủ riêng theo dự án.",
                    )
                if not owner_person:
                    await conn.execute(
                        text("""INSERT INTO agent_rt.cnb_workspace_owner(tenant_id,agent,person_id,confirmed_by)
                      VALUES(:tenant,:agent,:person_id,:by)"""),
                        params,
                    )
            found = (
                await conn.execute(
                    text("""SELECT id FROM agent_rt.cnb_identity WHERE tenant_id=:tenant AND agent=:agent
              AND provider=:provider AND account=:account AND external_id=:external_id FOR UPDATE"""),
                    params,
                )
            ).scalar_one_or_none()
            if found:
                raise CnbError(
                    409, "Identity đã được liên kết. Hủy liên kết hiện tại trước khi xác minh lại."
                )
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_identity
              (tenant_id,agent,id,provider,account,external_id,person_id,is_owner,confirmed_by)
              VALUES (:tenant,:agent,:id,:provider,:account,:external_id,:person_id,:is_owner,:by)"""),
                params,
            )
            await self.plugin._audit(conn, actor, "identity.verified", "identity", identity_id)
        return {
            "id": identity_id,
            "revision": 1,
            "permissions_granted": False,
            "is_owner": values.get("is_owner", False),
        }

    async def revoke(self, actor: ActorContext, identity_id: str, revision: int) -> dict[str, Any]:
        actor.require_owner()
        async with self.plugin.db.engine.begin() as conn:
            from .owner_access import OwnerAccess

            await OwnerAccess(self.plugin).revoke_on(conn,identity_id)
            result = await conn.execute(
                text("""DELETE FROM agent_rt.cnb_identity
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id AND revision=:revision"""),
                {**self.scope, "id": identity_id, "revision": revision},
            )
            if result.rowcount != 1:
                raise CnbError(409, "Identity không còn tồn tại hoặc revision đã đổi.")
            await self.plugin._audit(conn, actor, "identity.revoked", "identity", identity_id)
        return {"revoked": identity_id, "tasks_reassigned": 0}
