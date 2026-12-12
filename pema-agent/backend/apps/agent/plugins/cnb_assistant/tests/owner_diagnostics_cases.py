"""Readiness is observational; it never grants access, sends, or exposes private text."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.owner_access import OwnerAccess
from cnb_assistant.owner_diagnostics import OwnerDiagnostics
from cnb_assistant.owner_dm import OwnerDM
from cnb_assistant.routes import routes
from fastapi import FastAPI
from sqlalchemy import text

from agent_app.auth import ADMIN, CHAT, Principal
from agentcore.harness.model.scripted import ScriptedModel, reply


class OwnerDiagnosticsCases:
    def diagnostic_connector(self, **changes):
        account = {
            "id": "test",
            "enabled": True,
            "has_credentials": True,
            "running": True,
            "strict_admission": True,
            "listen_user_ids": ["synthetic-owner"],
            "allowlist": {"mode": "list", "user_ids": ["synthetic-owner"]},
            "credential": "SYNTHETIC_SECRET_MUST_NOT_APPEAR",
            **changes,
        }
        return SimpleNamespace(call=AsyncMock(return_value=[account]))

    async def diagnostic(self, connector):
        return await OwnerDiagnostics(self.plugin).status(self.owner, connector=connector)

    async def test_dm_diagnostics_no_identity_other_owner_and_customer_do_not_discover_accounts(self):
        connector = self.diagnostic_connector()
        self.assertEqual((await self.diagnostic(connector))["identities"], [])
        await self.dm_enabled()
        result = await OwnerDiagnostics(self.plugin).status(
            ActorContext("other", "owner"), connector=connector
        )
        self.assertEqual(result["identities"], [])
        with self.assertRaises(CnbError):
            await OwnerDiagnostics(self.plugin).status(
                ActorContext("customer", "customer"), connector=connector
            )
        connector.call.assert_not_awaited()

    async def test_dm_diagnostics_received_prepared_provider_outcomes_are_metadata_only(self):
        await self.dm_enabled()
        connector = self.diagnostic_connector()
        event = await self.dm_message(body="SYNTHETIC_PRIVATE_QUESTION")
        row = (await self.diagnostic(connector))["identities"][0]
        self.assertTrue(row["effective"])
        self.assertTrue(row["listen_synced"])
        self.assertEqual(
            (row["connection"], row["reply_status"], row["reply_prepared"]), ("connected", "pending", False)
        )
        await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([reply("SYNTHETIC_PRIVATE_ANSWER")]))
        self.assertTrue((await self.diagnostic(connector))["identities"][0]["reply_prepared"])
        sent = AsyncMock(return_value={"status": "provider_sent"})
        await OwnerDM(self.plugin).deliver(event["event_id"], send=sent)
        for state in ("provider_sent", "unknown", "canceled", "failed"):
            async with self.engine.begin() as conn:
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_owner_dm_reply SET status=:status WHERE tenant_id=:tenant AND event_id=:id"
                    ),
                    {"tenant": self.tenant, "id": event["event_id"], "status": state},
                )
            result = await self.diagnostic(connector)
            self.assertEqual(result["identities"][0]["reply_status"], state)
            self.assertNotIn("SYNTHETIC_PRIVATE", str(result))
            self.assertNotIn("SYNTHETIC_SECRET", str(result))
        self.assertTrue(all(call.args[1:] == ("GET", "/accounts") for call in connector.call.await_args_list))
        sent.assert_awaited_once()

    async def test_dm_diagnostics_expired_redacted_and_previous_revision_messages_are_hidden(self):
        identity = await self.dm_enabled()
        event = await self.dm_message()
        connector = self.diagnostic_connector()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET received_at=now()-interval '40 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        self.assertIsNone((await self.diagnostic(connector))["identities"][0]["last_received_at"])
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET received_at=now(),body='' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        self.assertIsNone((await self.diagnostic(connector))["identities"][0]["last_received_at"])
        await self.dm_message(mid="current", body="SYNTHETIC new turn")
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(self.owner, identity["id"], self.dm_values(revision=1))
        row = (await self.diagnostic(connector))["identities"][0]
        self.assertEqual(row["revision"], 2)
        self.assertIsNone(row["last_received_at"])

    async def test_dm_diagnostics_offline_connector_and_disabled_feature_do_not_claim_ready(self):
        await self.dm_enabled()
        connector = self.diagnostic_connector()
        connector.call.side_effect = CnbError(503, "SYNTHETIC secret upstream error")
        result = await self.diagnostic(connector)
        self.assertFalse(result["connector_available"])
        row = result["identities"][0]
        self.assertEqual(row["connection"], "unknown")
        self.assertIsNone(row["listen_synced"])
        self.assertNotIn("SYNTHETIC secret", str(result))
        self.plugin.ctx.config["owner_dm_enabled"] = False
        self.assertFalse((await self.diagnostic(connector))["identities"][0]["effective"])

    async def test_dm_diagnostics_account_and_both_uid_lists_are_checked_without_mutation(self):
        await self.dm_enabled()
        before = (await OwnerAccess(self.plugin).policies(self.owner))["identities"][0]
        for changes, connection, synced in (
            ({"enabled": False}, "paused", True),
            ({"has_credentials": False}, "needs_login", True),
            ({"running": False}, "offline", True),
            ({"listen_user_ids": []}, "connected", False),
            ({"allowlist": {"mode": "list", "user_ids": []}}, "connected", False),
            ({"allowlist": {"mode": "all", "user_ids": ["synthetic-owner"]}}, "connected", False),
            ({"strict_admission": False}, "connected", False),
            ({"id": "another-account"}, "missing", False),
        ):
            row = (await self.diagnostic(self.diagnostic_connector(**changes)))["identities"][0]
            self.assertEqual((row["connection"], row["listen_synced"]), (connection, synced))
        self.assertEqual((await OwnerAccess(self.plugin).policies(self.owner))["identities"][0], before)

    async def test_dm_diagnostics_archived_private_project_or_expired_grant_is_inactive(self):
        await self.dm_enabled()
        connector = self.diagnostic_connector()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_project SET status='archived' WHERE tenant_id=:tenant AND id IN (SELECT project_id FROM agent_rt.cnb_conversation WHERE tenant_id=:tenant AND NOT is_group)"
                ),
                {"tenant": self.tenant},
            )
        self.assertFalse((await self.diagnostic(connector))["identities"][0]["effective"])
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_owner_dm SET expires_at=now()-interval '1 second' WHERE tenant_id=:tenant"
                ),
                {"tenant": self.tenant},
            )
        self.assertFalse((await self.diagnostic(connector))["identities"][0]["effective"])

    async def test_dm_diagnostics_http_owner_only_and_sync_does_not_renew_grant(self):
        await self.dm_enabled()
        connector = self.diagnostic_connector()
        app = FastAPI()
        principal = [None]

        @app.middleware("http")
        async def auth(request, call_next):
            request.state.principal = principal[0]
            return await call_next(request)

        with patch("cnb_assistant.routes.ConnectorAdmin", return_value=connector):
            app.include_router(routes(self.plugin))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            self.assertEqual((await client.get("/owner-dm/diagnostics")).status_code, 401)
            principal[0] = Principal(self.owner.subject, frozenset({CHAT}))
            self.assertEqual((await client.get("/owner-dm/diagnostics")).status_code, 401)
            principal[0] = Principal(self.owner.subject, frozenset({ADMIN}))
            self.assertEqual((await client.get("/owner-dm/diagnostics")).status_code, 200)
            before = (await OwnerAccess(self.plugin).policies(self.owner))["identities"][0]
            response = await client.patch("/connector/accounts/test/listen", json={})
            self.assertEqual(response.status_code, 200)
            self.assertEqual((await OwnerAccess(self.plugin).policies(self.owner))["identities"][0], before)
            self.assertEqual(connector.call.await_args.args[1:3], ("PATCH", "/accounts/test"))
            self.assertEqual(
                connector.call.await_args.args[3]["allowlist"],
                {"mode": "list", "user_ids": ["synthetic-owner"]},
            )
            principal[0] = Principal("another-owner", frozenset({ADMIN}))
            self.assertEqual((await client.get("/owner-dm/diagnostics")).json()["identities"], [])
