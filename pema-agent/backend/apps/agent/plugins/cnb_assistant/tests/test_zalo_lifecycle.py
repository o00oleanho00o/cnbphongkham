"""Actual standalone connector routes/verifier with a synthetic bridge; no Zalo network."""

import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from cnb_assistant.connector_auth import ConnectorAdmin
from cnb_assistant.domain import ActorContext
from cnb_assistant.plugin import CnbPlugin
from cnb_assistant.routes import routes
from fastapi import FastAPI, Request

from agent_app.auth import ADMIN, CHAT, Principal
from agent_app.plugins.records import InMemoryPluginRecords

sys.path.insert(0, str(Path(__file__).parents[6] / "connectors/zalo/src"))
from zalo_connector.config import Config
from zalo_connector.main import create_app
from zalo_connector.personal.client import BridgeAccountState, BridgeQrStatus


class ZaloLifecycle(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.folder = tempfile.TemporaryDirectory()
        ctx = SimpleNamespace(
            storage=InMemoryPluginRecords().storage("cnb_assistant"),
            encrypt=lambda v: "sealed:" + v,
            decrypt=lambda v: v.removeprefix("sealed:"),
            config={"connector_admin_enabled": True},
            database=SimpleNamespace(engine=None, tenant_id="default", agent="cnb-assistant"),
        )
        self.admin = ConnectorAdmin(ctx)
        config = Config.from_env(
            {
                "ZALO_SECRET_KEY": "synthetic-encryption-key",
                "ZALO_DATA_DIR": self.folder.name,
                "ZALO_UI_DIR": self.folder.name + "/no-ui",
                "CRM_JWKS_URL": "http://synthetic/jwks",
                "SSO_ISSUER": "cnb-assistant",
                "SSO_AUDIENCE": "cnb-zalo-admin",
                "STRICT_ADMISSION": "true",
            }
        )
        self.bridge = SimpleNamespace(
            start_qr_login=AsyncMock(
                return_value=BridgeQrStatus(state="waiting_scan", qr_png_base64="synthetic-qr")
            ),
            get_qr_login=AsyncMock(return_value=BridgeQrStatus(state="scanned")),
            get_state=AsyncMock(
                return_value=BridgeAccountState(
                    account_id="synthetic", state="connected", own_id="synthetic-self"
                )
            ),
            account=lambda account_id, own_id: SimpleNamespace(own_id=own_id),
            stop_account=AsyncMock(),
        )
        document = await self.admin.jwks()
        self.connector = create_app(
            config,
            bridge=self.bridge,
            jwks_transport=httpx.MockTransport(lambda r: httpx.Response(200, json=document)),
        )
        self.admin.transport = httpx.ASGITransport(app=self.connector)
        self.owner = ActorContext("synthetic-owner@example.test", "owner")
        self.web = FastAPI()

        @self.web.middleware("http")
        async def principal(request: Request, call_next):
            token = request.headers.get("authorization")
            if token in ("Bearer owner", "Bearer customer"):
                request.state.principal = Principal(
                    "synthetic", frozenset({ADMIN if token == "Bearer owner" else CHAT})
                )
            return await call_next(request)

        with patch("cnb_assistant.routes.ConnectorAdmin", return_value=self.admin):
            self.web.include_router(routes(CnbPlugin(ctx)))
        self.client = httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.web),
            base_url="http://web",
            headers={"Authorization": "Bearer owner"},
        )

    async def asyncTearDown(self):
        await self.client.aclose()
        await self.connector.state.service.close()
        await self.connector.state.agent.close()
        self.connector.state.store.close()
        self.folder.cleanup()

    async def test_web_create_qr_poll_pause_resume_and_restart_persistence(self):
        created = await self.client.post(
            "/connector/accounts", json={"id": "synthetic", "label": "Synthetic"}
        )
        self.assertEqual(created.status_code, 201, created.text)
        account = created.json()
        self.assertTrue(account["strict_admission"])
        self.assertEqual(account["listen_group_ids"], [])
        self.assertEqual(account["listen_user_ids"], [])
        self.assertFalse(account["respond_to_groups"])
        self.assertEqual(account["allowlist"], {"mode": "list", "user_ids": []})
        self.assertNotIn("secret", account)
        self.assertEqual(
            (await self.client.post("/connector/accounts/synthetic/qr")).json()["state"], "waiting_scan"
        )
        self.assertEqual(
            (await self.client.get("/connector/accounts/synthetic/qr")).json()["state"], "scanned"
        )
        self.bridge.get_qr_login.return_value = BridgeQrStatus(state="success")
        success = (await self.client.get("/connector/accounts/synthetic/qr")).json()
        self.assertEqual(success["state"], "success")
        self.assertIsNone(success["qr_png_base64"])
        # Real signed callback processing persists a sealed credential before a running state is shown.
        await self.connector.state.service.bridge_event(
            "synthetic", {"type": "credential_updated", "credential": {"synthetic": "test-only-cookie"}}
        )
        await self.connector.state.service._start_pending()
        saved_account = (await self.client.get("/connector/accounts")).json()["accounts"][0]
        self.assertTrue(saved_account["has_credentials"])
        self.assertTrue(saved_account["running"])
        self.assertNotIn("test-only-cookie", str(saved_account))
        for enabled in (False, True):
            result = await self.client.patch("/connector/accounts/synthetic", json={"enabled": enabled})
            self.assertEqual(result.status_code, 200, result.text)
            self.assertEqual(result.json()["enabled"], enabled)
        from zalo_connector.accounts import AccountStore
        from zalo_connector.seal import Seal
        from zalo_connector.store import Store

        reopened = Store(Path(self.folder.name) / "zalo.db")
        try:
            seal = Seal("synthetic-encryption-key")
            saved = await AccountStore(
                reopened, encrypt=seal.encrypt, decrypt=seal.decrypt, strict_admission=True
            ).get("synthetic")
            self.assertTrue(saved.enabled)
            self.assertNotIn("test-only-cookie", str(await reopened.get("secret:synthetic")))
        finally:
            reopened.close()

    async def test_unauthorized_and_customer_cannot_manage_or_read_qr(self):
        for headers in ({}, {"Authorization": "Bearer customer"}):
            async with httpx.AsyncClient(
                transport=httpx.ASGITransport(app=self.web), base_url="http://web", headers=headers
            ) as client:
                for method, path, body in [
                    ("GET", "/connector/accounts", None),
                    ("POST", "/connector/accounts", {"id": "blocked", "label": "Blocked"}),
                    ("POST", "/connector/accounts/test/qr", None),
                    ("GET", "/connector/accounts/test/qr", None),
                    ("PATCH", "/connector/accounts/test", {"enabled": False}),
                ]:
                    self.assertEqual((await client.request(method, path, json=body)).status_code, 401)
        self.bridge.start_qr_login.assert_not_awaited()

    async def test_upstream_auth_and_offline_are_redacted_without_logging_out_owner(self):
        for code in (401, 403, 500):
            self.admin.transport = httpx.MockTransport(
                lambda r: httpx.Response(code, json={"detail": "secret-internal-error"})
            )
            result = await self.client.get("/connector/accounts")
            self.assertEqual(result.status_code, 503)
            self.assertNotIn("secret-internal-error", result.text)

        def offline(request):
            raise httpx.ConnectError("secret-host", request=request)

        self.admin.transport = httpx.MockTransport(offline)
        result = await self.client.get("/connector/accounts")
        self.assertEqual(result.status_code, 503)
        self.assertNotIn("secret-host", result.text)

    async def test_duplicate_invalid_policy_injection_and_expired_qr(self):
        body = {"id": "synthetic", "label": "Synthetic"}
        await self.client.post("/connector/accounts", json=body)
        self.assertEqual((await self.client.post("/connector/accounts", json=body)).status_code, 409)
        self.assertEqual(
            (
                await self.client.patch(
                    "/connector/accounts/synthetic", json={"enabled": True, "listen_user_ids": ["arbitrary"]}
                )
            ).status_code,
            422,
        )
        self.bridge.get_qr_login.return_value = BridgeQrStatus(state="timeout")
        self.assertEqual(
            (await self.client.get("/connector/accounts/synthetic/qr")).json()["state"], "expired"
        )
        self.bridge.get_qr_login.return_value = BridgeQrStatus(state="declined")
        self.assertEqual((await self.client.get("/connector/accounts/synthetic/qr")).json()["state"], "error")

    async def test_owner_dm_route_is_allowlisted_user_only_and_durable_dedupe(self):
        await self.client.post("/connector/accounts", json={"id":"synthetic","label":"Synthetic"})
        await self.connector.state.service.bridge_event("synthetic",{"type":"credential_updated","credential":{"synthetic":"test-only"}})
        await self.connector.state.service._start_pending()
        channel=self.connector.state.service.personal_channel("synthetic")
        channel.send=AsyncMock()
        body={"delivery_id":"cnb-"+"d"*64,"thread_id":"owner1","text":"Synthetic private answer"}
        route="/accounts/synthetic/owner-dm-reply"
        with self.assertRaises(Exception):
            await self.admin.call(self.owner,"POST",route,body)
        channel.send.assert_not_awaited()
        await self.admin.call(self.owner,"PATCH","/accounts/synthetic",{"listen_user_ids":["owner1"],"allowlist":{"mode":"list","user_ids":["owner1"]}})
        for _ in range(2):
            self.assertEqual((await self.admin.call(self.owner,"POST",route,body))["status"],"provider_sent")
        channel.send.assert_awaited_once()
        self.assertEqual(channel.send.await_args.args[0].metadata["thread_type"],"user")
        with self.assertRaises(Exception):
            await self.admin.call(self.owner,"POST",route,{**body,"text":"Changed secret"})
        channel.send.side_effect=TimeoutError()
        for _ in range(2):
            self.assertEqual((await self.admin.call(self.owner,"POST",route,{**body,"delivery_id":"cnb-"+"e"*64}))["status"],"unknown")
        self.assertEqual(channel.send.await_count,2)

    async def test_group_discovery_strips_roster_and_direct_reply_dedupes(self):
        await self.client.post("/connector/accounts", json={"id": "synthetic", "label": "Synthetic"})
        await self.connector.state.service.bridge_event(
            "synthetic", {"type": "credential_updated", "credential": {"synthetic": "test-only"}}
        )
        await self.connector.state.service._start_pending()
        channel = self.connector.state.service.personal_channel("synthetic")
        channel._api.discover_groups = AsyncMock(
            return_value={
                "groups": [
                    {"thread_id": "g1", "name": "Synthetic group", "members": ["secret"], "phone": "secret"}
                ],
                "has_more": False,
            }
        )
        found = await self.client.get("/connector/accounts/synthetic/groups")
        self.assertEqual(found.status_code, 200, found.text)
        self.assertEqual(found.json()["groups"], [{"thread_id": "g1", "name": "Synthetic group"}])
        self.assertNotIn("secret", found.text)
        channel._api.group_members = AsyncMock(
            return_value={
                "people": [
                    {
                        "external_id": "synthetic-member",
                        "display_name": "Synthetic member",
                        "phone": "private-phone",
                        "raw_roster": "private-roster",
                    }
                ],
                "has_more": True,
            }
        )
        members = await self.client.get("/connector/accounts/synthetic/groups/g1/members?offset=50")
        self.assertEqual(members.status_code, 200, members.text)
        self.assertEqual(
            members.json(),
            {
                "people": [{"external_id": "synthetic-member", "display_name": "Synthetic member"}],
                "has_more": True,
            },
        )
        channel._api.group_members.assert_awaited_once_with("g1", 50)
        self.assertNotIn("private-", members.text)
        body = {"delivery_id": "cnb-" + "a" * 64, "thread_id": "g1", "text": "Approved public fact"}
        channel.send = AsyncMock()
        with self.assertRaises(Exception):
            await self.admin.call(self.owner, "POST", "/accounts/synthetic/scoped-reply", body)
        channel.send.assert_not_awaited()
        await self.admin.call(
            self.owner,
            "PATCH",
            "/accounts/synthetic",
            {
                "listen_group_ids": ["g1"],
                "respond_to_groups": True,
                "group_allowlist": {"mode": "list", "group_ids": ["g1"]},
            },
        )
        for _ in range(2):
            self.assertEqual(
                (await self.admin.call(self.owner, "POST", "/accounts/synthetic/scoped-reply", body))[
                    "status"
                ],
                "provider_sent",
            )
        channel.send.assert_awaited_once()
        sent = channel.send.await_args.args[0]
        self.assertEqual(sent.conversation_id, "g1")
        self.assertEqual(sent.metadata["thread_type"], "group")
        self.assertEqual(sent.text, "Approved public fact")
        channel.send.side_effect = TimeoutError()
        unknown = {**body, "delivery_id": "cnb-" + "b" * 64}
        for _ in range(2):
            self.assertEqual(
                (await self.admin.call(self.owner, "POST", "/accounts/synthetic/scoped-reply", unknown))[
                    "status"
                ],
                "unknown",
            )
        self.assertEqual(channel.send.await_count, 2)
