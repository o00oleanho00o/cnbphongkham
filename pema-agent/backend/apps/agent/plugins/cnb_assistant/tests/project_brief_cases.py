"""Private project discussion/comparison journeys on a disposable database."""

import json
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import httpx
from cnb_assistant.assistant_profile import DEFAULTS, AssistantProfile
from cnb_assistant.chat import OwnerChat
from cnb_assistant.commitments import CommitmentService
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.memory import MemoryService
from cnb_assistant.owner_dm import OwnerDM
from cnb_assistant.plugin import CnbPlugin
from cnb_assistant.project_briefs import ProjectBriefs
from cnb_assistant.routes import routes
from cnb_assistant.work import WorkService
from fastapi import FastAPI
from sqlalchemy import text

from agent_app.auth import ADMIN, CHAT, Principal
from agentcore.harness.model.scripted import ScriptedModel, calls, reply, tool_call
from agentcore.messages import ToolResultBlock


def tool_results(request, name):
    return [
        b
        for message in request.messages
        for b in message.blocks
        if isinstance(b, ToolResultBlock) and b.name == name
    ]


class ProjectBriefCases:
    async def other_brief_project(self):
        return await self.plugin.create_project(self.owner, {"title": "SYNTHETIC Beta", "retention_days": 30})

    async def archive_brief_project(self, project):
        await self.plugin.update_project(
            self.owner,
            project["id"],
            {
                "title": project.get("title", "SYNTHETIC Alpha"),
                "revision": 1,
                "status": "archived",
                "retention_days": 30,
            },
        )

    async def test_project_brief_compares_full_counts_without_confusing_reported_done_or_missing_data(self):
        other = await self.other_brief_project()
        async with self.engine.begin() as conn:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_task(tenant_id,agent,id,project_id,title,state,due_at)
              SELECT :tenant,:agent,'synthetic-state-'||state,:project,'SYNTHETIC '||state,state,
                CASE WHEN state='waiting' THEN NULL ELSE now()-interval '1 day' END
              FROM unnest(ARRAY['open','reported_done','waiting','completed','canceled']) state"""),
                {"tenant": self.tenant, "agent": self.plugin.agent, "project": self.project["id"]},
            )
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_task(tenant_id,agent,id,project_id,title,due_at)
              SELECT :tenant,:agent,'synthetic-extra-'||n,:project,'SYNTHETIC future work',now()+interval '3 days'
              FROM generate_series(1,25) n"""),
                {"tenant": self.tenant, "agent": self.plugin.agent, "project": self.project["id"]},
            )
        result = await ProjectBriefs(self.plugin).compare(self.owner, [other["id"], self.project["id"]])
        empty, filled = result["projects"]
        self.assertEqual([r["id"] for r in result["projects"]], [other["id"], self.project["id"]])
        self.assertEqual(filled["open_tasks"], 28)
        self.assertEqual(filled["overdue_unconfirmed"], 2)
        self.assertEqual(
            (filled["reported_done"], filled["waiting_tasks"], filled["tasks_without_due"]), (1, 1, 1)
        )
        self.assertEqual(empty["open_tasks"], 0)
        self.assertIsNone(empty["last_received_at"])
        self.assertEqual(empty["as_of"], filled["as_of"])
        self.assertNotIn("as_of", result["basis"])
        self.assertEqual(result["external_messages_sent"], 0)

    async def test_project_brief_denies_customer_other_owner_namespace_archived_and_duplicate_ids(self):
        await AssistantProfile(self.plugin).save(self.owner, dict(DEFAULTS))
        service = ProjectBriefs(self.plugin)
        for actor in (ActorContext("spoof", "customer"), ActorContext("another", "owner")):
            with self.assertRaises(CnbError):
                await service.compare(actor, [self.project["id"]])
        for ids in (
            [],
            [self.project["id"]] * 2,
            [self.project["id"]] * 5,
            [self.project["id"], "unseen-project"],
        ):
            with self.assertRaises(CnbError):
                await service.compare(self.owner, ids)
        alien = CnbPlugin(
            SimpleNamespace(
                database=SimpleNamespace(
                    engine=self.engine, tenant_id="another-tenant", agent=self.plugin.agent
                )
            )
        )
        with self.assertRaises(CnbError):
            await ProjectBriefs(alien).compare(self.owner, [self.project["id"]])
        await self.archive_brief_project(self.project)
        with self.assertRaises(CnbError):
            await service.compare(self.owner, [self.project["id"]])

    async def test_project_brief_http_is_private_bounded_and_rejects_actor_override(self):
        await AssistantProfile(self.plugin).save(self.owner, dict(DEFAULTS))
        app = FastAPI()

        @app.middleware("http")
        async def auth(request, call_next):
            token = request.headers.get("Authorization", "")
            if token:
                request.state.principal = Principal(
                    self.owner.subject if token != "other" else "another",
                    frozenset({CHAT if token == "customer" else ADMIN}),
                )
            return await call_next(request)

        app.include_router(routes(self.plugin))
        body = {"project_ids": [self.project["id"]]}
        async with httpx.AsyncClient(
            transport=httpx.ASGITransport(app), base_url="http://synthetic"
        ) as client:
            self.assertEqual((await client.post("/project-briefs", json=body)).status_code, 401)
            for token, status in [("customer", 401), ("other", 403), ("owner", 200)]:
                self.assertEqual(
                    (
                        await client.post("/project-briefs", json=body, headers={"Authorization": token})
                    ).status_code,
                    status,
                )
            for invalid in (
                {"project_ids": []},
                {"project_ids": ["x"] * 5},
                {**body, "owner_subject": "another"},
            ):
                self.assertEqual(
                    (
                        await client.post("/project-briefs", json=invalid, headers={"Authorization": "owner"})
                    ).status_code,
                    422,
                )

    async def test_project_brief_project_bound_web_chat_cannot_read_other_project(self):
        other = await self.other_brief_project()

        def check(request):
            results = tool_results(request, "cnb_project_brief")
            self.assertTrue(results[-1].is_error)
            self.assertNotIn("SYNTHETIC Beta", results[-1].content)
            return reply("Bạn chọn đúng phạm vi dự án để xem nhé.")

        result = await OwnerChat(self.plugin).chat(
            self.owner,
            self.project["id"],
            "Xem dự án khác",
            model=ScriptedModel(
                [calls(tool_call("cnb_project_brief", {"project_ids": [other["id"]]})), check]
            ),
        )
        self.assertEqual(result["project_refs"], [])
        self.assertEqual(result["external_messages_sent"], 0)

    async def test_project_brief_web_uses_server_project_without_asking_owner_for_opaque_id(self):
        def check(request):
            block = tool_results(request, "cnb_project_brief")[-1]
            self.assertFalse(block.is_error)
            data = json.loads(block.content)
            self.assertEqual([p["id"] for p in data["projects"]], [self.project["id"]])
            self.assertEqual(data["projects"][0]["open_tasks"], 0)
            return reply("Dự án đang mở chưa có công việc được ghi nhận.")

        result = await OwnerChat(self.plugin).chat(
            self.owner,
            self.project["id"],
            "Tình hình dự án đang mở?",
            model=ScriptedModel([calls(tool_call("cnb_project_brief", {})), check]),
        )
        self.assertEqual(result["project_refs"], [{"project_id": self.project["id"], "revision": 1}])

    async def test_project_brief_owner_dm_comparison_restarts_and_sends_once_only_to_owner(self):
        await self.dm_enabled()
        other = await self.other_brief_project()
        await WorkService(self.plugin).create_task(self.owner, other["id"], {"title": "SYNTHETIC Beta work"})
        event = await self.dm_message(body="So sánh hai dự án và nói rõ việc chờ xác nhận")

        def check(request):
            data = json.loads(tool_results(request, "cnb_project_brief")[-1].content)
            self.assertEqual([p["open_tasks"] for p in data["projects"]], [0, 1])
            self.assertNotIn("cnb_create_task", {tool.name for tool in request.tools})
            return reply(
                "Ảnh chụp hiện tại: Alpha chưa có việc ghi nhận; Beta có1việc chưa xác nhận xong. Chưa có căn cứ tính phần trăm tiến độ."
            )

        model = ScriptedModel(
            [
                calls(tool_call("cnb_projects", {})),
                calls(tool_call("cnb_project_brief", {"project_ids": [self.project["id"], other["id"]]})),
                check,
            ]
        )
        self.assertEqual((await OwnerDM(self.plugin).prepare_one(model=model))["status"], "prepared")
        sender = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual(
            (await OwnerDM(self.plugin).deliver(event["event_id"], send=sender))["status"], "provider_sent"
        )
        self.assertEqual(sender.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertEqual((await OwnerDM(self.plugin).tick(send=sender))["status"], "idle")
        self.assertTrue(
            (await self.dm_message(body="So sánh hai dự án và nói rõ việc chờ xác nhận"))["duplicate"]
        )
        sender.assert_awaited_once()

    async def test_project_brief_archive_after_prepare_blocks_private_delivery(self):
        await self.dm_enabled()
        other = await self.other_brief_project()
        event = await self.dm_message(body="Tình hình Beta?")
        model = ScriptedModel(
            [
                calls(tool_call("cnb_project_brief", {"project_ids": [other["id"]]})),
                reply("SYNTHETIC Beta summary"),
            ]
        )
        await OwnerDM(self.plugin).prepare_one(model=model)
        await self.archive_brief_project(other)
        sender = AsyncMock()
        self.assertEqual(
            (await OwnerDM(self.plugin).deliver(event["event_id"], send=sender))["status"], "canceled"
        )
        sender.assert_not_awaited()

    async def test_project_brief_legacy_unverified_history_and_prepared_reply_are_not_reused(self):
        await self.dm_enabled()
        old = await self.dm_message(body="SYNTHETIC old question")
        async with self.engine.begin() as conn:
            await conn.execute(
                text("""UPDATE agent_rt.cnb_owner_dm_reply SET status='provider_sent',
              prepared_text='SYNTHETIC_LEGACY_UNVERIFIED' WHERE tenant_id=:tenant AND agent=:agent AND event_id=:id"""),
                {"tenant": self.tenant, "agent": self.plugin.agent, "id": old["event_id"]},
            )
        await self.dm_message(mid="new-after-legacy", body="Xin chào trong lượt mới")

        def check(request):
            self.assertNotIn("SYNTHETIC_LEGACY_UNVERIFIED", request.model_dump_json())
            return reply("Xin chào, mình có thể hỗ trợ gì?")

        sender = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual(
            (await OwnerDM(self.plugin).tick(model=ScriptedModel([check]), send=sender))["status"],
            "provider_sent",
        )
        pending = await self.dm_message(mid="old-prepared", body="SYNTHETIC pending")
        async with self.engine.begin() as conn:
            await conn.execute(
                text("""UPDATE agent_rt.cnb_owner_dm_reply SET prepared_text='SYNTHETIC_LEGACY_UNVERIFIED'
              WHERE tenant_id=:tenant AND agent=:agent AND event_id=:id"""),
                {"tenant": self.tenant, "agent": self.plugin.agent, "id": pending["event_id"]},
            )
        self.assertEqual(
            (await OwnerDM(self.plugin).deliver(pending["event_id"], send=sender))["status"], "canceled"
        )
        sender.assert_awaited_once()

    async def test_project_brief_archive_during_inference_cancels_and_conflicting_revisions_fail(self):
        await self.dm_enabled()
        other = await self.other_brief_project()
        await self.dm_message(body="Tình hình Beta?")

        async def changed(*args, **kwargs):
            await self.archive_brief_project(other)
            return {
                "text": "SYNTHETIC stale summary",
                "citations": [],
                "project_refs": [{"project_id": other["id"], "revision": 1}],
            }

        sender = AsyncMock()
        with patch("cnb_assistant.owner_dm.OwnerChat.chat", side_effect=changed):
            self.assertEqual((await OwnerDM(self.plugin).tick(send=sender))["status"], "canceled")
        sender.assert_not_awaited()
        with self.assertRaises(CnbError):
            await ProjectBriefs(self.plugin).verify(
                self.owner,
                [
                    {"project_id": self.project["id"], "revision": 2},
                    {"project_id": self.project["id"], "revision": 1},
                ],
            )

    async def test_project_brief_archived_history_is_not_reused_for_followup(self):
        await self.dm_enabled()
        other = await self.other_brief_project()
        await self.dm_message(body="Tình hình Beta?")
        sender = AsyncMock(return_value={"status": "provider_sent"})
        await OwnerDM(self.plugin).tick(
            model=ScriptedModel(
                [
                    calls(tool_call("cnb_project_brief", {"project_ids": [other["id"]]})),
                    reply("SYNTHETIC_OLD_PROJECT_MARKER"),
                ]
            ),
            send=sender,
        )
        await self.archive_brief_project(other)
        await self.dm_message(mid="new-topic", body="Mình muốn hỏi việc khác")

        def check(request):
            self.assertNotIn("SYNTHETIC_OLD_PROJECT_MARKER", request.model_dump_json())
            return reply("Bạn muốn xem dự án nào?")

        self.assertEqual(
            (await OwnerDM(self.plugin).tick(model=ScriptedModel([check]), send=sender))["status"],
            "provider_sent",
        )

    async def test_project_brief_work_sources_are_cited_and_deletion_blocks_prepared_answer(self):
        await self.dm_enabled()
        source = await self.plugin.source(
            self.owner,
            {
                "project_id": self.project["id"],
                "title": "SYNTHETIC work evidence",
                "body": "SYNTHETIC private milestone",
            },
        )
        await WorkService(self.plugin).create_task(
            self.owner,
            self.project["id"],
            {
                "title": "SYNTHETIC private milestone",
                "source_id": source["id"],
                "line": 1,
                "quote": "SYNTHETIC private milestone",
            },
        )
        await CommitmentService(self.plugin).create(
            self.owner,
            self.project["id"],
            {"source_id": source["id"], "line": 1, "quote": "SYNTHETIC private milestone"},
        )
        event = await self.dm_message(body="Những công việc và cam kết nào đang mở?")
        await OwnerDM(self.plugin).prepare_one(
            model=ScriptedModel(
                [
                    calls(tool_call("cnb_work", {"project_id": self.project["id"]})),
                    reply("SYNTHETIC private milestone remains open"),
                ]
            )
        )
        rows = await self.plugin._all(
            "SELECT citations FROM agent_rt.cnb_owner_dm_reply WHERE tenant_id=:tenant AND agent=:agent AND event_id=:id",
            {"id": event["event_id"]},
        )
        self.assertEqual([c["source_id"] for c in rows[0]["citations"]], [source["id"]])
        await MemoryService(self.plugin).delete_source(self.owner, self.project["id"], source["id"], 1)
        sender = AsyncMock()
        self.assertEqual(
            (await OwnerDM(self.plugin).deliver(event["event_id"], send=sender))["status"], "idle"
        )
        sender.assert_not_awaited()
