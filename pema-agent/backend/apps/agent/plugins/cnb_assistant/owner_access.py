"""One verified owner; private Zalo access requires its own explicit Web consent."""

from __future__ import annotations

import hashlib
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from .domain import CnbError
from .group_channels import GroupChannels


class OwnerAccess:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def policies(self, actor):
        actor.require_owner()
        return {
            "identities": await self.plugin._all(
                """SELECT i.id,i.account,i.external_id,
          coalesce(a.revision,0) revision,coalesce(a.enabled,false) enabled,a.expires_at,a.retention_days,
          greatest(1,coalesce(round(extract(epoch FROM (a.expires_at-a.approved_at))/86400),30)::integer) expires_days,
          coalesce(a.enabled AND a.expires_at>now() AND c.listen,false) effective
          FROM agent_rt.cnb_identity i
          JOIN agent_rt.cnb_workspace_owner o ON (o.tenant_id,o.agent,o.person_id)=(i.tenant_id,i.agent,i.person_id)
          LEFT JOIN agent_rt.cnb_owner_dm a ON (a.tenant_id,a.agent,a.identity_id)=(i.tenant_id,i.agent,i.id)
          LEFT JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(a.tenant_id,a.agent,a.conversation_id)
          WHERE i.tenant_id=:tenant AND i.agent=:agent AND i.is_owner AND i.provider='zalo'
          AND i.confirmed_by=:owner AND o.confirmed_by=:owner ORDER BY i.account,i.id""",
                {"owner": actor.subject},
            )
        }

    async def configure(self, actor, identity_id, values):
        actor.require_owner()
        if values["enabled"] and not values.get("confirm_private_access"):
            raise CnbError(
                422, "Cần đồng ý nhận/trả lời và dùng tri thức riêng trong đúng chat Zalo của chủ."
            )
        if values["enabled"] and not getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False):
            raise CnbError(409, "Luồng chat riêng chưa được bật trong profile của server.")
        params = {**self.scope, "identity": identity_id, "owner": actor.subject}
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:lock_key))"),
                {"lock_key": f"{self.plugin.tenant}:{self.plugin.agent}:owner-dm"},
            )
            identity = (
                (
                    await conn.execute(
                        text("""SELECT i.account,i.external_id FROM agent_rt.cnb_identity i
              JOIN agent_rt.cnb_workspace_owner o ON (o.tenant_id,o.agent,o.person_id)=(i.tenant_id,i.agent,i.person_id)
              WHERE i.tenant_id=:tenant AND i.agent=:agent AND i.id=:identity AND i.provider='zalo'
              AND i.is_owner AND i.confirmed_by=:owner AND o.confirmed_by=:owner FOR SHARE OF i,o"""),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if not identity:
                raise CnbError(403, "Chỉ cấu hình chat riêng cho UID chủ đã xác minh trong tài khoản này.")
            current = (
                (
                    await conn.execute(
                        text(
                            "SELECT * FROM agent_rt.cnb_owner_dm WHERE tenant_id=:tenant AND agent=:agent AND identity_id=:identity FOR UPDATE"
                        ),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if values["revision"] != (current["revision"] if current else 0):
                raise CnbError(409, "Quyền chat riêng đã đổi. Tải lại trước khi lưu.")
            pid = hashlib.sha256(
                f"{self.plugin.tenant}:{self.plugin.agent}:owner-workspace".encode()
            ).hexdigest()[:32]
            cid = hashlib.sha256(
                f"{self.plugin.tenant}:{self.plugin.agent}:owner-dm:{identity_id}".encode()
            ).hexdigest()[:32]
            params.update(
                id=cid,
                project=pid,
                channel="zalo-" + identity["account"],
                thread=identity["external_id"],
                enabled=values["enabled"],
                expires=datetime.now(UTC) + timedelta(days=values["expires_days"]),
                retention=values["retention_days"],
            )
            if current and not values["enabled"]:
                params.update(expires=current["expires_at"], retention=current["retention_days"])
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_project(tenant_id,agent,id,title,kind,retention_days)
              VALUES(:tenant,:agent,:project,'Cá nhân · chủ workspace','inbox',30) ON CONFLICT DO NOTHING"""),
                params,
            )
            existing = (
                await conn.execute(
                    text(
                        "SELECT id FROM agent_rt.cnb_conversation WHERE tenant_id=:tenant AND agent=:agent AND channel=:channel AND thread_id=:thread AND NOT is_group"
                    ),
                    params,
                )
            ).scalar_one_or_none()
            if existing and existing != cid:
                raise CnbError(409, "Chat này đã có mapping khác. Tắt mapping cũ và kiểm tra trên Web trước.")
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_conversation(tenant_id,agent,id,project_id,channel,thread_id,is_group,title,listen,respond,approved_by)
              VALUES(:tenant,:agent,:id,:project,:channel,:thread,false,'Chat riêng với chủ workspace',:enabled,false,:owner)
              ON CONFLICT(tenant_id,agent,id) DO UPDATE SET listen=:enabled,respond=false,revision=cnb_conversation.revision+1,approved_by=:owner,approved_at=now()"""),
                params,
            )
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_owner_dm(tenant_id,agent,conversation_id,identity_id,owner_subject,enabled,expires_at,retention_days)
              VALUES(:tenant,:agent,:id,:identity,:owner,:enabled,:expires,:retention)
              ON CONFLICT(tenant_id,agent,identity_id) DO UPDATE SET enabled=:enabled,expires_at=:expires,
              retention_days=:retention,revision=cnb_owner_dm.revision+1,approved_at=CASE WHEN :enabled THEN now() ELSE cnb_owner_dm.approved_at END"""),
                params,
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_owner_dm_reply r SET status='canceled',prepared_text=NULL,citations='[]',finished_at=now()
              FROM agent_rt.cnb_event e WHERE (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.event_id)
              AND e.tenant_id=:tenant AND e.agent=:agent AND e.conversation_id=:id AND r.status='pending'"""),
                params,
            )
            await self.plugin._audit(
                conn,
                actor,
                "owner.dm.enabled" if values["enabled"] else "owner.dm.disabled",
                "conversation",
                cid,
            )
        try:
            await GroupChannels(self.plugin).sync(actor, identity["account"])
            synced = True
        except Exception:
            synced = False
        return {
            "saved": True,
            "synced": synced,
            "enabled": values["enabled"],
            "revision": values["revision"] + 1,
        }

    async def revoke_on(self, conn, identity_id):
        params = {**self.scope, "identity": identity_id}
        rows = (
            (
                await conn.execute(
                    text("""UPDATE agent_rt.cnb_owner_dm SET enabled=false,revision=revision+1
          WHERE tenant_id=:tenant AND agent=:agent AND identity_id=:identity RETURNING conversation_id"""),
                    params,
                )
            )
            .mappings()
            .all()
        )
        for row in rows:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_conversation SET listen=false,revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                ),
                {**params, "id": row["conversation_id"]},
            )

    async def active(self, conversation_id, sender_id, *, conn=None, lock=False):
        query = """SELECT a.*,c.project_id,c.channel,c.thread_id,p.timezone FROM agent_rt.cnb_owner_dm a
          JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(a.tenant_id,a.agent,a.conversation_id)
          JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(c.tenant_id,c.agent,c.project_id)
          JOIN agent_rt.cnb_identity i ON (i.tenant_id,i.agent,i.id)=(a.tenant_id,a.agent,a.identity_id)
          JOIN agent_rt.cnb_workspace_owner o ON (o.tenant_id,o.agent,o.person_id)=(i.tenant_id,i.agent,i.person_id)
          WHERE a.tenant_id=:tenant AND a.agent=:agent AND a.conversation_id=:id AND a.enabled AND a.expires_at>now()
          AND c.listen AND NOT c.is_group AND c.approved_by=a.owner_subject AND c.channel='zalo-'||i.account AND c.thread_id=i.external_id
          AND i.provider='zalo' AND i.is_owner AND i.external_id=:sender AND i.confirmed_by=a.owner_subject
          AND o.confirmed_by=a.owner_subject AND p.status='active' AND p.retention_days IS NOT NULL"""
        params = {"id": conversation_id, "sender": sender_id}
        if conn is None:
            rows = await self.plugin._all(query, params)
        else:
            rows = (
                (
                    await conn.execute(
                        text(query + (" FOR SHARE OF a,c,p,i,o" if lock else "")), {**self.scope, **params}
                    )
                )
                .mappings()
                .all()
            )
        return rows[0] if rows else None

    async def expire(self):
        async with self.plugin.db.engine.begin() as conn:
            rows = (
                (
                    await conn.execute(
                        text("""SELECT a.identity_id,a.owner_subject,c.channel FROM agent_rt.cnb_owner_dm a
              JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(a.tenant_id,a.agent,a.conversation_id)
              WHERE a.tenant_id=:tenant AND a.agent=:agent AND a.enabled AND a.expires_at<=now()
              ORDER BY a.conversation_id LIMIT 100 FOR UPDATE OF a,c SKIP LOCKED"""),
                        self.scope,
                    )
                )
                .mappings()
                .all()
            )
            for row in rows:
                await self.revoke_on(conn, row["identity_id"])
        for row in rows:
            try:
                from .domain import ActorContext

                await GroupChannels(self.plugin).sync(
                    ActorContext(row["owner_subject"], "owner"), row["channel"].removeprefix("zalo-")
                )
            except Exception:
                pass  # DB admission and delivery already deny expired access even if connector is offline.
