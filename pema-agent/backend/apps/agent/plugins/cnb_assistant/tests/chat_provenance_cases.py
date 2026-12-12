"""Saved chat reads, retries and follow-ups recheck canonical project/source dependencies."""

import asyncio
import json
import time
from unittest.mock import patch

from cnb_assistant.assistant_profile import DEFAULTS, AssistantProfile
from cnb_assistant.chat import OwnerChat
from cnb_assistant.documents import DocumentService
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.owner_conversations import OwnerConversations
from cnb_assistant.tests.project_brief_cases import tool_results
from sqlalchemy import text

from agentcore.harness.model.scripted import ScriptedModel, calls, reply, tool_call


class ChatProvenanceCases:
    async def test_chat_provenance_concurrent_source_delete_and_save_do_not_deadlock_or_restore_text(self):
        chat, sid, _, _ = await self.provenance_chat()
        other = await self.plugin.source(
            self.owner,
            {"project_id": self.project["id"], "title": "SYNTHETIC other", "body": "SYNTHETIC unused"},
        )
        checking = asyncio.Event()
        resume = asyncio.Event()
        original = DocumentService.verify_citations
        save_original = chat._save
        saving = False

        async def save(*args, **kwargs):
            nonlocal saving
            saving = True
            return await save_original(*args, **kwargs)

        async def pause(service, actor, project, citations, *, conn=None, lock=False):
            if saving and conn is not None:
                checking.set()
                await resume.wait()
            return await original(service, actor, project, citations, conn=conn, lock=lock)

        async with self.engine.connect() as deletion:
            await deletion.execute(text("SET lock_timeout='5s'"))
            pid = (await deletion.execute(text("SELECT pg_backend_pid()"))).scalar_one()

            async def remove():
                await deletion.execute(
                    text("DELETE FROM agent_rt.cnb_source WHERE tenant_id=:tenant AND id=:id"),
                    {"tenant": self.tenant, "id": other["id"]},
                )
                await deletion.commit()

            with (
                patch.object(DocumentService, "verify_citations", new=pause),
                patch.object(chat, "_save", side_effect=save),
            ):
                asking = asyncio.create_task(
                    chat.ask(
                        self.owner,
                        self.project["id"],
                        sid,
                        "Giải thích thêm",
                        "proof-concurrent",
                        model=ScriptedModel([reply("SYNTHETIC concurrent answer")]),
                    )
                )
                removing = None
                try:
                    await asyncio.wait_for(checking.wait(), 5)
                    removing = asyncio.create_task(remove())
                    deadline = time.monotonic() + 4
                    blocked = False
                    while time.monotonic() < deadline:
                        async with self.engine.connect() as monitor:
                            blocked = bool(
                                (
                                    await monitor.execute(
                                        text("SELECT cardinality(pg_blocking_pids(:pid))>0"), {"pid": pid}
                                    )
                                ).scalar_one()
                            )
                        if blocked:
                            break
                        await asyncio.sleep(0.01)
                    self.assertTrue(blocked, "Deletion must contend with the save transaction")
                    resume.set()
                    await asyncio.wait_for(asyncio.gather(asking, removing), 12)
                finally:
                    resume.set()
                    for task in (asking, removing):
                        if task is not None and not task.done():
                            task.cancel()
                    await asyncio.gather(
                        *(t for t in (asking, removing) if t is not None), return_exceptions=True
                    )
        rows = await self.plugin._all(
            "SELECT question,answer,citations,report_refs,project_refs,status FROM agent_rt.cnb_chat_turn WHERE tenant_id=:tenant AND session_id=:id",
            {"id": sid},
        )
        self.assertTrue(
            all(r["status"] == "redacted" and not r["question"] and not r["answer"] for r in rows)
        )
        self.assertTrue(
            all(not r["citations"] and not r["report_refs"] and not r["project_refs"] for r in rows)
        )
        self.assertEqual(
            (await chat.sessions(self.owner, self.project["id"]))["sessions"][0]["title"],
            "Cuộc trò chuyện đã ẩn",
        )

    async def test_chat_provenance_expired_source_is_blocked_before_tool_content_reaches_model(self):
        _, _, source, _ = await self.provenance_chat()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_source SET created_at=now()-interval '31 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": source["id"]},
            )
        self.assertEqual(
            (await DocumentService(self.plugin).search(self.owner, self.project["id"], "PROVENANCE"))[
                "passages"
            ],
            [],
        )
        with self.assertRaises(CnbError):
            await DocumentService(self.plugin).read(self.owner, self.project["id"], source["id"])

        def verify(request):
            self.assertNotIn("SYNTHETIC_SECRET_PROVENANCE", request.model_dump_json())
            return reply("SYNTHETIC no eligible source")

        result = await OwnerChat(self.plugin).chat(
            self.owner,
            self.project["id"],
            "Tra cứu phương pháp",
            model=ScriptedModel([calls(tool_call("cnb_search", {"query": "PROVENANCE"})), verify]),
        )
        self.assertEqual(result["citations"], [])

    async def provenance_chat(self):
        source = await self.plugin.source(
            self.owner,
            {
                "project_id": self.project["id"],
                "title": "SYNTHETIC source",
                "body": "SYNTHETIC_SECRET_PROVENANCE method",
            },
        )
        chat = OwnerConversations(self.plugin)
        sid = (await chat.create(self.owner, self.project["id"]))["id"]
        result = await chat.ask(
            self.owner,
            self.project["id"],
            sid,
            "SYNTHETIC_PRIVATE_QUESTION",
            "proof-first",
            model=ScriptedModel(
                [
                    calls(tool_call("cnb_search", {"query": "PROVENANCE"})),
                    reply("SYNTHETIC_SECRET_PROVENANCE answer"),
                ]
            ),
        )
        self.assertTrue(result["citations"])
        return chat, sid, source, result

    async def test_chat_provenance_followup_keeps_sources_and_scope_after_restart(self):
        chat, sid, _, first = await self.provenance_chat()
        second = await chat.ask(
            self.owner,
            self.project["id"],
            sid,
            "Giải thích thêm",
            "proof-follow",
            model=ScriptedModel([reply("SYNTHETIC inherited answer")]),
        )
        self.assertEqual(second["citations"], first["citations"])
        self.assertEqual(second["project_refs"], [{"project_id": self.project["id"], "revision": 1}])
        saved = (await OwnerConversations(self.plugin).turns(self.owner, self.project["id"], sid))["turns"]
        self.assertEqual(saved[1]["citations"], first["citations"])
        self.assertEqual(saved[1]["project_refs"], second["project_refs"])
        self.assertEqual(
            (await chat.sessions(self.owner, self.project["id"]))["sessions"][0]["title"],
            "SYNTHETIC_PRIVATE_QUESTION",
        )

    async def test_chat_provenance_changed_source_hides_history_title_and_duplicate(self):
        chat, sid, source, _ = await self.provenance_chat()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_source SET content_hash='changed' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": source["id"]},
            )
        sessions = await chat.sessions(self.owner, self.project["id"])
        self.assertEqual(sessions["sessions"][0]["title"], "Cuộc trò chuyện đã ẩn")
        saved = (await chat.turns(self.owner, self.project["id"], sid))["turns"][0]
        self.assertEqual(
            (saved["status"], saved["question"], saved["answer"], saved["citations"]),
            ("redacted", "", "", []),
        )
        model = ScriptedModel([])
        with self.assertRaises(CnbError):
            await chat.ask(
                self.owner, self.project["id"], sid, "SYNTHETIC_PRIVATE_QUESTION", "proof-first", model=model
            )
        self.assertEqual(model.requests, [])

    async def test_chat_provenance_expired_source_is_not_reused_by_model(self):
        chat, sid, source, _ = await self.provenance_chat()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_source SET created_at=now()-interval '31 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": source["id"]},
            )

        def fresh(request):
            self.assertNotIn("SYNTHETIC_SECRET_PROVENANCE", request.model_dump_json())
            self.assertNotIn("SYNTHETIC_PRIVATE_QUESTION", request.model_dump_json())
            return reply("SYNTHETIC fresh answer")

        result = await chat.ask(
            self.owner,
            self.project["id"],
            sid,
            "Xin chào lượt mới",
            "proof-after-expiry",
            model=ScriptedModel([fresh]),
        )
        self.assertEqual(result["citations"], [])
        self.assertEqual(
            (await chat.turns(self.owner, self.project["id"], sid))["turns"][0]["status"], "redacted"
        )

    async def test_chat_provenance_project_revision_and_turn_retention_clear_cached_payload(self):
        chat, sid, _, _ = await self.provenance_chat()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_project SET revision=revision+1 WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": self.project["id"]},
            )
        self.assertEqual(
            (await chat.turns(self.owner, self.project["id"], sid))["turns"][0]["status"], "redacted"
        )
        await chat.ask(
            self.owner,
            self.project["id"],
            sid,
            "SYNTHETIC old question",
            "proof-old",
            model=ScriptedModel([reply("SYNTHETIC old answer")]),
        )
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_chat_turn SET created_at=now()-interval '31 days' WHERE tenant_id=:tenant AND request_id='proof-old'"
                ),
                {"tenant": self.tenant},
            )
        self.assertTrue(
            all(
                t["status"] == "redacted"
                for t in (await chat.turns(self.owner, self.project["id"], sid))["turns"]
            )
        )

    async def test_chat_provenance_archived_or_missing_retention_project_denies_all_entrypoints(self):
        chat, sid, _, _ = await self.provenance_chat()
        for assignment in ("status='archived'", "status='active',retention_days=NULL"):
            async with self.engine.begin() as conn:
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_project SET "
                        + assignment
                        + " WHERE tenant_id=:tenant AND id=:id"
                    ),
                    {"tenant": self.tenant, "id": self.project["id"]},
                )
            for operation in (
                chat.sessions(self.owner, self.project["id"]),
                chat.create(self.owner, self.project["id"]),
                chat.turns(self.owner, self.project["id"], sid),
                chat.ask(self.owner, self.project["id"], sid, "Hi", "blocked", model=ScriptedModel([])),
            ):
                with self.assertRaises(CnbError):
                    await operation

    async def test_chat_provenance_canonical_owner_is_checked_before_list_create_and_model(self):
        await AssistantProfile(self.plugin).save(self.owner, dict(DEFAULTS))
        chat, sid, _, _ = await self.provenance_chat()
        spoof = ActorContext("spoof", "owner")
        model = ScriptedModel([])
        for operation in (
            chat.sessions(spoof, self.project["id"]),
            chat.create(spoof, self.project["id"]),
            chat.turns(spoof, self.project["id"], sid),
            OwnerChat(self.plugin).chat(spoof, self.project["id"], "Hi", model=model),
        ):
            with self.assertRaises(CnbError) as blocked:
                await operation
            self.assertEqual(blocked.exception.status, 403)
        self.assertEqual(model.requests, [])

    async def test_chat_provenance_rechecks_inherited_sources_at_save(self):
        chat, sid, source, _ = await self.provenance_chat()
        original = chat._save

        async def changed(actor, session, turn, message, result):
            async with self.engine.begin() as conn:
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_source SET content_hash='changed-at-save' WHERE tenant_id=:tenant AND id=:id"
                    ),
                    {"tenant": self.tenant, "id": source["id"]},
                )
            await original(actor, session, turn, message, result)

        with patch.object(chat, "_save", side_effect=changed), self.assertRaises(CnbError):
            await chat.ask(
                self.owner,
                self.project["id"],
                sid,
                "Giải thích thêm",
                "proof-save-race",
                model=ScriptedModel([reply("UNSAVED_PROTECTED_ANSWER")]),
            )
        rows = await self.plugin._all(
            "SELECT status,answer FROM agent_rt.cnb_chat_turn WHERE tenant_id=:tenant AND request_id='proof-save-race'",
            {},
        )
        self.assertEqual((rows[0]["status"], rows[0]["answer"]), ("failed", ""))

    async def test_chat_provenance_legacy_project_turns_keep_anchor_scope_but_not_expired_sources(self):
        chat, sid, source, _ = await self.provenance_chat()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_chat_turn SET project_refs='[]' WHERE tenant_id=:tenant AND session_id=:id"
                ),
                {"tenant": self.tenant, "id": sid},
            )
        self.assertEqual(
            (await chat.turns(self.owner, self.project["id"], sid))["turns"][0]["status"], "completed"
        )
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_source SET created_at=now()-interval '31 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": source["id"]},
            )
        self.assertEqual(
            (await chat.turns(self.owner, self.project["id"], sid))["turns"][0]["status"], "redacted"
        )

    async def test_chat_provenance_directory_query_budget_and_dependency_are_recorded(self):
        projects = [
            await self.plugin.create_project(
                self.owner, {"title": f"SYNTHETIC Directory {n:02}", "retention_days": 30}
            )
            for n in range(10)
        ]

        def inspect(request):
            result = json.loads(tool_results(request, "cnb_projects")[-1].content)
            self.assertEqual(len(result), 8)
            return reply("SYNTHETIC directory response")

        result = await OwnerChat(self.plugin).chat(
            self.owner,
            self.project["id"],
            "Danh sách dự án",
            workspace=True,
            model=ScriptedModel([calls(tool_call("cnb_projects", {})), inspect]),
        )
        self.assertEqual(len(result["project_refs"]), 8)

        def filtered(request):
            result = json.loads(tool_results(request, "cnb_projects")[-1].content)
            self.assertEqual(result, [{"id": projects[0]["id"], "title": "SYNTHETIC Directory 00"}])
            return reply("SYNTHETIC filtered response")

        result = await OwnerChat(self.plugin).chat(
            self.owner,
            self.project["id"],
            "Tìm Directory 00",
            workspace=True,
            model=ScriptedModel([calls(tool_call("cnb_projects", {"query": "Directory 00"})), filtered]),
        )
        self.assertEqual(result["project_refs"], [{"project_id": projects[0]["id"], "revision": 1}])
