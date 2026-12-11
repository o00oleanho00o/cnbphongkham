"""Private owner journeys mixed into the disposable PostgreSQL integration fixture."""

import asyncio
from unittest.mock import AsyncMock, patch

from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.memory import MemoryService
from cnb_assistant.owner_access import OwnerAccess
from cnb_assistant.owner_dm import OwnerDM
from cnb_assistant.people import PeopleService
from sqlalchemy import text

from agentcore.channels import InboundMessage
from agentcore.harness.model.scripted import ScriptedModel, calls, reply, tool_call


class OwnerDMCases:
    async def test_dm_expiry_turns_capture_off_and_resyncs_connector(self):
        await self.dm_enabled()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_owner_dm SET expires_at=now()-interval '1 second' WHERE tenant_id=:tenant"
                ),
                {"tenant": self.tenant},
            )
        sync = AsyncMock()
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=sync):
            await OwnerDM(self.plugin).prune()
        sync.assert_awaited_once()
        self.assertFalse((await OwnerAccess(self.plugin).policies(self.owner))["identities"][0]["enabled"])

    async def test_dm_grant_duration_roundtrips_without_resetting_to_default(self):
        self.plugin.ctx.config = {"owner_dm_enabled": True}
        identity = await self.verified_group_owner()
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, identity["id"], self.dm_values(expires_days=7, retention_days=14)
            )
            policy = (await OwnerAccess(self.plugin).policies(self.owner))["identities"][0]
            self.assertEqual(policy["expires_days"], 7)
            self.assertEqual(policy["retention_days"], 14)
            await OwnerAccess(self.plugin).configure(
                self.owner, identity["id"], self.dm_values(enabled=False, revision=1)
            )
        disabled = (await OwnerAccess(self.plugin).policies(self.owner))["identities"][0]
        self.assertEqual(disabled["expires_at"], policy["expires_at"])
        self.assertEqual(disabled["retention_days"], 14)

    async def test_dm_intake_does_not_create_customer_request_or_duplicate_owner_work(self):
        from cnb_assistant.intake import IntakeService

        await self.dm_enabled()
        await self.dm_message(body="Cần kiểm tra tiến độ dự án")
        result = await IntakeService(self.plugin).process_one()
        self.assertEqual(result["kind"], "private_owner_turn")
        self.assertEqual(await self.plugin.tasks(self.owner), [])

    async def dm_enabled(self):
        self.plugin.ctx.config = {"owner_dm_enabled": True}
        identity = await self.verified_group_owner()
        self.dm_identity = identity
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(self.owner, identity["id"], self.dm_values())
        return identity

    @staticmethod
    def dm_values(**changes):
        return {
            "enabled": True,
            "revision": 0,
            "confirm_private_access": True,
            "retention_days": 30,
            "expires_days": 30,
            **changes,
        }

    async def dm_message(self, mid="dm-one", body="Xin chào", sender="synthetic-owner", channel="zalo-test"):
        return await self.plugin.accept(
            InboundMessage(channel, "synthetic-owner", sender, mid, body, {"thread_type": "user"})
        )

    async def test_dm_identity_does_not_imply_consent_or_ingestion(self):
        identity = await self.verified_group_owner()
        self.assertEqual((await OwnerAccess(self.plugin).policies(self.owner))["identities"][0]["expires_days"],30)
        self.assertFalse((await self.dm_message())["accepted"])
        self.plugin.ctx.config = {"owner_dm_enabled": True}
        with self.assertRaises(CnbError):
            await OwnerAccess(self.plugin).configure(
                self.owner, identity["id"], self.dm_values(confirm_private_access=False)
            )
        with self.assertRaises(CnbError):
            await OwnerAccess(self.plugin).configure(
                ActorContext("another", "owner"), identity["id"], self.dm_values()
            )
        with self.assertRaises(CnbError):
            await OwnerAccess(self.plugin).policies(ActorContext("customer", "customer"))
        self.assertEqual(
            await self.plugin._all(
                "SELECT id FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent", {}
            ),
            [],
        )

    async def test_dm_correct_uid_namespace_and_expiry_are_required_before_persist(self):
        await self.dm_enabled()
        self.assertFalse((await self.dm_message(sender="spoof"))["accepted"])
        self.assertFalse((await self.dm_message(channel="zalo-other"))["accepted"])
        policy = await self.plugin.connector_listen_policy(self.owner, "test")
        self.assertEqual(policy["allowlist"]["user_ids"], ["synthetic-owner"])
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_owner_dm SET expires_at=now()-interval '1 second' WHERE tenant_id=:tenant"
                ),
                {"tenant": self.tenant},
            )
        self.assertFalse((await self.dm_message())["accepted"])
        self.assertEqual(
            (await self.plugin.connector_listen_policy(self.owner, "test"))["listen_user_ids"], []
        )

    async def test_dm_private_model_reads_multiple_projects_and_has_no_send_tool(self):
        await self.dm_enabled()
        other = await self.plugin.create_project(
            self.owner, {"title": "Synthetic second project", "retention_days": 30}
        )
        for pid in (self.project["id"], other["id"]):
            await self.plugin.source(
                self.owner,
                {"project_id": pid, "title": "Synthetic meeting", "body": "Đề xuất đối soát kho chưa chốt."},
            )
        await self.dm_message(body="Các dự án thế nào?")
        model = ScriptedModel(
            [
                calls(tool_call("cnb_projects", {})),
                calls(tool_call("cnb_search", {"query": "kho"})),
                reply("Hai dự án có đề xuất đối soát chưa chốt."),
            ]
        )
        sent = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual((await OwnerDM(self.plugin).tick(model=model, send=sent))["status"], "provider_sent")
        tools = {t.name for t in model.requests[0].tools}
        self.assertEqual(tools, {"cnb_projects", "cnb_search", "cnb_work", "cnb_read_source", "cnb_project_brief"})
        rows = await self.plugin._all(
            "SELECT citations FROM agent_rt.cnb_owner_dm_reply WHERE tenant_id=:tenant AND agent=:agent", {}
        )
        self.assertEqual({c["project_id"] for c in rows[0]["citations"]}, {self.project["id"], other["id"]})
        self.assertEqual(sent.await_args.args[0]["thread_id"], "synthetic-owner")

    async def test_dm_calendar_is_durable_once_and_does_not_schedule_notifications(self):
        await self.dm_enabled()
        await self.dm_message(body="lên lịch ngày mai kiểm thử lúc 9h cho tôi")
        worker = OwnerDM(self.plugin)
        self.assertEqual((await worker.prepare_one(model=ScriptedModel([])))["status"], "prepared")
        self.assertEqual(len(await self.plugin.tasks(self.owner)), 1)
        sent = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual(
            (await OwnerDM(self.plugin).tick(model=ScriptedModel([]), send=sent))["status"], "provider_sent"
        )
        self.assertIn("chưa được bật", sent.await_args.args[0]["text"])
        self.assertIn("Cá nhân", sent.await_args.args[0]["text"])
        await self.dm_message(body="lên lịch ngày mai kiểm thử lúc 9h cho tôi")
        self.assertEqual((await worker.tick(send=sent))["status"], "idle")
        self.assertEqual(len(await self.plugin.tasks(self.owner)), 1)
        sent.assert_awaited_once()

    async def test_dm_disable_cancels_prepared_and_stale_edit_rolls_back(self):
        identity = await self.dm_enabled()
        event = await self.dm_message()
        worker = OwnerDM(self.plugin)
        await worker.prepare_one(model=ScriptedModel([reply("Private hello")]))
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            with self.assertRaises(CnbError):
                await OwnerAccess(self.plugin).configure(
                    self.owner, identity["id"], self.dm_values(revision=0, enabled=False)
                )
            await OwnerAccess(self.plugin).configure(
                self.owner, identity["id"], self.dm_values(revision=1, enabled=False)
            )
        sent = AsyncMock()
        self.assertEqual((await worker.deliver(event["event_id"], send=sent))["status"], "idle")
        self.assertFalse((await self.dm_message(mid="after-disable"))["accepted"])
        sent.assert_not_awaited()

    async def test_dm_owner_revoke_during_model_prevents_sending_private_answer(self):
        identity = await self.dm_enabled()
        await self.dm_message()

        async def revoked(*args, **kwargs):
            await PeopleService(self.plugin).revoke(self.owner, identity["id"], 1)
            return {"text": "Synthetic secret must never send", "citations": []}

        sent = AsyncMock()
        with patch("cnb_assistant.owner_dm.OwnerChat.chat", side_effect=revoked):
            self.assertEqual((await OwnerDM(self.plugin).tick(send=sent))["status"], "canceled")
        self.assertFalse((await self.dm_message(mid="after-revoke"))["accepted"])
        sent.assert_not_awaited()

    async def test_dm_source_deletion_redacts_followup_and_cancels_prepared(self):
        await self.dm_enabled()
        source = await self.plugin.source(
            self.owner,
            {
                "project_id": self.project["id"],
                "title": "Synthetic source",
                "body": "Synthetic private warehouse fact",
            },
        )
        first = await self.dm_message(body="Tìm kho")
        model = ScriptedModel(
            [
                calls(tool_call("cnb_search", {"query": "warehouse", "project_id": self.project["id"]})),
                reply("Synthetic warehouse reference."),
            ]
        )
        sent = AsyncMock(return_value={"status": "provider_sent"})
        worker = OwnerDM(self.plugin)
        await worker.tick(model=model, send=sent)
        second = await self.dm_message(mid="followup", body="Nói rõ hơn")
        await worker.prepare_one(model=ScriptedModel([reply("Synthetic followup from history")]))
        await MemoryService(self.plugin).delete_source(self.owner, self.project["id"], source["id"], 1)
        self.assertEqual((await worker.deliver(second["event_id"], send=sent))["status"], "idle")
        rows = await self.plugin._all(
            "SELECT prepared_text,citations,status FROM agent_rt.cnb_owner_dm_reply WHERE tenant_id=:tenant AND agent=:agent",
            {},
        )
        self.assertEqual(len(rows), 2)
        self.assertTrue(all(r["prepared_text"] is None and r["citations"] == [] for r in rows))
        events = await self.plugin._all(
            "SELECT body FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent AND id=:id",
            {"id": first["event_id"]},
        )
        self.assertEqual(events[0]["body"], "")
        sent.assert_awaited_once()

    async def test_dm_worker_lock_prevents_duplicate_parallel_turns_and_unknown_retry(self):
        await self.dm_enabled()
        await self.dm_message()
        entered = asyncio.Event()
        release = asyncio.Event()

        async def delayed(*args, **kwargs):
            entered.set()
            await release.wait()
            return {"text": "Synthetic reply", "citations": []}

        sent = AsyncMock(side_effect=TimeoutError("Synthetic provider uncertainty"))
        with patch("cnb_assistant.owner_dm.OwnerChat.chat", side_effect=delayed):
            one = asyncio.create_task(OwnerDM(self.plugin).tick(send=sent))
            await asyncio.wait_for(entered.wait(), 5)
            self.assertEqual((await OwnerDM(self.plugin).tick(send=sent))["status"], "busy")
            release.set()
            self.assertEqual((await one)["status"], "unknown")
        self.assertEqual((await OwnerDM(self.plugin).tick(send=sent))["status"], "idle")
        sent.assert_awaited_once()

    async def test_dm_retention_removes_only_expired_private_events(self):
        await self.dm_enabled()
        old = await self.dm_message(mid="old")
        fresh = await self.dm_message(mid="fresh")
        await self.conversation()
        other = await self.fixture_event("unrelated")
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET received_at=now()-interval '40 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": old["event_id"]},
            )
        await OwnerDM(self.plugin).prune()
        rows = await self.plugin._all(
            "SELECT id FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent", {}
        )
        self.assertEqual({r["id"] for r in rows}, {fresh["event_id"], other["event_id"]})

    async def test_dm_group_announcement_cannot_route_or_read_private_memory(self):
        await self.dm_enabled()
        await self.dm_message(body="nhắc lên nhóm Synthetic group mai9h họp")
        sent = AsyncMock(return_value={"status": "provider_sent"})
        await OwnerDM(self.plugin).tick(model=ScriptedModel([]), send=sent)
        self.assertEqual(sent.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertIn("chưa gửi sang nhóm", sent.await_args.args[0]["text"])
