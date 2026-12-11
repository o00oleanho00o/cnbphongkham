import json
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace

import httpx
import jwt
from cnb_assistant.connector_auth import AUDIENCE, ISSUER, ConnectorAdmin
from cnb_assistant.domain import ActorContext, CnbError

from agent_app.plugins.records import InMemoryPluginRecords


class StandaloneConnectorAuth(unittest.IsolatedAsyncioTestCase):
    def admin(self):
        ctx = SimpleNamespace(
            storage=InMemoryPluginRecords().storage("cnb_assistant"),
            encrypt=lambda value: "sealed:" + value,
            decrypt=lambda value: value.removeprefix("sealed:"),
            config={},
        )
        return ConnectorAdmin(ctx)

    async def test_standalone_public_key_verifies_short_owner_token(self):
        admin = self.admin()
        token = await admin.token(ActorContext("owner@example.test", "owner"))
        document = await admin.jwks()
        public = jwt.PyJWK.from_json(json.dumps(document["keys"][0])).key
        claims = jwt.decode(token, public, algorithms=["EdDSA"], audience=AUDIENCE, issuer=ISSUER)
        self.assertEqual(claims["scope"], "admin")
        self.assertEqual(claims["exp"] - claims["iat"], 60)
        self.assertNotIn("PRIVATE", json.dumps(document))

    async def test_customer_and_group_owner_cannot_obtain_admin_token(self):
        for actor in [ActorContext("customer", "customer"), ActorContext("owner", "owner", audience="group")]:
            with self.assertRaises(CnbError):
                await self.admin().token(actor)

    async def test_admin_adapter_off_without_profile_gate(self):
        with self.assertRaises(CnbError) as denied:
            await self.admin().call(ActorContext("owner", "owner"), "GET", "/accounts")
        self.assertEqual(denied.exception.status, 409)

    async def test_existing_connector_verifier_accepts_cnb_issuer_without_clinic(self):
        # Test-only import of the independent connector. Production services do not import each other.
        sys.path.insert(0, str(Path(__file__).parents[6] / "connectors/zalo/src"))
        from zalo_connector.auth import KeySet, StaffTokens

        admin = self.admin()
        document = await admin.jwks()
        transport = httpx.MockTransport(lambda request: httpx.Response(200, json=document))
        verifier = StaffTokens(
            ISSUER,
            AUDIENCE,
            "http://synthetic-jwks",
            keys=KeySet("http://synthetic-jwks", transport=transport),
        )
        token = await admin.token(ActorContext("owner@example.test", "owner"))
        self.assertEqual(await verifier.check(token), ("owner@example.test", True))
