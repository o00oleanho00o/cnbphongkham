"""The shared case read API must retain PostgreSQL plugin/tenant/agent boundaries."""

import os
import unittest
import uuid
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

import psycopg
from cnb_assistant.group_question_case import KIND, QuestionCaseState, question_case
from psycopg import sql
from sqlalchemy.engine import make_url
from sqlalchemy.ext.asyncio import create_async_engine

from agent_app.cases import CaseEngine, PostgresCaseStore
from agent_app.cases.engine import CasesConfig
from agent_app.plugins.host import Cases
from agentcore.cases import Decision


class GroupQuestionPostgres(unittest.IsolatedAsyncioTestCase):
    @classmethod
    def setUpClass(cls):
        base = make_url(os.environ["AGENT_MIGRATION_DATABASE_URL"])
        if base.database != "cnb_assistant" or base.host != "postgres":
            raise RuntimeError("Case tests require dedicated CNB Postgres; never Clinic")
        cls.db_name = "cnb_test_core_" + uuid.uuid4().hex
        cls.maintenance = base.set(drivername="postgresql").render_as_string(hide_password=False)
        with psycopg.connect(cls.maintenance, autocommit=True) as conn:
            conn.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(cls.db_name)))
        cls.url = base.set(database=cls.db_name).render_as_string(hide_password=False)
        try:
            with psycopg.connect(
                base.set(database=cls.db_name, drivername="postgresql").render_as_string(hide_password=False)
            ) as conn:
                conn.execute("CREATE SCHEMA agent_rt")
                conn.execute("CREATE TABLE agent_rt.agent_settings(tenant_id text,agent text)")
                folder = Path(__file__).parents[3] / "alembic" / "versions"
                for name in ("0004_cases.sql", "0005_case_pending.sql"):
                    conn.execute((folder / name).read_text(encoding="utf-8"))
        except BaseException:
            cls.tearDownClass()
            raise

    @classmethod
    def tearDownClass(cls):
        if not cls.db_name.startswith("cnb_test_core_"):
            raise RuntimeError("Refusing unrelated database cleanup")
        with psycopg.connect(cls.maintenance, autocommit=True) as conn:
            conn.execute(sql.SQL("DROP DATABASE {}").format(sql.Identifier(cls.db_name)))

    async def test_closed_record_scope_and_restart_use_the_shared_durable_store(self):
        engine = create_async_engine(self.url)
        try:
            db = SimpleNamespace(engine=engine)
            store = PostgresCaseStore(db, tenant_id="synthetic-cnb", agent="cnb-assistant")
            now = datetime.now(UTC)

            async def done(state, at):
                return Decision(done="SYNTHETIC private result retained elsewhere")

            spec = question_case(done)

            def runtime(store):
                case_engine = CaseEngine(
                    store,
                    lambda: {KIND: ("cnb_assistant", spec)},
                    config=lambda: CasesConfig(enabled=True),
                    zone=lambda: ZoneInfo("UTC"),
                    clock=lambda: now,
                )
                case_engine.attach(
                    SimpleNamespace(send_to=AsyncMock()), AsyncMock(return_value="synthetic-session")
                )
                return case_engine

            first = runtime(store)
            cases = Cases(first, "cnb_assistant")
            row = await cases.open(
                KIND,
                "synthetic-restart",
                channel="cnb-question",
                conversation_id="question-1",
                user_id="owner",
                state=QuestionCaseState(question_id="question-1", owner_subject="owner"),
            )
            alien, _ = await store.open(
                "other-plugin",
                replace(row, key="synthetic-foreign"),
            )
            alien = await store.save(
                replace(alien, status="done", closed_at=now, end_reason="SYNTHETIC foreign private state")
            )
            self.assertIsNone(await cases.read(KIND, alien.id))
            self.assertIsNone(
                await PostgresCaseStore(db, tenant_id="other-tenant", agent="cnb-assistant").get_for(
                    "cnb_assistant", KIND, row.id
                )
            )
            self.assertIsNone(
                await PostgresCaseStore(db, tenant_id="synthetic-cnb", agent="other-agent").get_for(
                    "cnb_assistant", KIND, row.id
                )
            )
            restarted = runtime(PostgresCaseStore(db, tenant_id="synthetic-cnb", agent="cnb-assistant"))
            self.assertIsNotNone(await Cases(restarted, "cnb_assistant").read(KIND, row.id))
            await restarted.pass_once()
            closed = await Cases(restarted, "cnb_assistant").read(KIND, row.id)
            self.assertEqual(closed.status, "done")
            self.assertEqual(set(closed.state), {"question_id", "owner_subject", "polls", "failures"})
            self.assertEqual(closed.proactive_sent, 0)
        finally:
            await engine.dispose()
