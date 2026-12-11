from __future__ import annotations

import json
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx
from connectors.plugin import ConnectorError, ConnectorsPlugin
from connectors.routes import connector_hook_routes
from connectors.signing import signed_headers
from fastapi import FastAPI

from agent_app.plugins.records import InMemoryPluginRecords


class ConnectorBoundary(unittest.IsolatedAsyncioTestCase):
    async def test_required_receiver_missing_fails_closed(self):
        ctx = SimpleNamespace(
            storage=InMemoryPluginRecords().storage("connectors"),
            config={"require_durable_ingress": True},
            use=lambda *args: None,
        )
        plugin = ConnectorsPlugin(ctx)
        self.assertTrue(plugin.requires_durable_ingress)
        with self.assertRaises(ConnectorError) as failed:
            await plugin.accept_durable(object())
        self.assertEqual(failed.exception.status, 503)

    async def test_legacy_profile_keeps_previous_dispatch(self):
        ctx = SimpleNamespace(storage=InMemoryPluginRecords().storage("connectors"), config={})
        plugin = ConnectorsPlugin(ctx)
        self.assertFalse(plugin.requires_durable_ingress)

    async def test_signed_observed_callback_does_not_ack_receiver_failure(self):
        key = "synthetic-test-connector-key"
        plugin = SimpleNamespace(
            key=AsyncMock(return_value=key),
            channel_of=lambda *args: object(),
            touch=AsyncMock(),
            requires_durable_ingress=True,
            accept_durable=AsyncMock(side_effect=RuntimeError("synthetic database outage")),
        )
        app = FastAPI()
        app.include_router(connector_hook_routes(plugin), prefix="/v1/hooks/connectors")
        path = "/v1/hooks/connectors/channels/zalo-test/observed"
        body = json.dumps(
            {
                "conversation_id": "test-group",
                "message_id": "m1",
                "text": "test evidence",
                "origin": "inbound",
                "is_group": True,
            }
        ).encode()
        headers = signed_headers(key, "zalo", "POST", path, body)
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app, raise_app_exceptions=False), base_url="http://test"
        ) as client:
            response = await client.post(path, content=body, headers=headers)
        self.assertEqual(response.status_code, 500)
        plugin.accept_durable.assert_awaited_once()

    async def test_invalid_signature_never_reaches_persistence(self):
        plugin = SimpleNamespace(key=AsyncMock(return_value="real-test-key"), accept_durable=AsyncMock())
        app = FastAPI()
        app.include_router(connector_hook_routes(plugin), prefix="/v1/hooks/connectors")
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:
            response = await client.post(
                "/v1/hooks/connectors/channels/zalo-test/observed", json={"text": "attack"}
            )
        self.assertEqual(response.status_code, 401)
        plugin.accept_durable.assert_not_awaited()
