"""Recurring report journeys on actual disposable PostgreSQL. No real Zalo or model."""

import asyncio
from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import httpx
from cnb_assistant.digest_worker import DigestWorker
from cnb_assistant.digests import Digests
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.memory import MemoryService
from cnb_assistant.owner_access import OwnerAccess
from cnb_assistant.reports import ReportService
from cnb_assistant.routes import routes
from cnb_assistant.work import WorkService
from fastapi import FastAPI
from sqlalchemy import text

from agent_app.auth import ADMIN, CHAT, Principal


class DigestCases:
    async def test_digest_expired_source_is_denied_on_shared_report_routes_and_refs(self):
        await self.digest_ready()
        source = await self.plugin.source(
            self.owner,
            {
                "project_id": self.project["id"],
                "title": "SYNTHETIC expiring source",
                "body": "SYNTHETIC retained claim",
            },
        )
        await WorkService(self.plugin).create_task(
            self.owner,
            self.project["id"],
            {
                "title": "SYNTHETIC retained claim",
                "source_id": source["id"],
                "line": 1,
                "quote": "SYNTHETIC retained claim",
            },
        )
        made = await self.digest_make()
        queued = await self.digests.enqueue_preview(self.owner, made["id"], "expiring-source-preview")
        await self.digest_worker.tick()
        ref = (await self.digests.read_run(self.owner, queued["id"]))["reports"][0]
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_source SET created_at=now()-interval '31 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": source["id"]},
            )
        with self.assertRaises(CnbError):
            await ReportService(self.plugin).read(self.owner, self.project["id"], ref["id"])
        with self.assertRaises(CnbError):
            await ReportService(self.plugin).verify_refs(self.owner, [ref])
        with self.assertRaises(CnbError):
            await self.digests.read_run(self.owner, queued["id"])

    async def digest_ready(self, *, dm=False):
        self.plugin.ctx.config = {"digests_enabled": True, "report_generation_enabled": True}
        if dm:
            await self.dm_enabled()
            self.plugin.ctx.config.update(digests_enabled=True, report_generation_enabled=True)
        self.digest_clock = [datetime.now(UTC)]
        self.digests = Digests(self.plugin, clock=lambda: self.digest_clock[0])
        self.digest_worker = DigestWorker(self.plugin, clock=lambda: self.digest_clock[0])
        await self.digest_worker.metadata()

    def digest_values(self, **changes):
        local = (self.digest_clock[0] + timedelta(minutes=2)).astimezone(ZoneInfo("Asia/Ho_Chi_Minh"))
        return {
            "title": "SYNTHETIC private digest",
            "project_ids": [self.project["id"]],
            "timezone": "Asia/Ho_Chi_Minh",
            "cadence": "daily",
            "weekday": 0,
            "local_time": local.strftime("%H:%M"),
            "report_kind": "snapshot",
            "previous": False,
            "route": "web",
            "identity_id": None,
            "quiet_enabled": False,
            "quiet_start": "22:00",
            "quiet_end": "07:00",
            "enabled": False,
            "request_key": "synthetic-digest",
            **changes,
        }

    async def digest_make(self, **changes):
        return await self.digests.save(self.owner, self.digest_values(**changes))

    async def digest_schedule(self, made):
        async with self.engine.connect() as conn:
            return await self.digests.row_on(conn, self.owner, made["id"])

    async def digest_due(self, made):
        self.digest_clock[0] = (await self.digest_schedule(made))["next_run_at"] + timedelta(seconds=1)

    async def digest_runs(self):
        return (await self.digests.history(self.owner))["items"]

    async def test_digest_default_off_preview_three_times_and_real_web_preview(self):
        await self.digest_ready()
        preview = await self.digests.preview(self.owner, self.digest_values())
        self.assertEqual(len(preview["next_runs"]), 3)
        made = await self.digest_make()
        self.assertFalse((await self.digest_schedule(made))["enabled"])
        queued = await self.digests.enqueue_preview(self.owner, made["id"], "synthetic-preview")
        self.assertTrue(
            (await self.digests.enqueue_preview(self.owner, made["id"], "synthetic-preview"))["duplicate"]
        )
        sender = AsyncMock()
        self.assertEqual((await self.digest_worker.tick(send=sender))["status"], "web_ready")
        detail = await self.digests.read_run(self.owner, queued["id"])
        self.assertEqual(len(detail["reports"]), 1)
        self.assertEqual(detail["reports"][0]["report"]["artifact"]["origin"], "digest")
        self.assertEqual(detail["run"]["purpose"], "preview")
        sender.assert_not_awaited()

    async def test_digest_due_private_route_is_durable_once_and_preserves_counts(self):
        await self.digest_ready(dm=True)
        async with self.engine.begin() as conn:
            for index in range(25):
                await conn.execute(
                    text(
                        "INSERT INTO agent_rt.cnb_task(tenant_id,agent,id,project_id,title,kind,state) VALUES(:tenant,'cnb-assistant',:id,:project,:title,'owner',:state)"
                    ),
                    {
                        "tenant": self.tenant,
                        "id": f"synthetic-digest-task-{index}",
                        "project": self.project["id"],
                        "title": f"SYNTHETIC work {index}",
                        "state": "reported_done" if index == 0 else "open",
                    },
                )
        made = await self.digest_make(enabled=True, route="zalo", identity_id=self.dm_identity["id"])
        await self.digest_due(made)

        async def send(body):
            async with self.engine.connect() as conn:
                state = (
                    await conn.execute(
                        text("SELECT status FROM agent_rt.cnb_digest_run WHERE tenant_id=:tenant"),
                        {"tenant": self.tenant},
                    )
                ).scalar_one()
            self.assertEqual(state, "sending")
            self.assertEqual(body["thread_id"], "synthetic-owner")
            self.assertIn("chưa xác nhận xong 25", body["text"])
            self.assertIn("chờ xác nhận 1", body["text"])
            return {"status": "provider_sent"}

        provider = AsyncMock(side_effect=send)
        self.assertEqual((await self.digest_worker.tick(send=provider))["status"], "provider_sent")
        self.assertEqual(
            (await DigestWorker(self.plugin, clock=lambda: self.digest_clock[0]).tick(send=provider))[
                "status"
            ],
            "idle",
        )
        provider.assert_awaited_once()
        run = (await self.digest_runs())[0]
        read = await self.digests.read_run(self.owner, run["id"])
        self.assertEqual(read["reports"][0]["report"]["artifact"]["current"]["open_tasks"], 25)
        self.assertEqual(read["reports"][0]["report"]["artifact"]["current"]["reported_done"], 1)

    async def test_digest_private_preview_is_web_only_and_does_not_send_before_due(self):
        await self.digest_ready(dm=True)
        made = await self.digest_make(enabled=True, route="zalo", identity_id=self.dm_identity["id"])
        await self.digests.enqueue_preview(self.owner, made["id"], "preview-no-send")
        provider = AsyncMock()
        self.assertEqual((await self.digest_worker.tick(send=provider))["status"], "web_ready")
        provider.assert_not_awaited()

    async def test_digest_atomic_create_and_active_schedule_budget(self):
        await self.digest_ready()
        one, two = await asyncio.gather(self.digest_make(enabled=True), self.digest_make(enabled=True))
        self.assertEqual(one["id"], two["id"])
        await self.digest_make(enabled=True, request_key="synthetic-digest-2")
        await self.digest_make(enabled=True, request_key="synthetic-digest-3")
        with self.assertRaises(CnbError):
            await self.digest_make(enabled=True, request_key="synthetic-digest-4")
        with self.assertRaises(CnbError):
            await self.digest_make(title="SYNTHETIC changed same key", enabled=True)

    async def test_digest_stop_cancels_pending_and_reenable_does_not_revive(self):
        await self.digest_ready()
        made = await self.digest_make(enabled=True)
        pending = await self.digests.enqueue_preview(self.owner, made["id"], "stop-preview")
        await self.digests.toggle(self.owner, made["id"], 1, False)
        self.assertEqual((await self.digest_runs())[0]["status"], "canceled")
        await self.digests.toggle(self.owner, made["id"], 2, True)
        await self.digest_worker.tick()
        self.assertEqual((await self.digest_runs())[0]["id"], pending["id"])
        self.assertEqual((await self.digest_runs())[0]["status"], "canceled")
        with self.assertRaises(CnbError):
            await self.digests.toggle(self.owner, made["id"], 1, False)

    async def test_digest_downtime_records_gap_and_sends_only_latest_slot(self):
        await self.digest_ready(dm=True)
        made = await self.digest_make(enabled=True, route="zalo", identity_id=self.dm_identity["id"])
        first = (await self.digest_schedule(made))["next_run_at"]
        self.digest_clock[0] = first + timedelta(days=3, minutes=5)
        provider = AsyncMock(return_value={"status": "provider_sent"})
        await self.digest_worker.tick(send=provider)
        runs = await self.digest_runs()
        self.assertEqual(sorted(r["status"] for r in runs), ["missed", "provider_sent"])
        self.assertIsNotNone(next(r for r in runs if r["status"] == "missed")["skipped_through"])
        await self.digest_worker.tick(send=provider)
        provider.assert_awaited_once()

    async def test_digest_late_slot_is_missed_without_provider_send(self):
        await self.digest_ready(dm=True)
        made = await self.digest_make(enabled=True, route="zalo", identity_id=self.dm_identity["id"])
        await self.digest_due(made)
        self.digest_clock[0] += timedelta(minutes=16)
        provider = AsyncMock()
        await self.digest_worker.tick(send=provider)
        self.assertEqual((await self.digest_runs())[0]["status"], "missed")
        provider.assert_not_awaited()

    async def test_digest_generation_restart_reuses_artifact_and_sends_once(self):
        await self.digest_ready(dm=True)
        made = await self.digest_make(enabled=True, route="zalo", identity_id=self.dm_identity["id"])
        await self.digest_due(made)
        await self.digest_worker.materialize()
        run = (await self.digest_runs())[0]
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_digest_run SET status='generating',attempts=1 WHERE id=:id"),
                {"id": run["id"]},
            )
        report = await ReportService(self.plugin, clock=lambda: self.digest_clock[0]).generate(
            self.owner, self.project["id"], kind="snapshot", digest_run_id=run["id"]
        )
        provider = AsyncMock(return_value={"status": "provider_sent"})
        await DigestWorker(self.plugin, clock=lambda: self.digest_clock[0]).tick(send=provider)
        read = await self.digests.read_run(self.owner, run["id"])
        self.assertEqual(read["reports"][0]["id"], report["id"])
        self.assertEqual(read["reports"][0]["revision"], 1)
        provider.assert_awaited_once()

    async def test_digest_interrupted_network_is_unknown_no_retry(self):
        await self.digest_ready(dm=True)
        made = await self.digest_make(enabled=True, route="zalo", identity_id=self.dm_identity["id"])
        await self.digest_due(made)
        await self.digest_worker.materialize()
        run = (await self.digest_runs())[0]
        await self.digest_worker.generate(run["id"], self.owner)
        await self.digest_worker.stage(run["id"], self.owner)
        provider = AsyncMock()
        await DigestWorker(self.plugin, clock=lambda: self.digest_clock[0]).tick(send=provider)
        self.assertEqual((await self.digest_runs())[0]["status"], "unknown")
        provider.assert_not_awaited()

    async def test_digest_generation_failures_are_bounded_and_redacted(self):
        await self.digest_ready()
        made = await self.digest_make(enabled=True)
        await self.digest_due(made)
        with patch(
            "cnb_assistant.digest_worker.ReportService.generate",
            new=AsyncMock(side_effect=RuntimeError("SENSITIVE SYNTHETIC")),
        ):
            for _ in range(4):
                await self.digest_worker.tick()
        run = (await self.digest_runs())[0]
        self.assertEqual((run["status"], run["attempts"]), ("error", 3))
        self.assertNotIn("SENSITIVE", str(run))

    async def test_digest_private_permission_revoked_after_stage_blocks_send_but_keeps_web(self):
        await self.digest_ready(dm=True)
        made = await self.digest_make(enabled=True, route="zalo", identity_id=self.dm_identity["id"])
        await self.digest_due(made)
        await self.digest_worker.materialize()
        run = (await self.digest_runs())[0]
        await self.digest_worker.generate(run["id"], self.owner)
        await self.digest_worker.stage(run["id"], self.owner)
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(enabled=False, revision=1)
            )
        provider = AsyncMock()
        self.assertEqual(
            (await self.digest_worker.deliver(run["id"], self.owner, send=provider))["status"], "blocked"
        )
        provider.assert_not_awaited()
        self.assertEqual(len((await self.digests.read_run(self.owner, run["id"]))["reports"]), 1)

    async def test_digest_project_change_and_expiry_cannot_bypass_report_retention(self):
        await self.digest_ready()
        made = await self.digest_make()
        queued = await self.digests.enqueue_preview(self.owner, made["id"], "retention-preview")
        await self.digest_worker.tick()
        ref = (await self.digests.read_run(self.owner, queued["id"]))["reports"][0]
        self.digest_clock[0] += timedelta(days=31)
        service = ReportService(self.plugin, clock=lambda: self.digest_clock[0])
        with self.assertRaises(CnbError):
            await service.read(self.owner, self.project["id"], ref["id"])
        with self.assertRaises(CnbError):
            await service.verify_refs(self.owner, [ref])
        self.assertEqual((await service.list(self.owner, self.project["id"]))["reports"], [])
        await self.digest_worker.prune()
        self.assertEqual((await self.digest_runs())[0]["report_refs"], [])

    async def test_digest_artifact_namespace_preserves_manual_report_and_rejects_override(self):
        await self.digest_ready()
        manual = await ReportService(self.plugin, clock=lambda: self.digest_clock[0]).generate(
            self.owner, self.project["id"], kind="snapshot"
        )
        made = await self.digest_make()
        queued = await self.digests.enqueue_preview(self.owner, made["id"], "namespace-preview")
        await self.digest_worker.tick()
        report = (await self.digests.read_run(self.owner, queued["id"]))["reports"][0]["report"]
        self.assertNotEqual(report["id"], manual["id"])
        with self.assertRaises(CnbError):
            await ReportService(self.plugin).generate(
                self.owner, self.project["id"], period=report["period"], refresh=True
            )
        await ReportService(self.plugin).generate(
            self.owner, self.project["id"], kind="snapshot", refresh=True
        )
        self.assertEqual(len((await self.digests.read_run(self.owner, queued["id"]))["reports"]), 1)

    async def test_digest_two_workers_and_strict_owner_user_route(self):
        await self.digest_ready(dm=True)
        made = await self.digest_make(enabled=True, route="zalo", identity_id=self.dm_identity["id"])
        await self.digest_due(made)
        start, finish = asyncio.Event(), asyncio.Event()

        async def send(body):
            start.set()
            await finish.wait()
            return {"status": "provider_sent"}

        provider = AsyncMock(side_effect=send)
        first = asyncio.create_task(self.digest_worker.tick(send=provider))
        await asyncio.wait_for(start.wait(), 10)
        self.assertEqual(
            (await DigestWorker(self.plugin, clock=lambda: self.digest_clock[0]).tick(send=provider))[
                "status"
            ],
            "busy",
        )
        finish.set()
        await first
        provider.assert_awaited_once()
        # A second actual occurrence exercises the scoped connector API path.
        self.digest_clock[0] = (await self.digest_schedule(made))["next_run_at"] + timedelta(seconds=1)
        connector = AsyncMock(return_value={"status": "provider_sent"})
        with patch("cnb_assistant.digest_worker.ConnectorAdmin.call", new=connector):
            await self.digest_worker.tick()
        args = connector.await_args.args
        self.assertEqual(args[1:3], ("POST", "/accounts/test/owner-dm-reply"))
        self.assertEqual(args[3]["thread_id"], "synthetic-owner")

    async def test_digest_quiet_configuration_and_delayed_delivery_are_enforced(self):
        await self.digest_ready(dm=True)
        with self.assertRaises(CnbError):
            await self.digest_make(
                route="zalo", identity_id=self.dm_identity["id"], quiet_enabled=True, local_time="22:30"
            )
        made = await self.digest_make(
            enabled=True,
            route="zalo",
            identity_id=self.dm_identity["id"],
            quiet_enabled=True,
            local_time="21:59",
        )
        await self.digest_due(made)
        self.digest_clock[0] += timedelta(minutes=2)
        provider = AsyncMock()
        self.assertEqual((await self.digest_worker.tick(send=provider))["status"], "blocked")
        provider.assert_not_awaited()

    async def test_digest_http_owner_only_extra_fields_and_cross_namespace_are_denied(self):
        await self.digest_ready()
        made = await self.digest_make()
        with self.assertRaises(CnbError):
            await self.digests.list(ActorContext("impostor", "customer"))
        with self.assertRaises(CnbError):
            await self.digests.toggle(ActorContext("other", "owner"), made["id"], 1, True)
        app = FastAPI()
        principal = [None]

        @app.middleware("http")
        async def auth(request, call_next):
            request.state.principal = principal[0]
            return await call_next(request)

        app.include_router(routes(self.plugin))
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app=app), base_url="http://test"
        ) as client:
            self.assertEqual((await client.get("/digests")).status_code, 401)
            principal[0] = Principal("impostor", frozenset({CHAT}))
            self.assertEqual((await client.get("/digests")).status_code, 401)
            principal[0] = Principal(self.owner.subject, frozenset({ADMIN}))
            self.assertEqual((await client.get("/digests")).status_code, 200)
            self.assertEqual(
                (
                    await client.post("/digests", json={**self.digest_values(), "owner_subject": "other"})
                ).status_code,
                422,
            )

    async def test_digest_source_deleted_between_stage_and_send_blocks_private_output(self):
        await self.digest_ready(dm=True)
        source = await self.plugin.source(
            self.owner,
            {
                "project_id": self.project["id"],
                "title": "SYNTHETIC source",
                "body": "SYNTHETIC task evidence",
            },
        )
        await WorkService(self.plugin).create_task(
            self.owner,
            self.project["id"],
            {
                "title": "SYNTHETIC task evidence",
                "source_id": source["id"],
                "line": 1,
                "quote": "SYNTHETIC task evidence",
            },
        )
        made = await self.digest_make(enabled=True, route="zalo", identity_id=self.dm_identity["id"])
        await self.digest_due(made)
        await self.digest_worker.materialize()
        run = (await self.digest_runs())[0]
        self.assertEqual((await self.digest_worker.generate(run["id"], self.owner))["status"], "ready")
        await self.digest_worker.stage(run["id"], self.owner)
        await MemoryService(self.plugin).delete_source(self.owner, self.project["id"], source["id"], 1)
        provider = AsyncMock()
        self.assertEqual(
            (await self.digest_worker.deliver(run["id"], self.owner, send=provider))["status"], "blocked"
        )
        provider.assert_not_awaited()
        with self.assertRaises(CnbError):
            await self.digests.read_run(self.owner, run["id"])

    async def test_digest_disabled_after_stage_and_global_switch_prevent_network(self):
        await self.digest_ready(dm=True)
        for global_off in (False, True):
            await self.digest_worker.metadata()
            made = await self.digest_make(
                enabled=True,
                route="zalo",
                identity_id=self.dm_identity["id"],
                request_key=f"stage-stop-{global_off}",
            )
            await self.digest_due(made)
            await self.digest_worker.materialize()
            run = next(r for r in await self.digest_runs() if r["schedule_id"] == made["id"])
            await self.digest_worker.generate(run["id"], self.owner)
            await self.digest_worker.stage(run["id"], self.owner)
            if global_off:
                self.plugin.ctx.config["digests_enabled"] = False
            else:
                await self.digests.toggle(self.owner, made["id"], 1, False)
            provider = AsyncMock()
            self.assertEqual(
                (await self.digest_worker.deliver(run["id"], self.owner, send=provider))["status"], "blocked"
            )
            provider.assert_not_awaited()

    async def test_digest_consecutive_slots_keep_separate_reports_and_correct_period(self):
        await self.digest_ready()
        made = await self.digest_make(enabled=True, report_kind="daily", previous=True)
        await self.digest_due(made)
        await self.digest_worker.tick()
        first = (await self.digest_runs())[0]
        first_ref = (await self.digests.read_run(self.owner, first["id"]))["reports"][0]
        self.digest_clock[0] = (await self.digest_schedule(made))["next_run_at"] + timedelta(seconds=1)
        await self.digest_worker.tick()
        second = (await self.digest_runs())[0]
        second_ref = (await self.digests.read_run(self.owner, second["id"]))["reports"][0]
        self.assertNotEqual(first_ref["id"], second_ref["id"])
        self.assertNotEqual(
            first_ref["report"]["artifact"]["window"]["start"],
            second_ref["report"]["artifact"]["window"]["start"],
        )
        self.assertEqual(
            first_ref["id"], (await self.digests.read_run(self.owner, first["id"]))["reports"][0]["id"]
        )
