"""Owner DM -> disabled canonical schedule -> explicit review -> durable private digest."""

import json
from unittest.mock import AsyncMock, patch

from cnb_assistant.digest_worker import DigestWorker
from cnb_assistant.digests import Digests
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.owner_access import OwnerAccess
from cnb_assistant.owner_dm import OwnerDM
from cnb_assistant.reports import ReportService
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from agentcore.harness.model.scripted import ScriptedModel


class DMDigestCases:
    async def dm_digest_prepare(self, *, body=None, mid="synthetic-digest-command"):
        event = await self.dm_message(
            mid=mid, body=body or "Mỗi ngày lúc 12:00 báo tôi tình hình dự án Dự án thử nghiệm"
        )
        model = ScriptedModel([])
        self.assertEqual((await OwnerDM(self.plugin).prepare_one(model=model))["status"], "prepared")
        self.assertEqual(model.requests, [])
        return event

    async def dm_digest_rows(self):
        return await self.plugin._all(
            "SELECT * FROM agent_rt.cnb_digest_schedule WHERE tenant_id=:tenant AND agent=:agent", {}
        )

    async def dm_digest_make(self):
        await self.digest_ready(dm=True)
        event = await self.dm_digest_prepare()
        row = (await self.dm_digest_rows())[0]
        return event, row

    async def dm_digest_enable(self, row):
        review = await self.digests.review(self.owner, row["id"], row["revision"])
        return await self.digests.toggle(
            self.owner, row["id"], row["revision"], True, review_digest=review["review_digest"]
        )

    async def dm_digest_revoke(self):
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(revision=1, enabled=False)
            )

    async def test_dm_digest_atomic_disabled_once_exact_owner_and_no_model_or_group_send(self):
        event, row = await self.dm_digest_make()
        self.assertFalse(row["enabled"])
        self.assertEqual(
            (row["route"], row["identity_id"], row["origin_event_id"], row["origin_access_revision"]),
            ("zalo", self.dm_identity["id"], event["event_id"], 1),
        )
        self.assertEqual(row["project_refs"], [{"project_id": self.project["id"], "revision": 1}])
        sender = AsyncMock(return_value={"status": "provider_sent"})
        await OwnerDM(self.plugin).tick(send=sender)
        self.assertEqual(sender.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertIn("trạng thái tắt", sender.await_args.args[0]["text"])
        await self.dm_message(
            mid="synthetic-digest-command", body="Mỗi ngày lúc 12:00 báo tôi tình hình dự án Dự án thử nghiệm"
        )
        self.assertEqual((await OwnerDM(self.plugin).tick(send=sender))["status"], "idle")
        self.assertEqual(len(await self.dm_digest_rows()), 1)
        sender.assert_awaited_once()
        send_report = AsyncMock()
        self.assertEqual((await self.digest_worker.tick(send=send_report))["status"], "idle")
        send_report.assert_not_awaited()

    async def test_dm_digest_review_required_and_changed_projects_need_new_review(self):
        _, row = await self.dm_digest_make()
        with self.assertRaises(CnbError):
            await self.digests.toggle(self.owner, row["id"], 1, True)
        review = await self.digests.review(self.owner, row["id"], 1)
        self.assertEqual(len(review["next_runs"]), 3)
        self.assertEqual(review["destination"]["uid"], "synthetic-owner")
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_project SET revision=revision+1 WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": self.project["id"]},
            )
        with self.assertRaises(CnbError):
            await self.digests.toggle(self.owner, row["id"], 1, True, review_digest=review["review_digest"])
        await self.dm_digest_enable(row)
        self.assertTrue((await self.dm_digest_rows())[0]["enabled"])

    async def test_dm_digest_enabled_runs_once_after_recreate_and_reports_keep_source_retention(self):
        _, row = await self.dm_digest_make()
        made = await self.dm_digest_enable(row)
        await self.digest_due(made)
        sender = AsyncMock(return_value={"status": "provider_sent"})
        restarted = DigestWorker(self.plugin, clock=lambda: self.digest_clock[0])
        self.assertEqual((await restarted.tick(send=sender))["status"], "provider_sent")
        sender.assert_awaited_once()
        self.assertEqual(sender.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertEqual(
            (await DigestWorker(self.plugin, clock=lambda: self.digest_clock[0]).tick(send=sender))["status"],
            "idle",
        )
        run = (await self.digest_runs())[0]
        self.assertLessEqual(run["retain_until"], row["origin_retain_until"])
        report = (await self.digests.read_run(self.owner, run["id"]))["reports"][0]
        stored = await self.plugin._all(
            "SELECT retain_until FROM agent_rt.cnb_report WHERE tenant_id=:tenant AND id=:id",
            {"id": report["id"]},
        )
        self.assertLessEqual(stored[0]["retain_until"], row["origin_retain_until"])
        sender.assert_awaited_once()

    async def test_dm_digest_revoke_after_stage_blocks_private_network_send(self):
        _, row = await self.dm_digest_make()
        made = await self.dm_digest_enable(row)
        await self.digest_due(made)
        await self.digest_worker.materialize()
        run = (await self.digest_runs())[0]
        self.assertEqual((await self.digest_worker.generate(run["id"], self.owner))["status"], "ready")
        await self.digest_worker.stage(run["id"], self.owner)
        await self.dm_digest_revoke()
        sender = AsyncMock()
        self.assertEqual(
            (await self.digest_worker.deliver(run["id"], self.owner, send=sender))["status"], "blocked"
        )
        sender.assert_not_awaited()

    async def test_dm_digest_feature_off_also_blocks_web_preview_and_all_report_readers(self):
        _, row = await self.dm_digest_make()
        queued = await self.digests.enqueue_preview(self.owner, row["id"], "synthetic-dm-web-preview")
        await self.digest_worker.tick()
        ref = (await self.digests.read_run(self.owner, queued["id"]))["reports"][0]
        self.plugin.ctx.config["owner_dm_enabled"] = False
        with self.assertRaises(CnbError):
            await self.digests.enqueue_preview(self.owner, row["id"], "synthetic-blocked-preview")
        with self.assertRaises(CnbError):
            await self.digests.read_run(self.owner, queued["id"])
        with self.assertRaises(CnbError):
            await ReportService(self.plugin).read(self.owner, self.project["id"], ref["id"])
        with self.assertRaises(CnbError):
            await ReportService(self.plugin).verify_refs(self.owner, [ref])
        self.assertEqual(
            (await ReportService(self.plugin).list(self.owner, self.project["id"]))["reports"], []
        )
        visible = await self.digests.list(self.owner)
        self.assertEqual(visible["items"][0]["origin_status"], "blocked")
        self.assertNotIn(self.project["id"], json.dumps(visible, default=str))
        history = await self.digest_runs()
        self.assertEqual(history[0]["origin_status"], "blocked")
        self.assertNotIn("report_refs", history[0])

    async def test_dm_digest_source_delete_cascades_schedule_runs_reports_and_ack(self):
        event, row = await self.dm_digest_make()
        queued = await self.digests.enqueue_preview(self.owner, row["id"], "synthetic-cascade-preview")
        await self.digest_worker.tick()
        await self.digests.read_run(self.owner, queued["id"])
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        self.assertEqual(await self.dm_digest_rows(), [])
        for table in ("cnb_digest_run", "cnb_report", "cnb_owner_dm_reply"):
            self.assertEqual(
                await self.plugin._all(
                    f"SELECT 1 FROM agent_rt.{table} WHERE tenant_id=:tenant AND agent=:agent", {}
                ),
                [],
            )

    async def test_dm_digest_reduced_source_retention_is_enforced_before_prune_and_cascades(self):
        event, row = await self.dm_digest_make()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET received_at=now()-interval '2 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
            await conn.execute(
                text("UPDATE agent_rt.cnb_owner_dm SET retention_days=1 WHERE tenant_id=:tenant"),
                {"tenant": self.tenant},
            )
        with self.assertRaises(CnbError):
            await self.digests.review(self.owner, row["id"], 1)
        await self.digest_worker.prune()
        self.assertEqual(await self.dm_digest_rows(), [])

    async def test_dm_digest_crash_before_ack_rolls_back_then_new_worker_recovers_once(self):
        await self.digest_ready(dm=True)
        await self.dm_message(body="Mỗi ngày lúc12:00 báo tôi tình hình dự án Dự án thử nghiệm")
        original = Digests.save_on

        async def broken(service, *args, **kwargs):
            await original(service, *args, **kwargs)
            raise RuntimeError("synthetic crash after draft")

        with patch.object(Digests, "save_on", new=broken):
            with self.assertRaises(RuntimeError):
                await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([]))
        self.assertEqual(await self.dm_digest_rows(), [])
        self.assertIsNone((await OwnerDM(self.plugin).load())["prepared_text"])
        await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([]))
        self.assertEqual(len(await self.dm_digest_rows()), 1)

    async def test_dm_digest_short_grant_or_disabled_feature_clarifies_without_partial_schedule(self):
        await self.digest_ready(dm=True)
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_owner_dm SET expires_at=now()+interval '30 seconds' WHERE tenant_id=:tenant"
                ),
                {"tenant": self.tenant},
            )
        event = await self.dm_digest_prepare()
        self.assertEqual(await self.dm_digest_rows(), [])
        self.assertIn("chưa tạo lịch", (await OwnerDM(self.plugin).load())["prepared_text"])
        await OwnerDM(self.plugin).deliver(
            event["event_id"], send=AsyncMock(return_value={"status": "provider_sent"})
        )
        self.plugin.ctx.config["digests_enabled"] = False
        await self.dm_digest_prepare(mid="synthetic-disabled-digest")
        self.assertEqual(await self.dm_digest_rows(), [])

    async def test_dm_digest_malformed_negated_quoted_or_ambiguous_projects_never_call_model(self):
        await self.digest_ready(dm=True)
        for n, body in enumerate(
            (
                "Đừng mỗi ngày lúc12:00 báo tôi tình hình dự án Dự án thử nghiệm",
                "Ví dụ mỗi ngày lúc12:00 báo tôi tình hình dự án Dự án thử nghiệm",
                "Mỗi ngày báo tôi tình hình",
                "Mỗi ngày lúc12:00 báo tôi tình hình dự án Unknown",
            )
        ):
            event = await self.dm_digest_prepare(body=body, mid=f"invalid-digest-{n}")
            await OwnerDM(self.plugin).deliver(
                event["event_id"], send=AsyncMock(return_value={"status": "provider_sent"})
            )
        self.assertEqual(await self.dm_digest_rows(), [])
        self.assertEqual(await self.plugin.tasks(self.owner), [])

    async def test_dm_digest_owner_namespace_and_revision_are_required_for_review_or_edit(self):
        _, row = await self.dm_digest_make()
        with self.assertRaises(CnbError):
            await self.digests.review(ActorContext("other", "owner"), row["id"], 1)
        with self.assertRaises(CnbError):
            await self.digests.review(ActorContext("customer", "customer"), row["id"], 1)
        with self.assertRaises(CnbError):
            await self.digests.review(self.owner, row["id"], 2)
        await self.dm_digest_revoke()
        with self.assertRaises(CnbError):
            await self.digests.save(
                self.owner, {**self.digests.values(row), "route": "web", "identity_id": None}, row["id"]
            )

    async def test_dm_digest_changed_nonempty_source_invalidates_saved_configuration(self):
        event, row = await self.dm_digest_make()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET body='SYNTHETIC changed request' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        with self.assertRaises(CnbError):
            await self.digests.review(self.owner, row["id"], 1)
        with self.assertRaises(CnbError):
            await self.digests.enqueue_preview(self.owner, row["id"], "changed-origin-preview")
        self.assertEqual((await self.digests.list(self.owner))["items"][0]["origin_status"], "blocked")

    async def test_dm_digest_origin_shape_cannot_be_cleared_to_escape_source_checks(self):
        _, row = await self.dm_digest_make()
        for field in (
            "origin_event_id",
            "origin_access_revision",
            "origin_retain_until",
            "origin_content_hash",
        ):
            with self.subTest(field=field):
                with self.assertRaises(IntegrityError):
                    async with self.engine.begin() as conn:
                        await conn.execute(
                            text(
                                f"UPDATE agent_rt.cnb_digest_schedule SET {field}=NULL WHERE tenant_id=:tenant AND id=:id"
                            ),
                            {"tenant": self.tenant, "id": row["id"]},
                        )
