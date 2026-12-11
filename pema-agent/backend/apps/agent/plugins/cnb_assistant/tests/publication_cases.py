"""One-off reviewed publication through real disposable PostgreSQL; no live Zalo."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
from cnb_assistant.assistant_profile import DEFAULTS, AssistantProfile
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.group_replies import GroupReplies
from cnb_assistant.owner_access import OwnerAccess
from cnb_assistant.owner_dm import OwnerDM
from cnb_assistant.publications import Publications, PublicationWorker
from cnb_assistant.routes import routes
from fastapi import FastAPI
from sqlalchemy import text

from agent_app.auth import ADMIN, CHAT, Principal
from agentcore.harness.model.scripted import ScriptedModel, reply


class PublicationCases:
    async def publication_ready(self, *, dm=False):
        mapping = await self.group_policy(title="AgentTest")
        if dm:
            await self.dm_enabled()
        self.plugin.ctx.config.update(publications_enabled=True, group_replies_enabled=True)
        await PublicationWorker(self.plugin).metadata()
        return mapping

    async def publication_draft(self, *, key="synthetic-publication", body="SYNTHETIC literal content"):
        service = Publications(self.plugin)
        targets = await service.targets(self.owner)
        return await service.create(
            self.owner, {"conversation_id": targets[0]["id"], "public_text": body, "request_key": key}
        )

    async def publication_approve(self, made, *, service=None, revision=1):
        service = service or Publications(self.plugin)
        shown = await service.preview(self.owner, made["id"], revision)
        values = {
            "revision": shown["revision"],
            "review_digest": shown["review_digest"],
            "confirm_all_members": True,
        }
        result = await service.approve(self.owner, made["id"], values)
        return shown, values, result

    async def test_publication_dm_creates_only_literal_draft_and_private_ack_not_group_send(self):
        await self.publication_ready(dm=True)
        await AssistantProfile(self.plugin).save(
            self.owner, {**DEFAULTS, "private_context": "PRIVATE-NOT-FOR-GROUP"}
        )
        event = await self.dm_message(body="Nhắc lên nhóm AgentTest: SYNTHETIC literal content")
        sender = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual(
            (await OwnerDM(self.plugin).tick(model=ScriptedModel([]), send=sender))["status"], "provider_sent"
        )
        self.assertEqual(sender.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertIn("chưa gửi lên nhóm", sender.await_args.args[0]["text"])
        rows = (await Publications(self.plugin).list(self.owner))["items"]
        self.assertEqual(
            [(r["status"], r["public_text"], r["origin_event_id"]) for r in rows],
            [("draft", "SYNTHETIC literal content", event["event_id"])],
        )
        self.assertNotIn("PRIVATE-NOT-FOR-GROUP", str(rows))
        groups = AsyncMock()
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=groups))["status"], "idle")
        groups.assert_not_awaited()
        await self.dm_message(body="Nhắc lên nhóm AgentTest: SYNTHETIC literal content")
        self.assertEqual(len((await Publications(self.plugin).list(self.owner))["items"]), 1)
        self.assertEqual((await OwnerDM(self.plugin).tick(send=sender))["status"], "idle")
        await self.dm_message(mid="follow-after-publication", body="Xin chào")

        def no_private_forward(request):
            self.assertNotIn("SYNTHETIC literal content", request.model_dump_json())
            return reply("Chào bạn")

        await OwnerDM(self.plugin).tick(model=ScriptedModel([no_private_forward]), send=sender)

    async def test_publication_exact_preview_approval_restart_and_dedupe_sends_one_group_message(self):
        await self.publication_ready()
        made = await self.publication_draft()
        shown, values, approved = await self.publication_approve(made)
        self.assertEqual(approved["status"], "queued")
        self.assertEqual(shown["preview"]["thread_id"], "synthetic-group")
        self.assertTrue(
            (await Publications(self.plugin).approve(self.owner, made["id"], values))["duplicate"]
        )

        async def actual_send(body):
            async with self.engine.connect() as conn:
                state = (
                    await conn.execute(
                        text(
                            "SELECT status FROM agent_rt.cnb_publication WHERE tenant_id=:tenant AND id=:id"
                        ),
                        {"tenant": self.tenant, "id": made["id"]},
                    )
                ).scalar_one()
            self.assertEqual(state, "sending")
            self.assertEqual(body["thread_id"], "synthetic-group")
            self.assertEqual(body["text"], "SYNTHETIC literal content")
            return {"status": "provider_sent"}

        sender = AsyncMock(side_effect=actual_send)
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "provider_sent")
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "idle")
        self.assertTrue(
            (await Publications(self.plugin).approve(self.owner, made["id"], values))["duplicate"]
        )
        sender.assert_awaited_once()

    async def test_publication_concurrent_create_and_workers_do_not_duplicate(self):
        await self.publication_ready()
        one, two = await asyncio.gather(self.publication_draft(), self.publication_draft())
        self.assertEqual(one["id"], two["id"])
        await self.publication_approve(one)
        started = asyncio.Event()
        finish = asyncio.Event()

        async def paused(body):
            started.set()
            await finish.wait()
            return {"status": "provider_sent"}

        sender = AsyncMock(side_effect=paused)
        first = asyncio.create_task(PublicationWorker(self.plugin).tick(send=sender))
        await asyncio.wait_for(started.wait(), 5)
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "busy")
        finish.set()
        self.assertEqual((await first)["status"], "provider_sent")
        sender.assert_awaited_once()

    async def test_publication_stale_preview_edit_policy_and_false_audience_consent_are_blocked(self):
        mapping = await self.publication_ready()
        made = await self.publication_draft()
        service = Publications(self.plugin)
        shown = await service.preview(self.owner, made["id"], 1)
        values = {
            "revision": shown["revision"],
            "review_digest": shown["review_digest"],
            "confirm_all_members": False,
        }
        with self.assertRaises(CnbError):
            await service.approve(self.owner, made["id"], values)
        await service.edit(
            self.owner,
            made["id"],
            {"revision": 2, "conversation_id": mapping["id"], "public_text": "SYNTHETIC changed"},
        )
        with self.assertRaises(CnbError):
            await service.approve(self.owner, made["id"], {**values, "confirm_all_members": True})
        shown = await service.preview(self.owner, made["id"], 3)
        await self.group_policy("off", revision=mapping["revision"], title="AgentTest")
        with self.assertRaises(CnbError):
            await service.approve(
                self.owner,
                made["id"],
                {
                    "revision": shown["revision"],
                    "review_digest": shown["review_digest"],
                    "confirm_all_members": True,
                },
            )

    async def test_publication_group_revoke_or_project_change_before_send_blocks_queue(self):
        mapping = await self.publication_ready()
        made = await self.publication_draft()
        await self.publication_approve(made)
        await self.group_policy("off", revision=mapping["revision"], title="AgentTest")
        self.plugin.ctx.config["publications_enabled"] = True
        sender = AsyncMock()
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "idle")
        self.assertEqual((await Publications(self.plugin).list(self.owner))["items"][0]["status"], "canceled")
        sender.assert_not_awaited()

    async def test_publication_project_archive_or_revoke_between_stage_and_send_blocks_delivery(self):
        mapping = await self.publication_ready()
        made = await self.publication_draft()
        await self.publication_approve(made)
        worker = PublicationWorker(self.plugin)
        self.assertEqual((await worker.stage(made["id"], self.owner))["status"], "sending")
        await self.group_policy("off", revision=mapping["revision"], title="AgentTest")
        sender = AsyncMock()
        self.assertEqual((await worker.deliver(made["id"], self.owner, send=sender))["status"], "canceled")
        sender.assert_not_awaited()

    async def test_publication_project_archive_before_dispatch_cancels(self):
        await self.publication_ready()
        made = await self.publication_draft()
        await self.publication_approve(made)
        await self.archive_brief_project(self.project)
        sender = AsyncMock()
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "idle")
        self.assertEqual((await Publications(self.plugin).list(self.owner))["items"][0]["status"], "canceled")
        sender.assert_not_awaited()

    async def test_publication_retention_redacts_payload_preserving_sent_outcome(self):
        await self.publication_ready()
        made = await self.publication_draft()
        await self.publication_approve(made)
        sender = AsyncMock(return_value={"status": "provider_sent"})
        await PublicationWorker(self.plugin).tick(send=sender)
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_publication SET retain_until=now()-interval '1 second' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": made["id"]},
            )
        self.assertEqual((await Publications(self.plugin).list(self.owner))["items"], [])
        await PublicationWorker(self.plugin).tick(send=sender)
        row = (
            await self.plugin._all(
                "SELECT status,public_text,preview FROM agent_rt.cnb_publication WHERE tenant_id=:tenant AND agent=:agent AND id=:id",
                {"id": made["id"]},
            )
        )[0]
        self.assertEqual(row, {"status": "provider_sent", "public_text": "", "preview": {}})
        sender.assert_awaited_once()

    async def test_publication_private_revoke_and_source_retention_cancel_or_remove_draft(self):
        await self.publication_ready(dm=True)
        event = await self.dm_message(body="Nhắc lên nhóm AgentTest: SYNTHETIC only")
        await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([]))
        made = (await Publications(self.plugin).list(self.owner))["items"][0]
        await self.publication_approve(made)
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(revision=1, enabled=False)
            )
        sender = AsyncMock()
        await PublicationWorker(self.plugin).tick(send=sender)
        self.assertEqual((await Publications(self.plugin).list(self.owner))["items"][0]["status"], "canceled")
        sender.assert_not_awaited()
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        self.assertEqual((await Publications(self.plugin).list(self.owner))["items"], [])

    async def test_publication_unknown_and_interrupted_sending_are_not_retried(self):
        await self.publication_ready()
        made = await self.publication_draft()
        await self.publication_approve(made)
        sender = AsyncMock(side_effect=TimeoutError())
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "unknown")
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "idle")
        sender.assert_awaited_once()
        other = await self.publication_draft(key="second-publication")
        await self.publication_approve(other)
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_publication SET status='sending' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": other["id"]},
            )
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "idle")
        self.assertTrue(
            all(r["status"] == "unknown" for r in (await Publications(self.plugin).list(self.owner))["items"])
        )

    async def test_publication_approval_expiry_and_runtime_health_do_not_claim_sent(self):
        await self.publication_ready()
        made = await self.publication_draft()
        shown = await Publications(self.plugin).preview(self.owner, made["id"], 1)
        stale = Publications(self.plugin, clock=lambda: datetime.now(UTC) + timedelta(minutes=16))
        with self.assertRaises(CnbError):
            await stale.approve(
                self.owner,
                made["id"],
                {"revision": 2, "review_digest": shown["review_digest"], "confirm_all_members": True},
            )
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_publication_runtime SET last_tick_at=now()-interval '2 minutes' WHERE tenant_id=:tenant"
                ),
                {"tenant": self.tenant},
            )
        with self.assertRaises(CnbError):
            await Publications(self.plugin).approve(
                self.owner,
                made["id"],
                {"revision": 2, "review_digest": shown["review_digest"], "confirm_all_members": True},
            )
        await PublicationWorker(self.plugin).metadata()
        await Publications(self.plugin).approve(
            self.owner,
            made["id"],
            {"revision": 2, "review_digest": shown["review_digest"], "confirm_all_members": True},
        )
        sender = AsyncMock()
        self.assertEqual(
            (
                await PublicationWorker(
                    self.plugin, clock=lambda: datetime.now(UTC) + timedelta(minutes=3)
                ).tick(send=sender)
            )["status"],
            "idle",
        )
        self.assertEqual((await Publications(self.plugin).list(self.owner))["items"][0]["status"], "expired")
        sender.assert_not_awaited()

    async def test_publication_cancel_is_revision_checked_and_cannot_recall_sent(self):
        await self.publication_ready()
        made = await self.publication_draft()
        service = Publications(self.plugin)
        with self.assertRaises(CnbError):
            await service.cancel(self.owner, made["id"], 2)
        self.assertEqual((await service.cancel(self.owner, made["id"], 1))["status"], "canceled")
        sender = AsyncMock()
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "idle")
        sender.assert_not_awaited()

    async def test_publication_private_scope_dm_destination_and_unauthorized_http_are_denied(self):
        await self.publication_ready(dm=True)
        await AssistantProfile(self.plugin).save(self.owner, dict(DEFAULTS))
        service = Publications(self.plugin)
        made = await self.publication_draft()
        for actor in [ActorContext("spoof", "customer"), ActorContext("other", "owner")]:
            with self.assertRaises(CnbError):
                await service.list(actor)
        private = (
            await self.plugin._all(
                "SELECT conversation_id FROM agent_rt.cnb_owner_dm WHERE tenant_id=:tenant AND agent=:agent",
                {},
            )
        )[0]
        with self.assertRaises(CnbError):
            await service.create(
                self.owner,
                {
                    "conversation_id": private["conversation_id"],
                    "public_text": "SYNTHETIC",
                    "request_key": "wrong-destination",
                },
            )
        app = FastAPI()

        @app.middleware("http")
        async def auth(request, call_next):
            token = request.headers.get("Authorization", "")
            if token:
                request.state.principal = Principal(
                    self.owner.subject, frozenset({CHAT if token == "customer" else ADMIN})
                )
            return await call_next(request)

        app.include_router(routes(self.plugin))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://synthetic"
        ) as client:
            for path in ["/publications", "/publications/targets"]:
                self.assertEqual((await client.get(path)).status_code, 401)
                self.assertEqual(
                    (await client.get(path, headers={"Authorization": "customer"})).status_code, 401
                )
            self.assertEqual(
                (
                    await client.post(
                        "/publications/" + made["id"] + "/approve",
                        json={
                            "revision": 1,
                            "review_digest": "a" * 64,
                            "confirm_all_members": True,
                            "thread_id": "spoof",
                        },
                        headers={"Authorization": "owner"},
                    )
                ).status_code,
                422,
            )

    async def test_publication_and_group_replies_share_flood_guard(self):
        await self.publication_ready()
        made = await self.publication_draft()
        await self.publication_approve(made)
        sender = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "provider_sent")
        await self.queued_group_question()
        self.assertEqual(
            (
                await GroupReplies(self.plugin).tick(
                    model=ScriptedModel([reply('{"lines":[0]}')]), send=sender
                )
            )["status"],
            "deferred",
        )
        sender.assert_awaited_once()

    async def test_publication_feature_flag_registers_worker_only_when_enabled(self):
        from types import SimpleNamespace

        from cnb_assistant import register

        registered = []
        ctx = SimpleNamespace(
            database=self.plugin.db,
            config={"publications_enabled": True},
            provide=lambda *args: None,
            register_routes=lambda *args, **kwargs: None,
            register_job=lambda name, handler: registered.append(name),
        )
        register(ctx)
        self.assertEqual(registered, ["publications"])
        self.assertEqual((await PublicationWorker(self.plugin).tick())["status"], "disabled")
