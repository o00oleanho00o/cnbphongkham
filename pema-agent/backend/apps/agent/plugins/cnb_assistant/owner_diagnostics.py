"""Owner-only, read-only chat readiness and delivery metadata. Never grants access or sends."""

from datetime import UTC, datetime

from .connector_auth import ConnectorAdmin
from .domain import CnbError
from .owner_access import OwnerAccess


class OwnerDiagnostics:
    def __init__(self, plugin):
        self.plugin = plugin

    async def status(self, actor, *, connector=None):
        actor.require_owner()
        access = OwnerAccess(self.plugin)
        policies = (await access.policies(actor))["identities"]
        configured = bool(getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False))
        rows = policies[:200]
        latest = await self.plugin._all(
            """SELECT a.identity_id,a.conversation_id,x.last_received_at,x.reply_status,
            x.last_finished_at,x.reply_prepared
            FROM agent_rt.cnb_owner_dm a LEFT JOIN LATERAL (
              SELECT e.received_at last_received_at,r.status reply_status,
                r.finished_at last_finished_at,r.prepared_text IS NOT NULL reply_prepared
              FROM agent_rt.cnb_owner_dm_reply r JOIN agent_rt.cnb_event e
              ON (e.tenant_id,e.agent,e.id)=(r.tenant_id,r.agent,r.event_id)
              WHERE r.tenant_id=a.tenant_id AND r.agent=a.agent
              AND e.conversation_id=a.conversation_id AND r.access_revision=a.revision
              AND e.origin='inbound' AND e.body<>''
              AND e.received_at+make_interval(days=>a.retention_days)>now()
              ORDER BY e.received_at DESC,e.id DESC LIMIT 1
            ) x ON true
            WHERE a.tenant_id=:tenant AND a.agent=:agent AND a.owner_subject=:owner""",
            {"owner": actor.subject},
        )
        by_identity = {row["identity_id"]: row for row in latest}
        accounts = {}
        connector_available = None
        if rows:
            try:
                values = await (connector or ConnectorAdmin(self.plugin.ctx)).call(actor, "GET", "/accounts")
                accounts = {item["id"]: item for item in values}
                connector_available = True
            except (CnbError, KeyError, TypeError, ValueError):
                accounts = {}
                connector_available = False
        result = []
        for row in rows:
            metadata = by_identity.get(row["id"], {})
            policy = (
                await access.active(metadata["conversation_id"], row["external_id"])
                if metadata and configured
                else None
            )
            account = accounts.get(row["account"])
            if connector_available is not True:
                connection = "unknown"
            elif not account:
                connection = "missing"
            elif not account.get("enabled"):
                connection = "paused"
            elif not account.get("has_credentials"):
                connection = "needs_login"
            elif not account.get("running"):
                connection = "offline"
            else:
                connection = "connected"
            synced = None
            if connector_available:
                allowlist = (account or {}).get("allowlist", {})
                synced = bool(
                    account
                    and account.get("strict_admission")
                    and row["external_id"] in account.get("listen_user_ids", [])
                    and allowlist.get("mode") == "list"
                    and row["external_id"] in allowlist.get("user_ids", [])
                )
            result.append(
                {
                    **row,
                    "effective": bool(policy),
                    "connection": connection,
                    "listen_synced": synced,
                    **{
                        key: metadata.get(key)
                        for key in ("last_received_at", "reply_status", "last_finished_at", "reply_prepared")
                    },
                }
            )
        return {
            "configured": configured,
            "checked_at": datetime.now(UTC),
            "connector_available": connector_available,
            "identities": result,
            "has_more": len(policies) > len(rows),
        }
