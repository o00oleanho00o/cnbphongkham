"""Calendar report data and deletion gates on disposable PostgreSQL."""

from datetime import UTC, date, datetime, timedelta
from unittest.mock import AsyncMock, patch

import httpx
from cnb_assistant.assistant_profile import DEFAULTS, AssistantProfile
from cnb_assistant.chat import OwnerChat
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.owner_conversations import OwnerConversations
from cnb_assistant.owner_dm import OwnerDM
from cnb_assistant.reports import ReportService
from cnb_assistant.routes import routes
from cnb_assistant.tests.project_brief_cases import tool_results
from cnb_assistant.work import WorkService
from fastapi import FastAPI
from sqlalchemy import text

from agent_app.auth import ADMIN, CHAT, Principal
from agentcore.harness.model.scripted import ScriptedModel, calls, reply, tool_call


class ReportCases:
    def report_model(self, *, workspace=False):
        args = {"kind": "weekly", **({"project_id": self.project["id"]} if workspace else {})}
        return ScriptedModel(
            [calls(tool_call("cnb_generate_report", args)), reply("SYNTHETIC saved private report")]
        )

    async def test_report_tool_requires_explicit_current_request_and_feature_flag(self):
        for enabled, message, expected in [
            (False, "Tạo báo cáo tuần", False),
            (True, "Báo cáo là gì?", False),
            (True, "Đừng tạo báo cáo", False),
            (True, "Tạo báo cáo tuần", True),
        ]:
            self.plugin.ctx.config = {"report_generation_enabled": enabled}

            def check(request):
                self.assertEqual("cnb_generate_report" in {t.name for t in request.tools}, expected)
                return reply("SYNTHETIC chưa tạo")

            result = await OwnerChat(self.plugin).chat(
                self.owner, self.project["id"], message, model=ScriptedModel([check])
            )
            self.assertEqual(result["report_refs"], [])
            if message.startswith("Tạo"):
                self.assertIn("Chưa có bản báo cáo", result["text"])

    async def test_report_web_chat_creates_real_artifact_and_persists_receipt_and_history_dependencies(self):
        self.plugin.ctx.config = {"report_generation_enabled": True}
        chat = OwnerConversations(self.plugin)
        sid = (await chat.create(self.owner, self.project["id"]))["id"]
        result = await chat.ask(
            self.owner, self.project["id"], sid, "Tạo báo cáo tuần", "report-web", model=self.report_model()
        )
        self.assertEqual(len(result["report_refs"]), 1)
        ref = result["report_refs"][0]
        self.assertEqual(
            (
                await ReportService(self.plugin).read(
                    self.owner, self.project["id"], ref["id"], ref["revision"]
                )
            )["artifact"]["kind"],
            "weekly",
        )
        self.assertTrue(
            (
                await chat.ask(
                    self.owner,
                    self.project["id"],
                    sid,
                    "Tạo báo cáo tuần",
                    "report-web",
                    model=ScriptedModel([]),
                )
            )["duplicate"]
        )
        follow = await chat.ask(
            self.owner,
            self.project["id"],
            sid,
            "Giải thích thêm",
            "report-follow",
            model=ScriptedModel([reply("SYNTHETIC followup")]),
        )
        self.assertEqual(follow["report_refs"], [ref])
        self.assertEqual(
            (await chat.turns(self.owner, self.project["id"], sid))["turns"][1]["report_refs"], [ref]
        )
        await ReportService(self.plugin).generate(self.owner, self.project["id"], kind="weekly", refresh=True)
        with self.assertRaises(CnbError):
            await chat.ask(
                self.owner, self.project["id"], sid, "Tạo báo cáo tuần", "report-web", model=ScriptedModel([])
            )

        def no_stale(request):
            self.assertNotIn("SYNTHETIC followup", request.model_dump_json())
            return reply("SYNTHETIC new topic")

        await chat.ask(
            self.owner, self.project["id"], sid, "Xin chào", "fresh-topic", model=ScriptedModel([no_stale])
        )

    async def test_report_tool_cannot_choose_another_web_project_or_spoof_internal_origin(self):
        self.plugin.ctx.config = {"report_generation_enabled": True}
        other = await self.other_brief_project()
        for args in [{"project_id": other["id"]}, {"origin_event_id": "spoof"}]:

            def check(request):
                self.assertTrue(tool_results(request, "cnb_generate_report")[-1].is_error)
                return reply("SYNTHETIC denied")

            result = await OwnerChat(self.plugin).chat(
                self.owner,
                self.project["id"],
                "Tạo báo cáo",
                model=ScriptedModel([calls(tool_call("cnb_generate_report", args)), check]),
            )
            self.assertEqual(result["report_refs"], [])
        self.assertEqual((await ReportService(self.plugin).list(self.owner, other["id"]))["reports"], [])

    async def test_report_dm_prepared_restart_sends_one_private_receipt_and_retention_deletes_artifact(self):
        await self.dm_enabled()
        self.plugin.ctx.config["report_generation_enabled"] = True
        event = await self.dm_message(body="Tạo báo cáo tuần")
        self.assertEqual(
            (await OwnerDM(self.plugin).prepare_one(model=self.report_model(workspace=True)))["status"],
            "prepared",
        )
        saved = (await ReportService(self.plugin).list(self.owner, self.project["id"]))["reports"][0]
        self.assertEqual(
            (await ReportService(self.plugin).read(self.owner, self.project["id"], saved["id"]))["artifact"][
                "origin"
            ],
            "owner_dm",
        )
        sender = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual(
            (await OwnerDM(self.plugin).tick(model=ScriptedModel([]), send=sender))["status"], "provider_sent"
        )
        self.assertIn("Bản lưu riêng trên Web", sender.await_args.args[0]["text"])
        self.assertLessEqual(len(sender.await_args.args[0]["text"]), 3500)
        self.assertEqual(sender.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertTrue((await self.dm_message(body="Tạo báo cáo tuần"))["duplicate"])
        self.assertEqual((await OwnerDM(self.plugin).tick(send=sender))["status"], "idle")
        sender.assert_awaited_once()
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        with self.assertRaises(CnbError):
            await ReportService(self.plugin).read(self.owner, self.project["id"], saved["id"])

    async def test_report_web_promotion_survives_dm_event_deletion_and_later_dm_refresh(self):
        await self.dm_enabled()
        event = await self.dm_message()
        service = ReportService(self.plugin)
        made = await service.generate(
            self.owner, self.project["id"], kind="snapshot", origin_event_id=event["event_id"]
        )
        self.assertTrue(
            (await service.generate(self.owner, self.project["id"], kind="snapshot"))["duplicate"]
        )
        self.assertEqual(
            (await service.read(self.owner, self.project["id"], made["id"]))["artifact"]["origin"], "web"
        )
        await service.generate(
            self.owner, self.project["id"], kind="snapshot", refresh=True, origin_event_id=event["event_id"]
        )
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        self.assertEqual(
            (await service.read(self.owner, self.project["id"], made["id"]))["artifact"]["origin"], "web"
        )
        with self.assertRaises(CnbError):
            await service.generate(
                self.owner, self.project["id"], kind="snapshot", origin_event_id=event["event_id"]
            )

    async def test_report_new_dm_origin_retargets_cache_and_preserves_on_old_event_expiry(self):
        await self.dm_enabled()
        old = await self.dm_message()
        new = await self.dm_message(mid="new-report-origin")
        service = ReportService(self.plugin)
        made = await service.generate(
            self.owner, self.project["id"], kind="snapshot", origin_event_id=old["event_id"]
        )
        self.assertTrue(
            (
                await service.generate(
                    self.owner, self.project["id"], kind="snapshot", origin_event_id=new["event_id"]
                )
            )["duplicate"]
        )
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": old["event_id"]},
            )
        self.assertEqual((await service.read(self.owner, self.project["id"], made["id"]))["revision"], 2)

    async def test_report_dm_refresh_before_send_blocks_stale_receipt(self):
        await self.dm_enabled()
        self.plugin.ctx.config["report_generation_enabled"] = True
        event = await self.dm_message(body="Tạo báo cáo tuần")
        await OwnerDM(self.plugin).prepare_one(model=self.report_model(workspace=True))
        await ReportService(self.plugin).generate(self.owner, self.project["id"], kind="weekly", refresh=True)
        sender = AsyncMock()
        self.assertEqual(
            (await OwnerDM(self.plugin).deliver(event["event_id"], send=sender))["status"], "canceled"
        )
        sender.assert_not_awaited()

    async def test_report_web_save_failure_does_not_leave_running_turn(self):
        chat = OwnerConversations(self.plugin)
        sid = (await chat.create(self.owner, self.project["id"]))["id"]
        with (
            patch.object(chat, "_save", side_effect=CnbError(409, "SYNTHETIC invalidated")),
            self.assertRaises(CnbError),
        ):
            await chat.ask(
                self.owner,
                self.project["id"],
                sid,
                "Xin chào",
                "failed-save",
                model=ScriptedModel([reply("SYNTHETIC answer")]),
            )
        self.assertEqual(
            (await chat.turns(self.owner, self.project["id"], sid))["turns"][0]["status"], "failed"
        )

    async def test_report_deletion_redacts_answers_without_rewriting_delivery_outcome(self):
        await self.dm_enabled()
        self.plugin.ctx.config["report_generation_enabled"] = True
        task = await WorkService(self.plugin).create_task(
            self.owner, self.project["id"], {"title": "SYNTHETIC DELETE ME"}
        )
        for n, outcome in enumerate(["provider_sent", "unknown"]):
            await self.dm_message(mid=f"report-outcome-{n}", body="Tạo báo cáo tuần")
            sender = AsyncMock(return_value={"status": outcome})
            self.assertEqual(
                (await OwnerDM(self.plugin).tick(model=self.report_model(workspace=True), send=sender))[
                    "status"
                ],
                outcome,
            )
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_task WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": task["id"]},
            )
        rows = await self.plugin._all(
            "SELECT status,prepared_text,report_refs FROM agent_rt.cnb_owner_dm_reply WHERE tenant_id=:tenant AND agent=:agent ORDER BY created_at",
            {},
        )
        self.assertEqual([r["status"] for r in rows], ["provider_sent", "unknown"])
        self.assertTrue(all(r["prepared_text"] is None and r["report_refs"] == [] for r in rows))

    async def test_calendar_report_filters_activity_and_separates_current_backlog(self):
        work = WorkService(self.plugin)
        items = [
            await work.create_task(self.owner, self.project["id"], {"title": f"SYNTHETIC report item {n}"})
            for n in range(4)
        ]
        await work.change_task(
            self.owner,
            self.project["id"],
            items[0]["id"],
            {"state": "reported_done", "revision": 1, "reason": "SYNTHETIC claim"},
        )
        await work.change_task(
            self.owner,
            self.project["id"],
            items[0]["id"],
            {"state": "completed", "revision": 2, "reason": "SYNTHETIC owner verified"},
        )
        async with self.engine.begin() as conn:
            for item, when in zip(
                items,
                ["2026-12-01 00:00+00", "2026-12-06 17:00+00", "2026-12-08 00:00+00", "2026-12-13 17:00+00"],
            ):
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_task SET created_at=CAST(:at AS timestamptz) WHERE tenant_id=:tenant AND id=:id"
                    ),
                    {"tenant": self.tenant, "id": item["id"], "at": when},
                )
            await conn.execute(
                text("UPDATE agent_rt.cnb_task_change SET at='2026-12-09 00:00+00' WHERE tenant_id=:tenant"),
                {"tenant": self.tenant},
            )
        service = ReportService(self.plugin, clock=lambda: datetime(2026, 12, 12, 12, tzinfo=UTC))
        made = await service.generate(
            self.owner, self.project["id"], kind="weekly", anchor_date=date(2026, 12, 8)
        )
        result = await service.read(self.owner, self.project["id"], made["id"])
        activity = result["artifact"]["activity"]
        self.assertEqual(activity["tasks_created"], 2)
        self.assertEqual(
            (activity["reported_done_tasks"], activity["completed_tasks"], activity["changes_total"]),
            (1, 1, 2),
        )
        self.assertEqual(result["artifact"]["current"]["open_tasks"], 3)
        self.assertEqual(result["artifact"]["window"]["observed_until"], "2026-12-12 12:00:00+00:00")
        self.assertNotIn(items[0]["id"], result["body"])
        self.assertNotIn("reported_done", result["body"])

    async def test_calendar_report_refresh_cache_and_revision(self):
        clock = [datetime(2026, 12, 12, tzinfo=UTC)]
        service = ReportService(self.plugin, clock=lambda: clock[0])
        made = await service.generate(self.owner, self.project["id"], kind="snapshot")
        self.assertTrue(
            (await service.generate(self.owner, self.project["id"], kind="snapshot"))["duplicate"]
        )
        await service.generate(self.owner, self.project["id"], kind="snapshot", refresh=True)
        with self.assertRaises(CnbError):
            await service.read(self.owner, self.project["id"], made["id"], 1)
        clock[0] += timedelta(minutes=6)
        self.assertFalse(
            (await service.generate(self.owner, self.project["id"], kind="snapshot"))["duplicate"]
        )
        self.assertEqual((await service.read(self.owner, self.project["id"], made["id"]))["revision"], 3)

    async def test_calendar_report_counts_full_work_and_bounds_rendered_rows(self):
        async with self.engine.begin() as conn:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_task(tenant_id,agent,id,project_id,title)
              SELECT :tenant,:agent,'synthetic-report-'||n,:project,'SYNTHETIC bounded report item' FROM generate_series(1,111) n"""),
                {"tenant": self.tenant, "agent": self.plugin.agent, "project": self.project["id"]},
            )
        service = ReportService(self.plugin)
        made = await service.generate(self.owner, self.project["id"], kind="snapshot")
        result = await service.read(self.owner, self.project["id"], made["id"])
        self.assertEqual(result["artifact"]["current"]["open_tasks"], 111)
        self.assertEqual(len(result["artifact"]["current"]["tasks"]), 100)
        self.assertIn("100/111", result["body"])

    async def test_calendar_report_task_log_deletion_invalidates_artifact(self):
        task = await WorkService(self.plugin).create_task(
            self.owner, self.project["id"], {"title": "SYNTHETIC activity"}
        )
        await WorkService(self.plugin).change_task(
            self.owner,
            self.project["id"],
            task["id"],
            {"state": "reported_done", "revision": 1, "reason": "SYNTHETIC claim"},
        )
        service = ReportService(self.plugin)
        made = await service.generate(self.owner, self.project["id"], kind="weekly")
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_task_change WHERE tenant_id=:tenant AND task_id=:id"),
                {"tenant": self.tenant, "id": task["id"]},
            )
        with self.assertRaises(CnbError):
            await service.read(self.owner, self.project["id"], made["id"])
        row = (
            await self.plugin._all(
                "SELECT body,artifact FROM agent_rt.cnb_report WHERE tenant_id=:tenant AND agent=:agent AND id=:id",
                {"id": made["id"]},
            )
        )[0]
        self.assertEqual(row, {"body": "", "artifact": {}})

    async def test_calendar_report_deleted_input_redacts_derived_web_and_dm(self):
        await self.dm_enabled()
        task = await WorkService(self.plugin).create_task(
            self.owner, self.project["id"], {"title": "SYNTHETIC REPORT SECRET"}
        )
        service = ReportService(self.plugin)
        made = await service.generate(self.owner, self.project["id"], kind="snapshot")
        refs = '[{"project_id":"' + self.project["id"] + '","id":"' + made["id"] + '","revision":1}]'
        chat = OwnerConversations(self.plugin)
        sid = (await chat.create(self.owner, self.project["id"]))["id"]
        turn = await chat.ask(
            self.owner,
            self.project["id"],
            sid,
            "SYNTHETIC report question",
            "synthetic-report-link",
            model=ScriptedModel([reply("SYNTHETIC REPORT SECRET")]),
        )
        event = await self.dm_message(body="SYNTHETIC private question")
        await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([reply("SYNTHETIC REPORT SECRET")]))
        async with self.engine.begin() as conn:
            for table, column, identifier in [
                ("cnb_chat_turn", "id", turn["turn_id"]),
                ("cnb_owner_dm_reply", "event_id", event["event_id"]),
            ]:
                await conn.execute(
                    text(
                        f"UPDATE agent_rt.{table} SET report_refs=CAST(:refs AS jsonb) WHERE tenant_id=:tenant AND {column}=:id"
                    ),
                    {"tenant": self.tenant, "id": identifier, "refs": refs},
                )
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_task WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": task["id"]},
            )
        self.assertEqual(
            (await chat.turns(self.owner, self.project["id"], sid))["turns"][0]["status"], "redacted"
        )
        rows = await self.plugin._all(
            "SELECT prepared_text,report_refs FROM agent_rt.cnb_owner_dm_reply WHERE tenant_id=:tenant AND agent=:agent AND event_id=:id",
            {"id": event["event_id"]},
        )
        self.assertEqual(rows, [{"prepared_text": None, "report_refs": []}])
        sender = AsyncMock()
        self.assertEqual(
            (await OwnerDM(self.plugin).deliver(event["event_id"], send=sender))["status"], "idle"
        )
        sender.assert_not_awaited()

    async def test_calendar_report_refs_require_current_version_scope_and_canonical_owner(self):
        await AssistantProfile(self.plugin).save(self.owner, dict(DEFAULTS))
        service = ReportService(self.plugin)
        made = await service.generate(self.owner, self.project["id"], kind="snapshot")
        ref = {"project_id": self.project["id"], "id": made["id"], "revision": 1}
        await service.verify_refs(self.owner, [ref])
        with self.assertRaises(CnbError):
            await service.read(ActorContext("other", "owner"), self.project["id"], made["id"])
        with self.assertRaises(CnbError):
            await service.verify_refs(self.owner, [{**ref, "project_id": "other"}])
        await service.generate(self.owner, self.project["id"], kind="snapshot", refresh=True)
        with self.assertRaises(CnbError):
            await service.verify_refs(self.owner, [ref])

    async def test_calendar_report_http_auth_dates_and_extra_fields(self):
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
        url = f"/projects/{self.project['id']}/reports"
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://synthetic"
        ) as client:
            for token in ("", "customer"):
                self.assertEqual(
                    (
                        await client.post(url, json={"kind": "weekly"}, headers={"Authorization": token})
                    ).status_code,
                    401,
                )
            for body in [
                {"kind": "daily", "anchor_date": "bad-date"},
                {"kind": "weekly", "owner_subject": "spoof"},
                {"kind": "daily", "period": "daily:test"},
                {"kind": "daily", "anchor_date": "2099-01-01"},
            ]:
                self.assertEqual(
                    (await client.post(url, json=body, headers={"Authorization": "owner"})).status_code, 422
                )
            made = await client.post(url, json={"kind": "weekly"}, headers={"Authorization": "owner"})
            self.assertEqual(made.status_code, 201, made.text)
            self.assertEqual(
                (await client.get(url + "/" + made.json()["id"], headers={"Authorization": "owner"})).json()[
                    "artifact"
                ]["kind"],
                "weekly",
            )
