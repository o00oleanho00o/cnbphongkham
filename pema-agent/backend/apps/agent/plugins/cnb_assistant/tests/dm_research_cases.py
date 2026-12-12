"""Owner DM creates a source-bound draft; Web consent alone starts public network activity."""

import asyncio
from unittest.mock import AsyncMock, patch

from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.memory import MemoryService
from cnb_assistant.owner_access import OwnerAccess
from cnb_assistant.owner_dm import OwnerDM
from cnb_assistant.research import PublicResearch
from cnb_assistant.tests.research_cases import search_page
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from agentcore.harness.model.scripted import ScriptedModel
from agentcore.harness.tools.builtin.netguard import Fetched


class DMResearchCases:
    async def test_dm_research_confirm_api_requires_owner_consent_and_rejects_body_forgery(self):
        import httpx
        from cnb_assistant.routes import routes
        from fastapi import FastAPI

        from agent_app.auth import ADMIN, CHAT, Principal

        _, row = await self.dm_research_make()
        app = FastAPI()

        @app.middleware("http")
        async def principal(request, call_next):
            token = request.headers.get("authorization")
            if token in {"Bearer owner", "Bearer spoof"}:
                request.state.principal = Principal(
                    self.owner.subject if token == "Bearer owner" else "spoof", frozenset({ADMIN, CHAT})
                )
            return await call_next(request)

        with patch("cnb_assistant.research.fetch", self.research_network):
            app.include_router(routes(self.plugin))
        path = f"/projects/{row['project_id']}/research/{row['id']}/confirm"
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://fixture") as client:
            self.assertEqual((await client.post(path, json=self.dm_research_values())).status_code, 401)
            self.assertEqual(
                (
                    await client.post(
                        path, headers={"Authorization": "Bearer spoof"}, json=self.dm_research_values()
                    )
                ).status_code,
                403,
            )
            headers = {"Authorization": "Bearer owner"}
            for values in (
                self.dm_research_values(confirm_public=False),
                self.dm_research_values(identity_id="forged"),
            ):
                self.assertEqual((await client.post(path, headers=headers, json=values)).status_code, 422)
            self.research_network.assert_not_awaited()
            response = await client.post(path, headers=headers, json=self.dm_research_values())
            self.assertEqual(response.status_code, 200, response.text)
            self.assertEqual(response.json()["status"], "ready")

    async def test_dm_research_revoke_during_network_discards_results(self):
        _, row = await self.dm_research_make()

        async def revoked(*args, **kwargs):
            self.plugin.ctx.config["owner_dm_enabled"] = False
            return search_page()

        self.research.fetcher = revoked
        with self.assertRaises(CnbError):
            await self.research.confirm(self.owner, row["project_id"], row["id"], self.dm_research_values())
        saved = (await self.dm_research_rows())[0]
        self.assertEqual(
            (saved["status"], saved["results"], saved["error_code"]), ("failed", [], "scope_changed")
        )

    async def test_dm_research_reduced_source_retention_is_checked_and_prune_cascades(self):
        event, row = await self.dm_research_make()
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_owner_dm SET retention_days=1 WHERE tenant_id=:tenant"),
                {"tenant": self.tenant},
            )
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET received_at=now()-interval '2 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        with self.assertRaises(CnbError):
            await self.research.detail(self.owner, row["project_id"], row["id"])
        await OwnerDM(self.plugin).prune()
        self.assertEqual(await self.dm_research_rows(), [])
        self.research_network.assert_not_awaited()

    async def dm_research_make(self, body="Tìm hiểu: PRIVATE_TOPIC_FOR_REVIEW"):
        await self.dm_enabled()
        self.plugin.ctx.config["public_research_enabled"] = True
        event = await self.dm_message(mid="synthetic-research-request", body=body)
        network = AsyncMock(return_value=search_page())
        model = ScriptedModel([])
        with patch("cnb_assistant.research.fetch", network):
            self.assertEqual((await OwnerDM(self.plugin).prepare_one(model=model))["status"], "prepared")
        network.assert_not_awaited()
        self.assertEqual(model.requests, [])
        row = (await self.dm_research_rows())[0]
        self.research = PublicResearch(self.plugin, fetcher=network)
        self.research_network = network
        return event, row

    async def dm_research_rows(self):
        return await self.plugin._all(
            "SELECT * FROM agent_rt.cnb_research WHERE tenant_id=:tenant AND agent=:agent", {}
        )

    @staticmethod
    def dm_research_values(**changes):
        return {"mode": "search", "query": "SYNTHETIC public method", "confirm_public": True, **changes}

    async def test_dm_research_draft_ack_atomic_replay_restart_and_no_model_or_network(self):
        event, row = await self.dm_research_make()
        self.assertEqual((row["status"], row["fetch_count"]), ("draft", 0))
        self.assertEqual(row["origin_event_id"], event["event_id"])
        self.assertIsNone(row["started_at"])
        detail = await self.research.detail(self.owner, row["project_id"], row["id"])
        self.assertEqual(detail["query"], "PRIVATE_TOPIC_FOR_REVIEW")
        self.assertEqual(detail["pages"], [])
        self.assertEqual((await OwnerDM(self.plugin).prepare_one())["status"], "prepared")
        sender = AsyncMock(return_value={"status": "provider_sent"})
        await OwnerDM(self.plugin).tick(send=sender)
        self.assertEqual(sender.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertIn("chưa truy cập Web", sender.await_args.args[0]["text"])
        await self.dm_message(mid="synthetic-research-request", body="Tìm hiểu: PRIVATE_TOPIC_FOR_REVIEW")
        self.assertEqual((await OwnerDM(self.plugin).tick(send=sender))["status"], "idle")
        self.assertEqual(len(await self.dm_research_rows()), 1)
        sender.assert_awaited_once()
        self.research_network.assert_not_awaited()

    async def test_dm_research_save_failure_rolls_back_draft_and_ack_then_recovers(self):
        await self.dm_enabled()
        self.plugin.ctx.config["public_research_enabled"] = True
        await self.dm_message(body="Tìm hiểu: SYNTHETIC method")
        original = self.plugin._audit

        async def fail_draft(conn, actor, action, kind, identity):
            if action == "research.drafted":
                raise RuntimeError("SYNTHETIC crash before ack")
            return await original(conn, actor, action, kind, identity)

        with patch.object(self.plugin, "_audit", side_effect=fail_draft), self.assertRaises(RuntimeError):
            await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([]))
        self.assertEqual(await self.dm_research_rows(), [])
        row = await OwnerDM(self.plugin).load()
        self.assertIsNone(row["prepared_text"])
        self.assertEqual(
            (await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([])))["status"], "prepared"
        )
        self.assertEqual(len(await self.dm_research_rows()), 1)

    async def test_dm_research_web_consent_edits_exact_query_and_confirmation_is_idempotent(self):
        _, row = await self.dm_research_make()
        pid, rid = row["project_id"], row["id"]
        with self.assertRaises(CnbError):
            await self.research.confirm(self.owner, pid, rid, self.dm_research_values(confirm_public=False))
        self.research_network.assert_not_awaited()
        values = self.dm_research_values()
        result = await self.research.confirm(self.owner, pid, rid, values)
        self.assertEqual(result["status"], "ready")
        self.assertEqual(self.research_network.await_args.kwargs["form"], {"q": values["query"], "b": ""})
        self.assertNotIn("PRIVATE_TOPIC", str(self.research_network.await_args))
        await self.research.confirm(self.owner, pid, rid, values)
        self.research_network.assert_awaited_once()
        with self.assertRaises(CnbError) as conflict:
            await self.research.confirm(self.owner, pid, rid, self.dm_research_values(query="Other query"))
        self.assertEqual(conflict.exception.status, 409)

    async def test_dm_research_confirm_long_lived_draft_uses_actual_start_time(self):
        _, row = await self.dm_research_make()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_research SET created_at=now()-interval '1 hour' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": row["id"]},
            )

        async def fetch_and_cleanup(*args, **kwargs):
            await self.research.expire()
            return search_page()

        self.research.fetcher = fetch_and_cleanup
        result = await self.research.confirm(
            self.owner, row["project_id"], row["id"], self.dm_research_values()
        )
        self.assertEqual(result["status"], "ready")
        self.assertGreater(result["started_at"], result["created_at"])

    async def test_dm_research_revocation_blocks_list_detail_confirm_read_and_source_save(self):
        _, row = await self.dm_research_make()
        pid, rid = row["project_id"], row["id"]
        await self.research.confirm(self.owner, pid, rid, self.dm_research_values())
        self.research_network.return_value = Fetched(
            "https://public.example/page-0", 200, "text/plain", b"SYNTHETIC public method", False
        )
        detail = await self.research.read(
            self.owner, pid, rid, "https://public.example/page-0", confirm_public=True
        )
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(enabled=False, revision=1)
            )
        self.assertEqual((await self.research.history(self.owner, pid))["items"], [])
        for action in (
            self.research.detail(self.owner, pid, rid),
            self.research.confirm(self.owner, pid, rid, self.dm_research_values()),
            self.research.read(self.owner, pid, rid, "https://public.example/page-0", confirm_public=True),
            self.research.save_source(self.owner, pid, rid, detail["pages"][0]["id"]),
        ):
            with self.assertRaises(CnbError):
                await action
        self.assertEqual(self.research_network.await_count, 2)

    async def test_dm_research_source_hash_scope_and_feature_changes_are_fail_closed(self):
        event, row = await self.dm_research_make()
        pid, rid = row["project_id"], row["id"]
        with self.assertRaises(CnbError):
            await self.research.detail(ActorContext("spoof", "owner"), pid, rid)
        with self.assertRaises(CnbError):
            await self.research.detail(self.owner, self.project["id"], rid)
        self.plugin.ctx.config["owner_dm_enabled"] = False
        self.assertEqual((await self.research.history(self.owner, pid))["items"], [])
        with self.assertRaises(CnbError):
            await self.research.confirm(self.owner, pid, rid, self.dm_research_values())
        self.plugin.ctx.config["owner_dm_enabled"] = True
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET body='CHANGED_SOURCE' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        self.assertEqual((await self.research.history(self.owner, pid))["items"], [])
        with self.assertRaises(CnbError):
            await self.research.detail(self.owner, pid, rid)
        self.research_network.assert_not_awaited()

    async def test_dm_research_source_delete_cascades_but_explicit_independent_web_source_survives(self):
        event, row = await self.dm_research_make()
        pid, rid = row["project_id"], row["id"]
        self.research_network.return_value = Fetched(
            "https://public.example/reference", 200, "text/plain", b"SYNTHETIC public source", False
        )
        result = await self.research.confirm(
            self.owner,
            pid,
            rid,
            self.dm_research_values(mode="url", query="https://public.example/reference"),
        )
        saved = await self.research.save_source(self.owner, pid, rid, result["pages"][0]["id"])
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        self.assertEqual(await self.dm_research_rows(), [])
        source = await MemoryService(self.plugin).source(self.owner, pid, saved["source_id"])
        self.assertNotIn("PRIVATE_TOPIC_FOR_REVIEW", source["body"])
        self.assertIn("https://public.example/reference", source["body"])

    async def test_dm_research_expiry_partial_origin_and_budget_never_trigger_network(self):
        _, row = await self.dm_research_make()
        with self.assertRaises(IntegrityError):
            async with self.engine.begin() as conn:
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_research SET origin_content_hash=NULL WHERE tenant_id=:tenant AND id=:id"
                    ),
                    {"tenant": self.tenant, "id": row["id"]},
                )
        async with self.engine.begin() as conn:
            for _ in range(20):
                await self.plugin._audit(conn, self.owner, "research.started", "research", "synthetic-budget")
        with self.assertRaises(CnbError) as exhausted:
            await self.research.confirm(self.owner, row["project_id"], row["id"], self.dm_research_values())
        self.assertEqual(exhausted.exception.status, 429)
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_research SET origin_retain_until=now()-interval '1 second' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": row["id"]},
            )
        await self.research.expire()
        self.assertEqual(await self.dm_research_rows(), [])
        self.research_network.assert_not_awaited()

    async def test_dm_research_concurrent_confirm_sends_one_query(self):
        _, row = await self.dm_research_make()
        entered, released = asyncio.Event(), asyncio.Event()

        async def delayed(*args, **kwargs):
            entered.set()
            await released.wait()
            return search_page()

        self.research.fetcher = AsyncMock(side_effect=delayed)
        first = asyncio.create_task(
            self.research.confirm(self.owner, row["project_id"], row["id"], self.dm_research_values())
        )
        await asyncio.wait_for(entered.wait(), 10)
        try:
            again = await self.research.confirm(
                self.owner, row["project_id"], row["id"], self.dm_research_values()
            )
            self.assertEqual(again["status"], "searching")
        finally:
            released.set()
            await first
        self.research.fetcher.assert_awaited_once()
