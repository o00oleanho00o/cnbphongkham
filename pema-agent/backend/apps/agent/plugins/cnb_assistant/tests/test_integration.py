"""Real PostgreSQL tests in a disposable database on the CNB-only instance.

Run via compose's migrate service with checkout/tests mounted. Never points to Clinic.
"""

from __future__ import annotations

import os
import unittest
import uuid
from pathlib import Path
from types import SimpleNamespace

import httpx
import psycopg
from cnb_assistant.domain import ActorContext, CnbError, transition_task
from cnb_assistant.memory import MemoryService
from cnb_assistant.people import PeopleService
from cnb_assistant.plugin import CnbPlugin
from cnb_assistant.routes import routes
from cnb_assistant.work import WorkService
from fastapi import FastAPI
from psycopg import sql
from sqlalchemy import text
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from agent_app.auth import ADMIN, CHAT, Principal
from agentcore.channels import InboundMessage, ObservedMessage


class Integration(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls) -> None:
        base = make_url(os.environ["AGENT_MIGRATION_DATABASE_URL"])
        if base.database != "cnb_assistant" or base.host != "postgres":
            raise RuntimeError("Tests require dedicated CNB compose postgres/cnb_assistant")
        cls.db_name = "cnb_test_" + uuid.uuid4().hex
        cls.maintenance_url = base.set(drivername="postgresql").render_as_string(hide_password=False)
        with psycopg.connect(cls.maintenance_url, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(cls.db_name)))
        cls.test_url = base.set(database=cls.db_name).render_as_string(hide_password=False)
        with psycopg.connect(
            base.set(database=cls.db_name, drivername="postgresql").render_as_string(hide_password=False)
        ) as conn:
            conn.execute("CREATE SCHEMA agent_rt")
            conn.execute("SET search_path TO agent_rt")
            conn.execute(
                (Path(__file__).parents[1] / "migrations/0001_foundation.sql").read_text(encoding="utf-8")
            )
            conn.execute(
                (Path(__file__).parents[1] / "migrations/0002_reviewed_work.sql").read_text(encoding="utf-8")
            )

    @classmethod
    def tearDownClass(cls) -> None:
        if not cls.db_name.startswith("cnb_test_"):
            raise RuntimeError("Refusing to remove an unrecognized test database")
        with psycopg.connect(cls.maintenance_url, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(cls.db_name)))

    async def asyncSetUp(self) -> None:
        self.engine = create_async_engine(self.test_url)
        self.tenant = uuid.uuid4().hex
        database = SimpleNamespace(engine=self.engine, tenant_id=self.tenant, agent="cnb-assistant")
        self.plugin = CnbPlugin(SimpleNamespace(database=database))
        self.owner = ActorContext("operator@example.test", "owner")
        self.project = await self.plugin.create_project(
            self.owner, {"title": "Dự án thử nghiệm", "retention_days": 30}
        )

    async def asyncTearDown(self) -> None:
        await self.engine.dispose()

    async def conversation(self, *, listen: bool = True, is_group: bool = True):
        return await self.plugin.create_conversation(
            self.owner,
            {
                "project_id": self.project["id"],
                "channel": "zalo-test",
                "thread_id": "synthetic-group",
                "is_group": is_group,
                "listen": listen,
            },
        )

    async def test_project_revision_conflict(self):
        await self.plugin.update_project(self.owner, self.project["id"], {"title": "Đã sửa", "revision": 1})
        with self.assertRaises(CnbError) as failed:
            await self.plugin.update_project(
                self.owner, self.project["id"], {"title": "Stale", "revision": 1}
            )
        self.assertEqual(failed.exception.status, 409)

    async def test_unknown_group_and_dm_do_not_persist_bodies(self):
        for group in (False, True):
            result = await self.plugin.accept(
                ObservedMessage(
                    "zalo-test",
                    "unknown-thread",
                    "unknown",
                    "m1",
                    "PRIVATE UNKNOWN BODY",
                    "inbound",
                    is_group=group,
                )
            )
            self.assertFalse(result["accepted"])
        self.assertEqual(await self.plugin.events(self.owner), [])

    async def test_disabled_conversation_is_not_collected(self):
        await self.conversation(listen=False)
        result = await self.plugin.accept(
            ObservedMessage("zalo-test", "synthetic-group", "u1", "m1", "ignored", "inbound", is_group=True)
        )
        self.assertFalse(result["accepted"])

    async def test_100_events_replay_and_restart_readback(self):
        await self.conversation()
        for number in range(100):
            result = await self.plugin.accept(
                ObservedMessage(
                    "zalo-test",
                    "synthetic-group",
                    "u1",
                    f"m{number}",
                    f"Observation {number}",
                    "inbound",
                    is_group=True,
                )
            )
            self.assertTrue(result["accepted"])
        duplicate = await self.plugin.accept(
            InboundMessage(
                "zalo-test", "synthetic-group", "u1", "m12", "Observation 12", {"thread_type": "group"}
            )
        )
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(len(await self.plugin.events(self.owner, limit=100)), 100)
        restarted = CnbPlugin(
            SimpleNamespace(
                database=SimpleNamespace(engine=self.engine, tenant_id=self.tenant, agent="cnb-assistant")
            )
        )
        self.assertEqual(len(await restarted.events(self.owner, limit=100)), 100)

    async def test_customer_cannot_read_owner_data_or_change_state(self):
        customer = ActorContext("spoofed-owner-display-name", "customer", self.project["id"], "group")
        for call in (
            self.plugin.projects(customer),
            self.plugin.events(customer),
            self.plugin.tasks(customer),
        ):
            with self.assertRaises(CnbError) as failed:
                await call
            self.assertEqual(failed.exception.status, 403)

    async def test_tenant_isolation(self):
        other = CnbPlugin(
            SimpleNamespace(
                database=SimpleNamespace(engine=self.engine, tenant_id="different", agent="cnb-assistant")
            )
        )
        self.assertEqual(await other.projects(self.owner), [])
        with self.assertRaises(CnbError):
            await other.create_conversation(
                self.owner, {"project_id": self.project["id"], "channel": "zalo-other", "thread_id": "x"}
            )

    async def test_source_dedupe_and_private_default(self):
        values = {
            "project_id": self.project["id"],
            "title": "Meeting",
            "body": "Unknown: đề xuất, chưa xác nhận.",
        }
        first = await self.plugin.source(self.owner, values)
        second = await self.plugin.source(self.owner, values)
        self.assertEqual(first["id"], second["id"])
        self.assertTrue(second["duplicate"])
        async with self.engine.connect() as conn:
            self.assertEqual(
                (
                    await conn.execute(
                        text("SELECT visibility FROM agent_rt.cnb_source WHERE id=:id"), {"id": first["id"]}
                    )
                ).scalar_one(),
                "private",
            )

    async def test_task_completion_guard(self):
        with self.assertRaises(CnbError):
            transition_task("open", "completed", self.owner, "shortcut")
        with self.assertRaises(CnbError):
            transition_task(
                "reported_done", "completed", ActorContext("staff", "observer"), "staff says done"
            )
        transition_task("reported_done", "completed", self.owner, "owner verified evidence")

    async def test_response_enable_is_blocked(self):
        with self.assertRaises(CnbError) as failed:
            await self.plugin.create_conversation(
                self.owner,
                {"project_id": self.project["id"], "channel": "zalo-test", "thread_id": "x", "respond": True},
            )
        self.assertEqual(failed.exception.status, 403)

    async def test_evidence_memory_review_and_history(self):
        memory = MemoryService(self.plugin)
        source = await self.plugin.source(
            self.owner,
            {"project_id": self.project["id"], "title": "Meeting", "body": "Lan đề xuất A\nOwner xác nhận B"},
        )
        proposed = await memory.propose_fact(
            self.owner,
            self.project["id"],
            {
                "source_id": source["id"],
                "line": 1,
                "quote": "Lan đề xuất A",
                "statement": "Có đề xuất A",
                "kind": "proposal",
            },
        )
        self.assertEqual(
            (await memory.facts(self.owner, self.project["id"]))["facts"][0]["status"], "proposed"
        )
        reviewed = await memory.review_fact(
            self.owner,
            self.project["id"],
            proposed["id"],
            {"revision": 1, "status": "confirmed", "reason": "Owner đã kiểm tra quote"},
        )
        self.assertEqual(reviewed["revision"], 2)
        self.assertEqual(len(await memory.history(self.owner, self.project["id"], proposed["id"])), 1)

    async def test_work_source_evidence_and_owner_confirmation(self):
        work = WorkService(self.plugin)
        source = await self.plugin.source(
            self.owner,
            {"project_id": self.project["id"], "title": "Note", "body": "Làm bản đánh giá trước thứ sáu."},
        )
        task = await work.create_task(
            self.owner,
            self.project["id"],
            {
                "title": "Đánh giá",
                "source_id": source["id"],
                "line": 1,
                "quote": "Làm bản đánh giá trước thứ sáu.",
            },
        )
        done = await work.change_task(
            self.owner,
            self.project["id"],
            task["id"],
            {"revision": 1, "state": "reported_done", "reason": "Stakeholder gửi bằng chứng"},
        )
        self.assertEqual(done["revision"], 2)
        completed = await work.change_task(
            self.owner,
            self.project["id"],
            task["id"],
            {"revision": 2, "state": "completed", "reason": "Owner đã xác nhận"},
        )
        self.assertEqual(completed["state"], "completed")

    async def test_identity_never_grants_owner_without_explicit_confirmation(self):
        people = PeopleService(self.plugin)
        person = await people.create(self.owner, "Người thử nghiệm")
        with self.assertRaises(CnbError):
            await people.confirm(
                self.owner,
                {
                    "provider": "zalo",
                    "account": "cnb-test",
                    "external_id": "uid-1",
                    "person_id": person["id"],
                    "is_owner": True,
                    "confirm_ownership": False,
                },
            )
        identity = await people.confirm(
            self.owner,
            {
                "provider": "zalo",
                "account": "cnb-test",
                "external_id": "uid-1",
                "person_id": person["id"],
                "is_owner": False,
            },
        )
        self.assertFalse(identity["permissions_granted"])

    async def test_http_auth_and_body_scope_forgery(self):
        app = FastAPI()

        @app.middleware("http")
        async def principal(request, call_next):
            token = request.headers.get("authorization")
            if token == "Bearer owner":
                request.state.principal = Principal("operator@example.test", frozenset({ADMIN, CHAT}))
            if token == "Bearer chat":
                request.state.principal = Principal("apikey:fake", frozenset({CHAT}))
            return await call_next(request)

        app.include_router(routes(self.plugin))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://test") as client:
            self.assertEqual((await client.get("/projects")).status_code, 401)
            self.assertEqual(
                (await client.get("/projects", headers={"Authorization": "Bearer chat"})).status_code, 401
            )
            response = await client.post(
                "/projects",
                headers={"Authorization": "Bearer owner"},
                json={"title": "forged", "tenant_id": "other"},
            )
            self.assertEqual(response.status_code, 422)
            self.assertEqual(
                (await client.get("/dashboard", headers={"Authorization": "Bearer owner"})).status_code, 200
            )

    async def test_source_delete_removes_derived_memory_work_and_inbox(self):
        memory = MemoryService(self.plugin)
        work = WorkService(self.plugin)
        source = await self.plugin.source(
            self.owner,
            {"project_id": self.project["id"], "title": "Disposable source", "body": "Synthetic action line"},
        )
        fact = await memory.propose_fact(
            self.owner,
            self.project["id"],
            {
                "source_id": source["id"],
                "line": 1,
                "quote": "Synthetic action line",
                "statement": "Action claim",
            },
        )
        await memory.review_fact(
            self.owner,
            self.project["id"],
            fact["id"],
            {"revision": 1, "status": "confirmed", "reason": "review"},
        )
        task = await work.create_task(
            self.owner,
            self.project["id"],
            {"title": "Derived work", "source_id": source["id"], "line": 1, "quote": "Synthetic action line"},
        )
        await work.change_task(
            self.owner,
            self.project["id"],
            task["id"],
            {"revision": 1, "state": "reported_done", "reason": "synthetic evidence"},
        )
        await memory.delete_source(self.owner, self.project["id"], source["id"], 1)
        self.assertEqual((await memory.facts(self.owner, self.project["id"]))["facts"], [])
        self.assertEqual(await self.plugin.tasks(self.owner), [])
        self.assertEqual(await self.plugin.inbox(self.owner), [])
        self.assertEqual(await memory.history(self.owner, self.project["id"], fact["id"]), [])

    async def test_source_quote_and_cross_project_access_are_rejected(self):
        memory = MemoryService(self.plugin)
        source = await self.plugin.source(
            self.owner, {"project_id": self.project["id"], "title": "Private source", "body": "Allowed quote"}
        )
        with self.assertRaises(CnbError):
            await memory.propose_fact(
                self.owner,
                self.project["id"],
                {"source_id": source["id"], "line": 1, "quote": "fabricated", "statement": "bad"},
            )
        other = await self.plugin.create_project(self.owner, {"title": "Other scope"})
        with self.assertRaises(CnbError) as denied:
            await memory.source(self.owner, other["id"], source["id"])
        self.assertEqual(denied.exception.status, 404)

    async def test_owner_correction_wins_reimport_and_stale_review(self):
        memory = MemoryService(self.plugin)
        source = await self.plugin.source(
            self.owner, {"project_id": self.project["id"], "title": "Memory", "body": "Original claim"}
        )
        values = {
            "source_id": source["id"],
            "line": 1,
            "quote": "Original claim",
            "statement": "Original claim",
        }
        fact = await memory.propose_fact(self.owner, self.project["id"], values)
        await memory.review_fact(
            self.owner,
            self.project["id"],
            fact["id"],
            {
                "revision": 1,
                "status": "confirmed",
                "statement": "Owner corrected truth",
                "reason": "correction",
            },
        )
        duplicate = await memory.propose_fact(self.owner, self.project["id"], values)
        self.assertTrue(duplicate["duplicate"])
        self.assertEqual(
            (await memory.facts(self.owner, self.project["id"]))["facts"][0]["statement"],
            "Owner corrected truth",
        )
        with self.assertRaises(CnbError) as stale:
            await memory.review_fact(
                self.owner,
                self.project["id"],
                fact["id"],
                {"revision": 1, "status": "confirmed", "reason": "stale"},
            )
        self.assertEqual(stale.exception.status, 409)

    async def test_project_task_filter_and_thread_type_do_not_cross_scope(self):
        task = await WorkService(self.plugin).create_task(
            self.owner, self.project["id"], {"title": "Scoped task"}
        )
        other = await self.plugin.create_project(self.owner, {"title": "Other project"})
        self.assertEqual(await self.plugin.tasks(self.owner, project_id=other["id"]), [])
        self.assertEqual(
            (await self.plugin.tasks(self.owner, project_id=self.project["id"]))[0]["id"], task["id"]
        )
        await self.conversation(is_group=True)
        denied = await self.plugin.accept(
            InboundMessage("zalo-test", "synthetic-group", "u1", "bad-thread", "body", {})
        )
        self.assertFalse(denied["accepted"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
