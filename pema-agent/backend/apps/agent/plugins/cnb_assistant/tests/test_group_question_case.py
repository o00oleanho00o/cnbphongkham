import unittest
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock
from zoneinfo import ZoneInfo

from cnb_assistant.group_question_case import (
    KIND,
    QuestionCaseState,
    correlation,
    matching_reply,
    notice,
    published_question,
    question_case,
)

from agent_app.cases import CaseEngine, InMemoryCaseStore
from agent_app.cases.engine import CasesConfig
from agent_app.plugins.host import Cases
from agentcore.cases import CodeNode, Decision


class GroupQuestionEngine(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = [datetime(2026, 12, 12, tzinfo=UTC)]
        self.config = [CasesConfig(enabled=True)]
        self.calls = 0

        async def step(state, now):
            self.calls += 1
            if self.calls == 1:
                return Decision(wait_for="clock", wake_at=now + timedelta(seconds=30))
            return Decision(done="SYNTHETIC result saved")

        self.spec = question_case(step)
        self.engine = CaseEngine(
            InMemoryCaseStore(),
            lambda: {KIND: ("cnb_assistant", self.spec)},
            config=lambda: self.config[0],
            zone=lambda: ZoneInfo("UTC"),
            clock=lambda: self.clock[0],
        )
        self.proactive = SimpleNamespace(send_to=AsyncMock())
        self.engine.attach(self.proactive, AsyncMock(return_value="synthetic-question-session"))
        self.cases = Cases(self.engine, "cnb_assistant")

    async def test_existing_engine_runs_code_only_and_persists_wait_then_result(self):
        self.assertTrue(all(isinstance(n, CodeNode) for n in self.spec.graph.nodes))
        row = await self.cases.open(
            KIND,
            "synthetic-q",
            channel="cnb-question",
            conversation_id="q1",
            user_id="owner",
            state=QuestionCaseState(question_id="q1", owner_subject="owner"),
        )
        self.assertEqual(await self.cases.runtime(KIND), {"enabled": True, "attached": True})
        await self.engine.pass_once()
        self.assertEqual((await self.cases.read(KIND, row.id)).status, "waiting")
        self.clock[0] += timedelta(seconds=31)
        await self.engine.pass_once()
        self.assertEqual((await self.cases.read(KIND, row.id)).status, "done")
        self.proactive.send_to.assert_not_awaited()

    async def test_engine_kill_switch_scope_and_deadline_remain_enforced(self):
        row = await self.cases.open(
            KIND,
            "synthetic-off",
            channel="cnb-question",
            conversation_id="q2",
            user_id="owner",
            state=QuestionCaseState(question_id="q2", owner_subject="owner"),
        )
        self.config[0] = CasesConfig(enabled=False)
        self.assertFalse((await self.cases.runtime(KIND))["enabled"])
        self.assertEqual(await self.engine.pass_once(), 0)
        self.assertEqual(self.calls, 0)
        with self.assertRaises(ValueError):
            await Cases(self.engine, "other").read(KIND, row.id)
        self.config[0] = CasesConfig(enabled=True)
        self.clock[0] += timedelta(days=3)
        await self.engine.pass_once()
        self.assertEqual((await self.cases.read(KIND, row.id)).status, "stopped")
        self.proactive.send_to.assert_not_awaited()

    def test_literal_question_has_correlation_and_reply_disclosure(self):
        code = "AB12CD34"
        body = published_question("SYNTHETIC recipient", "Tình hình thế nào?", code)
        self.assertIn(notice(code), body)
        self.assertTrue(matching_reply(correlation(code) + " SYNTHETIC reply", code))
        self.assertFalse(matching_reply("AB12CD34 unrelated discussion", code))

    async def test_closed_record_from_another_plugin_is_never_exposed_by_kind_reuse(self):
        row = await self.cases.open(
            KIND,
            "synthetic-local",
            channel="cnb-question",
            conversation_id="q3",
            user_id="owner",
            state=QuestionCaseState(question_id="q3", owner_subject="owner"),
        )
        alien, _ = await self.engine.store.open(
            "other-plugin",
            replace(row, key="synthetic-alien"),
        )
        alien = await self.engine.store.save(
            replace(alien, status="done", end_reason="SYNTHETIC private reason", closed_at=self.clock[0])
        )
        self.assertIsNone(await self.cases.read(KIND, alien.id))
        self.assertIsNotNone(await self.cases.read(KIND, row.id))
