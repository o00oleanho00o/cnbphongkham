"""Optional private owner report: real PostgreSQL/CaseEngine, fake external provider."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.owner_access import OwnerAccess
from cnb_assistant.publications import PublicationWorker
from cnb_assistant.question_results import QuestionResults
from sqlalchemy import text


class QuestionResultCases:
    async def test_question_result_report_distinguishes_receipt_time_from_source_time(self):
        from zoneinfo import ZoneInfo

        await self.result_ready()
        made = await self.result_make()
        await self.question_send(made)
        source = await self.question_reply(made)
        async with self.engine.begin() as conn:
            received = (
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_event SET source_at=received_at,received_at=received_at+interval '5 minutes' WHERE id=:id RETURNING received_at"
                    ),
                    {"id": source["event_id"]},
                )
            ).scalar_one()
        self.qclock[0] = received + timedelta(seconds=31)
        await self.question_tick()
        sender = AsyncMock(return_value={"status": "provider_sent"})
        await self.result_worker.tick(send=sender)
        self.assertIn(
            "Nhận phản hồi lúc "
            + received.astimezone(ZoneInfo("Asia/Ho_Chi_Minh")).strftime("%d/%m/%Y %H:%M"),
            sender.await_args.args[0]["text"],
        )

    async def test_question_result_disabled_dm_feature_and_short_retention_do_not_offer_or_create_route(self):
        await self.result_ready()
        self.plugin.ctx.config["owner_dm_enabled"] = False
        self.assertEqual(
            (await self.questions.recipients(self.owner, self.qmapping["id"]))["owner_routes"], []
        )
        with self.assertRaises(CnbError):
            await self.result_make()
        self.plugin.ctx.config["owner_dm_enabled"] = True
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(revision=1, retention_days=1)
            )
        with self.assertRaises(CnbError):
            await self.result_make(wait_minutes=1440)
        self.assertEqual((await self.questions.list(self.owner))["items"], [])

    async def test_question_result_grant_change_before_group_approval_requires_explicit_web_fallback(self):
        await self.result_ready()
        made = await self.result_make()
        await self.question_tick()
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(enabled=False, revision=1)
            )
        with self.assertRaises(CnbError):
            await self.publication_approve({"id": made["publication_id"]})
        await self.result_worker.cancel(self.owner, made["id"], 1)
        await self.publication_approve({"id": made["publication_id"]})
        sender = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "provider_sent")
        self.assertEqual(sender.await_args.args[0]["thread_id"], "synthetic-group")

    async def test_question_result_renewed_grant_revision_does_not_revive_old_private_intent(self):
        await self.result_ready()
        made, _ = await self.result_answered()
        await self.result_worker.stage(made["id"], self.owner)
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(revision=1)
            )
        sender = AsyncMock()
        self.assertEqual(
            (await self.result_worker.deliver(made["id"], self.owner, send=sender))["status"], "blocked"
        )
        await self.result_worker.tick(send=sender)
        sender.assert_not_awaited()

    async def test_question_result_source_change_after_staging_blocks_outdated_quote(self):
        await self.result_ready()
        made, source = await self.result_answered()
        await self.result_worker.stage(made["id"], self.owner)
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_event SET body='SYNTHETIC revised source' WHERE id=:id"),
                {"id": source["event_id"]},
            )
        sender = AsyncMock()
        self.assertEqual(
            (await self.result_worker.deliver(made["id"], self.owner, send=sender))["status"], "blocked"
        )
        sender.assert_not_awaited()

    async def test_question_result_engine_off_before_network_send_stops_delivery(self):
        from agent_app.cases.engine import CasesConfig

        await self.result_ready()
        made, _ = await self.result_answered()
        await self.result_worker.stage(made["id"], self.owner)
        self.qconfig[0] = CasesConfig(enabled=False)
        sender = AsyncMock()
        self.assertEqual(
            (await self.result_worker.deliver(made["id"], self.owner, send=sender))["status"], "blocked"
        )
        sender.assert_not_awaited()

    async def test_question_result_group_revoked_after_staging_stops_private_quote(self):
        await self.result_ready()
        made, _ = await self.result_answered()
        await self.result_worker.stage(made["id"], self.owner)
        await self.group_policy("off", revision=self.qmapping["revision"])
        sender = AsyncMock()
        self.assertEqual(
            (await self.result_worker.deliver(made["id"], self.owner, send=sender))["status"], "blocked"
        )
        sender.assert_not_awaited()

    async def result_ready(self):
        await self.question_ready()
        configured = dict(self.plugin.ctx.config)
        await self.dm_enabled()
        self.plugin.ctx.config.update(configured)
        self.result_worker = QuestionResults(self.plugin, clock=lambda: self.qclock[0])

    async def result_make(self, **changes):
        return await self.question_make(
            result_route="zalo", result_identity_id=self.dm_identity["id"], **changes
        )

    async def result_answered(self):
        made = await self.result_make()
        await self.question_send(made)
        source = await self.question_reply(made)
        self.qclock[0] = datetime.now(UTC) + timedelta(seconds=31)
        await self.question_tick()
        return made, source

    async def delivery_row(self, made):
        async with self.engine.connect() as conn:
            return await self.result_worker.row_on(conn, self.owner, made["id"])

    async def test_question_result_default_web_does_not_make_private_outbox_or_send(self):
        await self.result_ready()
        made = await self.question_make()
        await self.question_send(made)
        await self.question_reply(made)
        self.qclock[0] = datetime.now(UTC) + timedelta(seconds=31)
        await self.question_tick()
        sender = AsyncMock()
        self.assertEqual((await self.result_worker.tick(send=sender))["status"], "idle")
        sender.assert_not_awaited()
        self.assertEqual((await self.question_row(made))["notification_status"], "web_only")

    async def test_question_result_opt_in_requires_verified_owner_and_sufficient_grant(self):
        await self.result_ready()
        with self.assertRaises(CnbError):
            await self.question_make(result_route="zalo", result_identity_id=self.qidentity["id"])
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_owner_dm SET expires_at=now()+interval '5 minutes' WHERE tenant_id=:tenant"
                ),
                {"tenant": self.tenant},
            )
        with self.assertRaises(CnbError):
            await self.result_make()
        self.assertEqual((await self.questions.list(self.owner))["items"], [])
        self.assertEqual((await self.result_worker.publications.list(self.owner))["items"], [])

    async def test_question_result_durable_sending_then_private_owner_route_once_after_restart(self):
        await self.result_ready()
        made, source = await self.result_answered()

        async def accepted(body):
            row = await self.delivery_row(made)
            self.assertEqual(row["status"], "sending")
            self.assertEqual(body["thread_id"], "synthetic-owner")
            self.assertIn("chưa kiểm chứng", body["text"])
            self.assertIn("SYNTHETIC đã làm xong", body["text"])
            return {"status": "provider_sent"}

        sender = AsyncMock(side_effect=accepted)
        self.assertEqual((await self.result_worker.tick(send=sender))["status"], "provider_sent")
        await self.question_reply(made)
        self.restart_question_engine()
        restarted = QuestionResults(self.plugin, clock=lambda: self.qclock[0])
        self.assertEqual((await restarted.tick(send=sender))["status"], "idle")
        sender.assert_awaited_once()
        row = await self.delivery_row(made)
        self.assertEqual(row["event_id"], source["event_id"])
        self.assertNotIn("SYNTHETIC đã làm xong", str(row))
        self.assertEqual((await self.questions.result(self.owner, made["id"]))["status"], "claim")
        self.assertEqual(await self.plugin.tasks(self.owner), [])
        self.qproactive.send_to.assert_not_awaited()

    async def test_question_result_uses_scoped_user_endpoint_and_never_group_destination(self):
        await self.result_ready()
        made, _ = await self.result_answered()
        provider = AsyncMock(return_value={"status": "provider_sent"})
        with patch("cnb_assistant.question_results.ConnectorAdmin.call", new=provider):
            await self.result_worker.tick()
        args = provider.await_args.args
        self.assertEqual(args[0].subject, self.owner.subject)
        self.assertEqual(args[1:3], ("POST", "/accounts/test/owner-dm-reply"))
        self.assertEqual(args[3]["thread_id"], "synthetic-owner")
        self.assertNotEqual(args[3]["thread_id"], "synthetic-group")
        self.assertEqual((await self.delivery_row(made))["status"], "provider_sent")

    async def test_question_result_timeout_reports_only_if_question_was_provider_sent(self):
        await self.result_ready()
        made = await self.result_make(wait_minutes=15)
        await self.question_send(made)
        self.qclock[0] += timedelta(minutes=16)
        await self.question_tick()
        sender = AsyncMock(return_value={"status": "provider_sent"})
        await self.result_worker.tick(send=sender)
        self.assertIn("chưa tiếp nhận phản hồi", sender.await_args.args[0]["text"])
        sender.assert_awaited_once()
        self.assertEqual((await self.delivery_row(made))["outcome"], "expired")

    async def test_question_result_unapproved_question_expiry_does_not_claim_it_was_asked(self):
        await self.result_ready()
        made = await self.result_make(wait_minutes=15)
        await self.question_tick()
        self.qclock[0] += timedelta(minutes=16)
        await self.question_tick()
        sender = AsyncMock()
        self.assertEqual((await self.result_worker.tick(send=sender))["status"], "blocked")
        sender.assert_not_awaited()
        self.assertEqual((await self.delivery_row(made))["status"], "blocked")

    async def test_question_result_revoked_grant_blocks_staged_delivery_and_keeps_web_copy(self):
        await self.result_ready()
        made, _ = await self.result_answered()
        self.assertEqual((await self.result_worker.stage(made["id"], self.owner))["status"], "sending")
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(enabled=False, revision=1)
            )
        sender = AsyncMock()
        self.assertEqual(
            (await self.result_worker.deliver(made["id"], self.owner, send=sender))["status"], "blocked"
        )
        sender.assert_not_awaited()
        self.assertIn("SYNTHETIC", (await self.questions.result(self.owner, made["id"]))["evidence"]["body"])

    async def test_question_result_cancel_private_report_does_not_cancel_the_question(self):
        await self.result_ready()
        made = await self.result_make()
        await self.result_worker.cancel(self.owner, made["id"], 1)
        await self.question_send(made)
        await self.question_reply(made)
        self.qclock[0] = datetime.now(UTC) + timedelta(seconds=31)
        await self.question_tick()
        sender = AsyncMock()
        await self.result_worker.tick(send=sender)
        sender.assert_not_awaited()
        self.assertEqual((await self.question_row(made))["status"], "answered")
        self.assertEqual((await self.delivery_row(made))["status"], "canceled")

    async def test_question_result_cancel_question_also_cancels_private_intent(self):
        await self.result_ready()
        made = await self.result_make()
        row = await self.question_row(made)
        await self.questions.cancel(self.owner, made["id"], row["revision"])
        self.assertEqual((await self.delivery_row(made))["status"], "canceled")

    async def test_question_result_interrupted_delivery_is_unknown_and_never_retried(self):
        await self.result_ready()
        made, _ = await self.result_answered()
        await self.result_worker.stage(made["id"], self.owner)
        sender = AsyncMock()
        await QuestionResults(self.plugin, clock=lambda: self.qclock[0]).tick(send=sender)
        self.assertEqual((await self.delivery_row(made))["status"], "unknown")
        sender.assert_not_awaited()

    async def test_question_result_timeout_from_provider_is_unknown_and_no_duplicate_send(self):
        await self.result_ready()
        made, _ = await self.result_answered()
        sender = AsyncMock(side_effect=TimeoutError("SYNTHETIC SECRET PAYLOAD"))
        self.assertEqual((await self.result_worker.tick(send=sender))["status"], "unknown")
        await self.result_worker.tick(send=sender)
        sender.assert_awaited_once()
        self.assertNotIn("SECRET", str(await self.delivery_row(made)))

    async def test_question_result_source_deleted_between_stage_and_send_is_blocked(self):
        await self.result_ready()
        made, source = await self.result_answered()
        await self.result_worker.stage(made["id"], self.owner)
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE id=:id"), {"id": source["event_id"]}
            )
        sender = AsyncMock()
        self.assertEqual(
            (await self.result_worker.deliver(made["id"], self.owner, send=sender))["status"], "blocked"
        )
        sender.assert_not_awaited()

    async def test_question_result_late_delivery_window_and_retention_stop_sends(self):
        await self.result_ready()
        made, _ = await self.result_answered()
        await self.result_worker.stage(made["id"], self.owner)
        self.qclock[0] += timedelta(minutes=16)
        sender = AsyncMock()
        self.assertEqual(
            (await self.result_worker.deliver(made["id"], self.owner, send=sender))["status"], "expired"
        )
        self.qclock[0] += timedelta(days=31)
        await self.result_worker.prune()
        row = await self.delivery_row(made)
        self.assertIsNone(row["identity_id"])
        self.assertIsNone(row["event_hash"])
        sender.assert_not_awaited()

    async def test_question_result_concurrent_workers_share_lock_and_do_not_duplicate(self):
        await self.result_ready()
        made, _ = await self.result_answered()
        start, finish = asyncio.Event(), asyncio.Event()

        async def accepted(body):
            start.set()
            await finish.wait()
            return {"status": "provider_sent"}

        sender = AsyncMock(side_effect=accepted)
        first = asyncio.create_task(self.result_worker.tick(send=sender))
        await asyncio.wait_for(start.wait(), 5)
        self.assertEqual(
            (await QuestionResults(self.plugin, clock=lambda: self.qclock[0]).tick(send=sender))["status"],
            "busy",
        )
        finish.set()
        await first
        sender.assert_awaited_once()
        self.assertEqual((await self.delivery_row(made))["status"], "provider_sent")

    async def test_question_result_other_owner_and_wrong_account_never_read_or_cancel(self):
        await self.result_ready()
        made = await self.result_make()
        with self.assertRaises(CnbError):
            await self.result_worker.cancel(ActorContext("other", "owner"), made["id"], 1)
        with self.assertRaises(CnbError):
            await self.result_worker.cancel(ActorContext("impostor", "customer"), made["id"], 1)
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_identity SET account='different' WHERE id=:id"),
                {"id": self.dm_identity["id"]},
            )
        with self.assertRaises(CnbError):
            await self.publication_approve({"id": made["publication_id"]})
        sender = AsyncMock()
        await PublicationWorker(self.plugin).tick(send=sender)
        sender.assert_not_awaited()
