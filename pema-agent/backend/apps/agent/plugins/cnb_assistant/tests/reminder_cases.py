import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.owner_access import OwnerAccess
from cnb_assistant.owner_dm import OwnerDM
from cnb_assistant.people import PeopleService
from cnb_assistant.reminders import ReminderService, ReminderWorker
from sqlalchemy import text

from agentcore.harness.model.scripted import ScriptedModel


class ReminderCases:
    async def test_reminder_runtime_failure_is_visible_and_blocks_new_promises(self):
        self.reminders_on()
        worker = ReminderWorker(self.plugin)
        with patch.object(
            worker, "tick", side_effect=RuntimeError("Synthetic private error must be redacted")
        ):
            with self.assertRaisesRegex(RuntimeError, "^CNB reminder worker stopped"):
                await worker.run()
        service = ReminderService(self.plugin)
        runtime = (await service.list(self.owner))["runtime"]
        self.assertEqual(runtime["last_error_code"], "worker_failed")
        self.assertNotIn("Synthetic private", str(runtime))
        with self.assertRaises(CnbError):
            await service.create(self.owner, self.reminder_values())
        self.assertEqual((await worker.tick())["status"], "idle")
        self.assertIsNone((await service.list(self.owner))["runtime"]["last_error_code"])

    async def test_reminder_http_auth_schema_and_server_derived_owner(self):
        import httpx
        from cnb_assistant.routes import routes
        from fastapi import FastAPI

        from agent_app.auth import ADMIN, CHAT, Principal

        await self.dm_enabled()
        self.reminders_on()
        app = FastAPI()

        @app.middleware("http")
        async def principal(request, call_next):
            token = request.headers.get("Authorization", "")
            if token:
                request.state.principal = Principal(
                    self.owner.subject if token != "other" else "other",
                    frozenset({CHAT if token == "customer" else ADMIN}),
                )
            return await call_next(request)

        app.include_router(routes(self.plugin))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://synthetic"
        ) as client:
            self.assertEqual((await client.get("/reminders")).status_code, 401)
            self.assertEqual(
                (await client.get("/reminders", headers={"Authorization": "customer"})).status_code, 401
            )
            self.assertEqual(
                (await client.get("/reminders", headers={"Authorization": "other"})).status_code, 403
            )
            values = self.reminder_values()
            values["remind_at"] = values["remind_at"].isoformat()
            for change in ({"route": "group"}, {"owner_subject": "spoof"}, {"thread_id": "group1"}):
                self.assertEqual(
                    (
                        await client.post(
                            "/reminders", json={**values, **change}, headers={"Authorization": "owner"}
                        )
                    ).status_code,
                    422,
                )
            created = await client.post("/reminders", json=values, headers={"Authorization": "owner"})
            self.assertEqual(created.status_code, 201, created.text)
            receipt = created.json()
            self.assertEqual(
                (
                    await client.post(
                        "/reminders/" + receipt["id"] + "/cancel",
                        json={"revision": 1},
                        headers={"Authorization": "owner"},
                    )
                ).status_code,
                200,
            )

    async def test_reminder_owner_group_request_uses_only_private_owner_route(self):
        from cnb_assistant.group_replies import GroupReplies

        identity = await self.dm_enabled()
        await self.group_policy()
        self.plugin.ctx.config["owner_dm_enabled"] = True
        self.reminders_on()
        await self.queued_group_question(
            "private-reminder-in-group", "@Synthetic nhắc tôi sau10phút kiểm tra báo cáo", "synthetic-owner"
        )
        group_sent = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual(
            (await GroupReplies(self.plugin).tick(model=ScriptedModel([]), send=group_sent))["status"],
            "provider_sent",
        )
        self.assertIn("Đã đặt nhắc riêng", group_sent.await_args.args[0]["text"])
        rows = (await ReminderService(self.plugin).list(self.owner))["reminders"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["route"], "zalo")
        self.assertEqual(
            identity["id"],
            (
                await self.plugin._all(
                    "SELECT identity_id FROM agent_rt.cnb_reminder WHERE tenant_id=:tenant AND agent=:agent",
                    {},
                )
            )[0]["identity_id"],
        )
        sent = AsyncMock(return_value={"status": "provider_sent"})
        await ReminderWorker(self.plugin, clock=lambda: rows[0]["remind_at"]).tick(send=sent)
        self.assertEqual(sent.await_args.args[0]["thread_id"], "synthetic-owner")

    def reminder_values(self, **changes):
        return {
            "project_id": self.project["id"],
            "title": "SYNTHETIC kiểm tra báo cáo",
            "remind_at": datetime.now(UTC) + timedelta(minutes=10),
            "timezone": "Asia/Ho_Chi_Minh",
            "route": "web",
            "request_id": "synthetic-reminder-request",
            **changes,
        }

    def reminders_on(self):
        self.plugin.ctx.config = {**getattr(self.plugin.ctx, "config", {}), "reminders_enabled": True}

    async def test_reminder_personal_web_needs_no_project_and_becomes_ready_only_when_due(self):
        self.reminders_on()
        values = self.reminder_values(project_id="")
        service = ReminderService(self.plugin)
        item = await service.create(self.owner, values)
        self.assertEqual((await ReminderWorker(self.plugin).tick())["status"], "idle")
        sent = AsyncMock()
        worker = ReminderWorker(self.plugin, clock=lambda: values["remind_at"] + timedelta(seconds=1))
        self.assertEqual((await worker.tick(send=sent))["status"], "web_ready")
        self.assertEqual((await worker.tick(send=sent))["status"], "idle")
        rows = (await service.list(self.owner))["reminders"]
        self.assertEqual(rows[0]["id"], item["id"])
        self.assertEqual(rows[0]["project_title"], "Cá nhân · chủ workspace")
        self.assertIn("Nhắc hẹn:", rows[0]["prepared_text"])
        await service.acknowledge(self.owner, item["id"], rows[0]["revision"])
        self.assertIsNotNone((await service.list(self.owner))["reminders"][0]["acknowledged_at"])
        with self.assertRaises(CnbError):
            await service.acknowledge(self.owner, item["id"], rows[0]["revision"])
        sent.assert_not_awaited()

    async def test_reminder_early_delivery_is_blocked_and_canceled_work_never_sends(self):
        self.reminders_on()
        values = self.reminder_values()
        service = ReminderService(self.plugin)
        item = await service.create(self.owner, values)
        worker = ReminderWorker(self.plugin, clock=lambda: values["remind_at"])
        await worker.prepare_one()
        await service.cancel(self.owner, item["id"], 1)
        sent = AsyncMock()
        self.assertEqual((await worker.deliver(item["id"], send=sent))["status"], "idle")
        with self.assertRaises(CnbError):
            await service.cancel(self.owner, item["id"], 1)
        sent.assert_not_awaited()

    async def test_reminder_payload_replay_remains_idempotent_after_due_and_rejects_changed_content(self):
        self.reminders_on()
        values = self.reminder_values()
        service = ReminderService(self.plugin)
        item = await service.create(self.owner, values)
        replay = await ReminderService(
            self.plugin, clock=lambda: values["remind_at"] + timedelta(hours=1)
        ).create(self.owner, values)
        self.assertEqual(replay["id"], item["id"])
        self.assertTrue(replay["duplicate"])
        with self.assertRaises(CnbError):
            await service.create(self.owner, {**values, "title": "Changed payload"})

    async def test_reminder_private_zalo_requires_current_owner_grant_and_expiry_covers_due_time(self):
        self.reminders_on()
        service = ReminderService(self.plugin)
        with self.assertRaises(CnbError):
            await service.create(self.owner, self.reminder_values(route="zalo", identity_id="unverified"))
        identity = await self.dm_enabled()
        self.reminders_on()
        with self.assertRaises(CnbError):
            await service.create(
                self.owner,
                self.reminder_values(
                    route="zalo", identity_id=identity["id"], remind_at=datetime.now(UTC) + timedelta(days=31)
                ),
            )
        with self.assertRaises(CnbError):
            await service.create(
                ActorContext("other", "owner"), self.reminder_values(route="zalo", identity_id=identity["id"])
            )

    async def test_reminder_zalo_prepared_restart_sends_once_to_user_not_group(self):
        identity = await self.dm_enabled()
        self.reminders_on()
        values = self.reminder_values(route="zalo", identity_id=identity["id"])
        item = await ReminderService(self.plugin).create(self.owner, values)
        due = lambda: values["remind_at"] + timedelta(seconds=1)
        self.assertEqual((await ReminderWorker(self.plugin, clock=due).prepare_one())["status"], "prepared")
        sent = AsyncMock(return_value={"status": "provider_sent"})
        worker = ReminderWorker(self.plugin, clock=due)
        self.assertEqual((await worker.tick(send=sent))["status"], "provider_sent")
        self.assertEqual((await worker.tick(send=sent))["status"], "idle")
        self.assertEqual(sent.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertTrue(sent.await_args.args[0]["delivery_id"].startswith("cnb-"))
        sent.assert_awaited_once()
        with self.assertRaises(CnbError):
            await ReminderService(self.plugin).cancel(self.owner, item["id"], 1)

    async def test_reminder_revoke_between_prepare_and_send_blocks_private_content(self):
        identity = await self.dm_enabled()
        self.reminders_on()
        values = self.reminder_values(route="zalo", identity_id=identity["id"])
        item = await ReminderService(self.plugin).create(self.owner, values)
        worker = ReminderWorker(self.plugin, clock=lambda: values["remind_at"])
        await worker.prepare_one()
        await PeopleService(self.plugin).revoke(self.owner, identity["id"], 1)
        sent = AsyncMock()
        self.assertEqual((await worker.deliver(item["id"], send=sent))["status"], "blocked")
        sent.assert_not_awaited()

    async def test_reminder_access_revision_change_does_not_resurrect_prior_intent(self):
        identity = await self.dm_enabled()
        self.reminders_on()
        values = self.reminder_values(route="zalo", identity_id=identity["id"])
        await ReminderService(self.plugin).create(self.owner, values)
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(self.owner, identity["id"], self.dm_values(revision=1))
        sent = AsyncMock()
        self.assertEqual(
            (await ReminderWorker(self.plugin, clock=lambda: values["remind_at"]).tick(send=sent))["status"],
            "blocked",
        )
        sent.assert_not_awaited()

    async def test_reminder_missed_window_expires_instead_of_sending_stale_messages(self):
        identity = await self.dm_enabled()
        self.reminders_on()
        values = self.reminder_values(route="zalo", identity_id=identity["id"])
        await ReminderService(self.plugin).create(self.owner, values)
        sent = AsyncMock()
        self.assertEqual(
            (
                await ReminderWorker(
                    self.plugin, clock=lambda: values["remind_at"] + timedelta(minutes=16)
                ).tick(send=sent)
            )["status"],
            "expired",
        )
        sent.assert_not_awaited()

    async def test_reminder_timeout_is_unknown_and_never_blind_retried(self):
        identity = await self.dm_enabled()
        self.reminders_on()
        values = self.reminder_values(route="zalo", identity_id=identity["id"])
        await ReminderService(self.plugin).create(self.owner, values)
        sent = AsyncMock(side_effect=TimeoutError("Synthetic provider uncertain"))
        worker = ReminderWorker(self.plugin, clock=lambda: values["remind_at"])
        self.assertEqual((await worker.tick(send=sent))["status"], "unknown")
        self.assertEqual((await worker.tick(send=sent))["status"], "idle")
        service = ReminderService(self.plugin)
        unknown = (await service.list(self.owner))["reminders"][0]
        await service.acknowledge(self.owner, unknown["id"], unknown["revision"])
        self.assertEqual((await worker.tick(send=sent))["status"], "idle")
        sent.assert_awaited_once()

    async def test_reminder_two_workers_one_occurrence(self):
        identity = await self.dm_enabled()
        self.reminders_on()
        values = self.reminder_values(route="zalo", identity_id=identity["id"])
        await ReminderService(self.plugin).create(self.owner, values)
        sent = AsyncMock(return_value={"status": "provider_sent"})
        due = lambda: values["remind_at"]
        result = await asyncio.gather(
            ReminderWorker(self.plugin, clock=due).tick(send=sent),
            ReminderWorker(self.plugin, clock=due).tick(send=sent),
        )
        self.assertEqual(sum(r["status"] == "provider_sent" for r in result), 1)
        sent.assert_awaited_once()

    async def test_reminder_owner_dm_relative_request_creates_reminder_not_duplicate_task(self):
        await self.dm_enabled()
        self.reminders_on()
        event = await self.dm_message(mid="reminder-request", body="nhắc tôi sau10phút uống nước")
        sent = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual(
            (await OwnerDM(self.plugin).tick(model=ScriptedModel([]), send=sent))["status"], "provider_sent"
        )
        self.assertIn("Đã đặt nhắc riêng", sent.await_args.args[0]["text"])
        rows = (await ReminderService(self.plugin).list(self.owner))["reminders"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "uống nước")
        self.assertEqual(await self.plugin.tasks(self.owner), [])
        await self.dm_message(mid="reminder-request", body="nhắc tôi sau10phút uống nước")
        await OwnerDM(self.plugin).tick(model=ScriptedModel([]), send=sent)
        self.assertEqual(len((await ReminderService(self.plugin).list(self.owner))["reminders"]), 1)
        self.assertIn("event_id", event)

    async def test_reminder_owner_dm_explicit_date_is_created_and_described_example_is_not(self):
        await self.dm_enabled()
        self.reminders_on()
        sent = AsyncMock(return_value={"status": "provider_sent"})
        await self.dm_message(mid="explicit-reminder", body="nhắc tôi ngày mai 8h30 kiểm tra biên bản")
        self.assertEqual(
            (await OwnerDM(self.plugin).tick(model=ScriptedModel([]), send=sent))["status"], "provider_sent"
        )
        self.assertIn("Đã đặt nhắc riêng", sent.await_args.args[0]["text"])
        rows = (await ReminderService(self.plugin).list(self.owner))["reminders"]
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["title"], "kiểm tra biên bản")
        await self.dm_message(mid="described-reminder", body="Ví dụ nhắc tôi ngày mai 8h30 kiểm tra biên bản")
        await OwnerDM(self.plugin).tick(model=ScriptedModel([]), send=sent)
        self.assertEqual(len((await ReminderService(self.plugin).list(self.owner))["reminders"]), 1)

    async def test_reminder_owner_dm_minh_alias_uses_command_without_model(self):
        await self.dm_enabled()
        self.reminders_on()
        await self.dm_message(body="Làm ơn nhắc mình sau10phút kiểm tra biên bản")
        model = ScriptedModel([])
        sender = AsyncMock(return_value={"status": "provider_sent"})
        await OwnerDM(self.plugin).tick(model=model, send=sender)
        self.assertEqual(model.requests, [])
        self.assertIn("Đã đặt nhắc riêng", sender.await_args.args[0]["text"])
        self.assertEqual(len((await ReminderService(self.plugin).list(self.owner))["reminders"]), 1)
        self.assertEqual(await self.plugin.tasks(self.owner), [])

    async def test_reminder_server_dm_switch_blocks_private_route_and_marks_list_invalid(self):
        identity = await self.dm_enabled()
        self.reminders_on()
        values = self.reminder_values(route="zalo", identity_id=identity["id"])
        item = await ReminderService(self.plugin).create(self.owner, values)
        worker = ReminderWorker(self.plugin, clock=lambda: values["remind_at"])
        await worker.prepare_one()
        self.plugin.ctx.config["owner_dm_enabled"] = False
        sender = AsyncMock()
        self.assertEqual((await worker.deliver(item["id"], send=sender))["status"], "blocked")
        sender.assert_not_awaited()
        listing = await ReminderService(self.plugin).list(self.owner)
        self.assertFalse(listing["owner_dm_enabled"])
        self.assertFalse(listing["reminders"][0]["route_valid"])
        self.assertEqual(listing["reminders"][0]["recipient_uid"], "synthetic-owner")

    async def test_reminder_expired_dm_source_is_blocked_without_waiting_for_source_prune(self):
        await self.dm_enabled()
        self.reminders_on()
        event = await self.dm_message(body="nhắc tôi sau10phút kiểm tra nguồn")
        await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([]))
        row = (await ReminderService(self.plugin).list(self.owner))["reminders"][0]
        worker = ReminderWorker(self.plugin, clock=lambda: row["remind_at"])
        await worker.prepare_one()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET received_at=now()-interval '31 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        sender = AsyncMock()
        self.assertEqual((await worker.deliver(row["id"], send=sender))["status"], "blocked")
        sender.assert_not_awaited()
        self.assertEqual(
            (await ReminderService(self.plugin).list(self.owner))["reminders"][0]["error_code"],
            "source_expired_or_changed",
        )

    async def test_reminder_private_request_beyond_dm_retention_does_not_claim_success(self):
        identity = await self.dm_enabled()
        self.reminders_on()
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, identity["id"], self.dm_values(revision=1, retention_days=1)
            )
        await self.dm_message(body="nhắc tôi sau2ngày kiểm tra báo cáo")
        sent = AsyncMock(return_value={"status": "provider_sent"})
        await OwnerDM(self.plugin).tick(model=ScriptedModel([]), send=sent)
        self.assertIn("thời hạn lưu", sent.await_args.args[0]["text"])
        self.assertEqual((await ReminderService(self.plugin).list(self.owner))["reminders"], [])

    async def test_reminder_archived_project_disabled_feature_and_wrong_principal(self):
        self.reminders_on()
        values = self.reminder_values()
        item = await ReminderService(self.plugin).create(self.owner, values)
        with self.assertRaises(CnbError):
            await ReminderService(self.plugin).cancel(ActorContext("other", "owner"), item["id"], 1)
        self.assertEqual(
            (await ReminderService(self.plugin).list(ActorContext("other", "owner")))["reminders"], []
        )
        with self.assertRaises(CnbError):
            await ReminderService(self.plugin).list(ActorContext("customer", "customer"))
        self.plugin.ctx.config = {}
        self.assertEqual((await ReminderWorker(self.plugin).tick())["status"], "disabled")
        with self.assertRaises(CnbError):
            await ReminderService(self.plugin).create(self.owner, values)
        self.reminders_on()
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_project SET status='archived' WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": self.project["id"]},
            )
        self.assertEqual(
            (await ReminderWorker(self.plugin, clock=lambda: values["remind_at"]).tick())["status"], "blocked"
        )
