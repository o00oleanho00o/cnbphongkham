"""Real PostgreSQL + durable CaseEngine + reviewed publication. External Zalo is fake."""

import asyncio
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch
from zoneinfo import ZoneInfo

import httpx
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.group_question_case import KIND, correlation, question_case
from cnb_assistant.group_questions import GroupQuestions, QuestionCoordinator
from cnb_assistant.people import PeopleService
from cnb_assistant.publications import Publications, PublicationWorker
from cnb_assistant.routes import routes
from fastapi import FastAPI
from sqlalchemy import text

from agent_app.auth import ADMIN, CHAT, Principal
from agent_app.cases import CaseEngine, PostgresCaseStore
from agent_app.cases.engine import CasesConfig
from agent_app.plugins.host import Cases
from agentcore.channels import ObservedMessage


class GroupQuestionCases:
    async def test_group_question_cancel_during_delivery_validation_prevents_network_send(self):
        await self.question_ready()
        made = await self.question_make()
        await self.question_tick()
        await self.publication_approve({"id": made["publication_id"]})
        worker = PublicationWorker(self.plugin)
        self.assertEqual((await worker.stage(made["publication_id"], self.owner))["status"], "sending")
        validate = worker.service.validate_on

        async def cancel_after_validation(conn, actor, publication, **kwargs):
            target = await validate(conn, actor, publication, **kwargs)
            row = await self.question_row(made)
            await self.questions.cancel(self.owner, made["id"], row["revision"])
            return target

        sender = AsyncMock()
        with patch.object(worker.service, "validate_on", side_effect=cancel_after_validation):
            self.assertEqual(
                (await worker.deliver(made["publication_id"], self.owner, send=sender))["status"], "canceled"
            )
        sender.assert_not_awaited()

    async def test_group_question_restart_after_deadline_accepts_only_predeadline_receipt(self):
        await self.question_ready()
        made = await self.question_make(wait_minutes=15)
        await self.question_send(made)
        source = await self.question_reply(made)
        self.qclock[0] = datetime.now(UTC) + timedelta(minutes=16)
        self.restart_question_engine()
        await self.question_tick()
        self.assertEqual((await self.question_row(made))["status"], "answered")
        self.assertEqual(
            (await self.questions.result(self.owner, made["id"]))["evidence"]["id"], source["event_id"]
        )

    async def test_group_question_late_or_other_group_reply_is_never_selected(self):
        await self.question_ready()
        made = await self.question_make(wait_minutes=15)
        await self.question_send(made)
        item = await self.question_row(made)
        other = await self.plugin.create_conversation(
            self.owner,
            {
                "project_id": self.project["id"],
                "channel": "zalo-test",
                "thread_id": "other-synthetic-group",
                "is_group": True,
                "listen": True,
            },
        )
        await self.plugin.accept(
            ObservedMessage(
                "zalo-test",
                "other-synthetic-group",
                "synthetic-recipient",
                "other-group",
                correlation(item["code"]) + " SYNTHETIC wrong group",
                "inbound",
                is_group=True,
            )
        )
        late = await self.question_reply(made, mid="late-receipt")
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_event SET received_at=:late WHERE id=:id"),
                {"id": late["event_id"], "late": self.qclock[0] + timedelta(minutes=16)},
            )
        self.qclock[0] += timedelta(minutes=17)
        await self.question_tick()
        self.assertEqual((await self.question_row(made))["status"], "expired")
        with self.assertRaises(CnbError):
            await self.questions.result(self.owner, made["id"])
        self.assertNotEqual(other["id"], self.qmapping["id"])

    async def test_group_question_policy_change_and_retention_never_expose_old_answer(self):
        await self.question_ready()
        made = await self.question_make()
        await self.question_send(made)
        await self.question_reply(made)
        self.qclock[0] = datetime.now(UTC) + timedelta(seconds=31)
        await self.question_tick()
        await self.questions.result(self.owner, made["id"])
        await self.group_policy("off", revision=self.qmapping["revision"])
        with self.assertRaises(CnbError):
            await self.questions.result(self.owner, made["id"])
        self.assertEqual((await self.question_row(made))["status"], "unavailable")
        await self.plugin.update_project(
            self.owner,
            self.project["id"],
            {"revision": 1, "title": "SYNTHETIC retention shortened", "retention_days": 1},
        )
        self.qclock[0] += timedelta(days=2)
        self.assertEqual((await self.questions.list(self.owner))["items"], [])

    async def test_group_question_stopped_engine_is_not_reopened_and_never_uses_proactive(self):
        await self.question_ready()
        made = await self.question_make()
        await self.question_tick()
        item = await self.question_row(made)
        from dataclasses import replace

        case = await self.plugin.ctx.cases.read(KIND, item["engine_id"])
        await self.qengine.store.save(
            replace(case, status="stopped", closed_at=self.qclock[0], end_reason="SYNTHETIC admin stop")
        )
        await self.question_tick()
        self.assertEqual((await self.question_row(made))["status"], "unavailable")
        await self.question_tick()
        async with self.engine.connect() as conn:
            count = (
                await conn.execute(
                    text("SELECT count(*) FROM agent_rt.agent_case WHERE tenant_id=:tenant"),
                    {"tenant": self.tenant},
                )
            ).scalar_one()
        self.assertEqual(count, 1)
        self.qproactive.send_to.assert_not_awaited()

    async def question_ready(self):
        self.qmapping = await self.publication_ready()
        self.plugin.ctx.config.update(group_questions_enabled=True)
        people = PeopleService(self.plugin)
        person = await people.create(self.owner, "SYNTHETIC recipient")
        self.qidentity = await people.confirm(
            self.owner,
            {
                "provider": "zalo",
                "account": "test",
                "external_id": "synthetic-recipient",
                "person_id": person["id"],
            },
        )
        self.qclock = [datetime.now(UTC)]
        self.qconfig = [CasesConfig(enabled=True)]
        self.questions = GroupQuestions(self.plugin, clock=lambda: self.qclock[0])
        self.qproactive = SimpleNamespace(send_to=AsyncMock())
        self.restart_question_engine()
        await QuestionCoordinator(self.plugin, clock=lambda: self.qclock[0]).metadata()

    def restart_question_engine(self):
        spec = question_case(self.questions.advance)
        self.qengine = CaseEngine(
            PostgresCaseStore(self.plugin.db, tenant_id=self.tenant, agent=self.plugin.agent),
            lambda: {KIND: ("cnb_assistant", spec)},
            config=lambda: self.qconfig[0],
            zone=lambda: ZoneInfo("UTC"),
            clock=lambda: self.qclock[0],
        )
        self.qengine.attach(self.qproactive, AsyncMock(return_value="synthetic-case-session"))
        self.plugin.ctx.cases = Cases(self.qengine, "cnb_assistant")

    async def question_make(self, **changes):
        return await self.questions.create(
            self.owner,
            {
                "conversation_id": self.qmapping["id"],
                "identity_id": self.qidentity["id"],
                "question": "SYNTHETIC tình hình công việc?",
                "wait_minutes": 60,
                "request_key": "synthetic-question",
                **changes,
            },
        )

    async def question_tick(self):
        result = await QuestionCoordinator(self.plugin, clock=lambda: self.qclock[0]).tick()
        await self.qengine.pass_once()
        return result

    async def question_row(self, made):
        return next(r for r in (await self.questions.list(self.owner))["items"] if r["id"] == made["id"])

    async def question_send(self, made, send=None):
        await self.question_tick()
        await self.publication_approve({"id": made["publication_id"]})
        return await PublicationWorker(self.plugin).tick(
            send=send or AsyncMock(return_value={"status": "provider_sent"})
        )

    async def question_reply(
        self, made, *, mid="synthetic-answer", sender="synthetic-recipient", body=None, origin="inbound"
    ):
        row = await self.question_row(made)
        return await self.plugin.accept(
            ObservedMessage(
                "zalo-test",
                "synthetic-group",
                sender,
                mid,
                body or correlation(row["code"]) + " SYNTHETIC đã làm xong",
                origin,
                is_group=True,
            )
        )

    async def test_group_question_review_send_reply_restart_and_private_source_result(self):
        await self.question_ready()
        made = await self.question_make()
        sender = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "idle")
        sender.assert_not_awaited()
        await self.question_send(made, sender)
        source = await self.question_reply(made)
        self.qclock[0] = datetime.now(UTC) + timedelta(seconds=31)
        self.restart_question_engine()
        await self.question_tick()
        item = await self.question_row(made)
        self.assertEqual(item["status"], "answered")
        result = await self.questions.result(self.owner, made["id"])
        self.assertEqual(result["status"], "claim")
        self.assertEqual(result["evidence"]["id"], source["event_id"])
        self.assertIn("đã làm xong", result["evidence"]["body"])
        self.assertEqual(await self.plugin.tasks(self.owner), [])
        self.assertEqual((await self.plugin.ctx.cases.read(KIND, item["engine_id"])).status, "done")
        await self.question_reply(made)
        await self.question_tick()
        sender.assert_awaited_once()
        self.qproactive.send_to.assert_not_awaited()
        self.assertEqual(sender.await_args.args[0]["thread_id"], "synthetic-group")

    async def test_group_question_sender_origin_marker_and_time_are_all_required(self):
        await self.question_ready()
        made = await self.question_make()
        before = await self.question_reply(made, mid="before-send")
        await self.question_send(made)
        code = correlation((await self.question_row(made))["code"])
        await self.question_reply(made, mid="wrong-sender", sender="impostor")
        await self.question_reply(made, mid="own-echo", origin="own")
        await self.question_reply(made, mid="no-marker", body="SYNTHETIC unrelated")
        await self.question_reply(made, mid="quoted", body="Quoting " + code + " question")
        await self.question_reply(made, mid="only-marker", body=code + " ")
        stale = await self.question_reply(made, mid="stale-source")
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_event SET source_at=received_at-interval '1 day' WHERE id=:id"),
                {"id": stale["event_id"]},
            )
        self.qclock[0] = datetime.now(UTC) + timedelta(seconds=31)
        await self.question_tick()
        self.assertEqual((await self.question_row(made))["status"], "waiting")
        valid = await self.question_reply(made, mid="valid-answer", body=code.lower() + " SYNTHETIC valid")
        self.qclock[0] += timedelta(seconds=31)
        await self.question_tick()
        result = await self.questions.result(self.owner, made["id"])
        self.assertEqual(result["evidence"]["id"], valid["event_id"])
        self.assertNotEqual(result["evidence"]["id"], before["event_id"])

    async def test_group_question_create_is_idempotent_and_limits_are_durable(self):
        await self.question_ready()
        one, two = await asyncio.gather(self.question_make(), self.question_make())
        self.assertEqual(one["id"], two["id"])
        with self.assertRaises(CnbError):
            await self.question_make(question="SYNTHETIC changed\nsecond line")
        await self.question_make(request_key="synthetic-second")
        with self.assertRaises(CnbError):
            await self.question_make(request_key="synthetic-third")
        self.assertEqual(len((await self.questions.list(self.owner))["items"]), 2)

    async def test_group_question_global_switch_blocks_create_approval_and_queued_send(self):
        await self.question_ready()
        self.qconfig[0] = CasesConfig(enabled=False)
        with self.assertRaises(CnbError):
            await self.question_make()
        self.qconfig[0] = CasesConfig(enabled=True)
        made = await self.question_make()
        await self.question_tick()
        self.qconfig[0] = CasesConfig(enabled=False)
        with self.assertRaises(CnbError):
            await self.publication_approve({"id": made["publication_id"]})
        self.qconfig[0] = CasesConfig(enabled=True)
        await self.publication_approve({"id": made["publication_id"]})
        self.qconfig[0] = CasesConfig(enabled=False)
        sender = AsyncMock()
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=sender))["status"], "canceled")
        sender.assert_not_awaited()

    async def test_group_question_wrong_account_and_revoked_identity_block_publication(self):
        await self.question_ready()
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_identity SET account='other-account' WHERE id=:id"),
                {"id": self.qidentity["id"]},
            )
        with self.assertRaises(CnbError):
            await self.question_make()
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_identity SET account='test' WHERE id=:id"),
                {"id": self.qidentity["id"]},
            )
        made = await self.question_make()
        await self.question_tick()
        await self.publication_approve({"id": made["publication_id"]})
        await PeopleService(self.plugin).revoke(self.owner, self.qidentity["id"], 1)
        sender = AsyncMock()
        await PublicationWorker(self.plugin).tick(send=sender)
        sender.assert_not_awaited()
        self.assertEqual((await self.question_row(made))["status"], "unavailable")

    async def test_group_question_expiry_and_cancel_never_send_or_reopen(self):
        await self.question_ready()
        made = await self.question_make()
        await self.question_tick()
        row = await self.question_row(made)
        await self.questions.cancel(self.owner, made["id"], row["revision"])
        self.qclock[0] += timedelta(seconds=31)
        await self.question_tick()
        self.assertEqual((await self.question_row(made))["status"], "canceled")
        second = await self.question_make(request_key="synthetic-second")
        await self.question_tick()
        self.qclock[0] += timedelta(hours=2)
        await self.question_tick()
        self.assertEqual((await self.question_row(second))["status"], "expired")
        with self.assertRaises(CnbError):
            await self.publication_approve({"id": second["publication_id"]})
        sender = AsyncMock()
        await PublicationWorker(self.plugin).tick(send=sender)
        sender.assert_not_awaited()

    async def test_group_question_unknown_delivery_does_not_capture_or_retry(self):
        await self.question_ready()
        made = await self.question_make()
        sender = AsyncMock(side_effect=TimeoutError)
        self.assertEqual((await self.question_send(made, sender))["status"], "unknown")
        await self.question_reply(made)
        self.qclock[0] = datetime.now(UTC) + timedelta(seconds=31)
        await self.question_tick()
        self.assertEqual((await self.question_row(made))["status"], "unknown")
        with self.assertRaises(CnbError):
            await self.questions.result(self.owner, made["id"])
        await PublicationWorker(self.plugin).tick(send=sender)
        sender.assert_awaited_once()

    async def test_group_question_source_deletion_and_policy_revocation_remove_result(self):
        await self.question_ready()
        made = await self.question_make()
        await self.question_send(made)
        source = await self.question_reply(made)
        self.qclock[0] = datetime.now(UTC) + timedelta(seconds=31)
        await self.question_tick()
        await self.questions.result(self.owner, made["id"])
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE id=:id"), {"id": source["event_id"]}
            )
        with self.assertRaises(CnbError):
            await self.questions.result(self.owner, made["id"])
        self.assertEqual((await self.question_row(made))["status"], "unavailable")
        await self.question_reply(made, mid="replacement")
        await self.question_tick()
        with self.assertRaises(CnbError):
            await self.questions.result(self.owner, made["id"])

    async def test_group_question_draft_is_immutable_and_http_is_owner_only(self):
        await self.question_ready()
        made = await self.question_make()
        with self.assertRaises(CnbError):
            await Publications(self.plugin).edit(
                self.owner,
                made["publication_id"],
                {
                    "revision": 1,
                    "conversation_id": self.qmapping["id"],
                    "public_text": "SYNTHETIC removed marker",
                },
            )
        with self.assertRaises(CnbError):
            await self.questions.list(ActorContext("impostor", "customer"))
        with self.assertRaises(CnbError):
            await self.questions.result(ActorContext("other-owner", "owner"), made["id"])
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
            self.assertEqual((await client.get("/group-questions")).status_code, 401)
            principal[0] = Principal("impostor", frozenset({CHAT}))
            self.assertEqual((await client.get("/group-questions")).status_code, 401)
            principal[0] = Principal(self.owner.subject, frozenset({ADMIN}))
            self.assertEqual((await client.get("/group-questions")).status_code, 200)
            self.assertEqual(
                (await client.post("/group-questions", json={"owner_subject": "impostor"})).status_code, 422
            )
