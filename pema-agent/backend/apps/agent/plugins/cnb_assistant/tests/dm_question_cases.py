"""Authorized owner DM drafts use the canonical question, source, review and delivery path."""

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, patch

from cnb_assistant.domain import CnbError
from cnb_assistant.owner_access import OwnerAccess
from cnb_assistant.owner_dm import OwnerDM
from cnb_assistant.people import PeopleService
from cnb_assistant.publications import PublicationWorker
from cnb_assistant.question_drafts import QuestionDrafts
from cnb_assistant.question_results import QuestionResults
from sqlalchemy import text

from agent_app.cases.engine import CasesConfig
from agentcore.harness.model.scripted import ScriptedModel


class DMQuestionCases:
    async def dm_question_ready(self):
        await self.question_ready()
        config = dict(self.plugin.ctx.config)
        await self.dm_enabled()
        self.plugin.ctx.config.update(config)

    async def dm_question_rows(self):
        return await self.plugin._all(
            """SELECT q.*,p.public_text,p.status publication_status,p.origin_event_id,p.origin_access_revision,p.retain_until publication_retention FROM agent_rt.cnb_group_question q JOIN agent_rt.cnb_publication p ON (p.tenant_id,p.agent,p.id)=(q.tenant_id,q.agent,q.publication_id) WHERE q.tenant_id=:tenant AND q.agent=:agent ORDER BY q.created_at""",
            {},
        )

    async def dm_question_prepare(self, body=None, mid="synthetic-question-command"):
        event = await self.dm_message(
            mid=mid, body=body or "Hỏi SYNTHETIC recipient trong nhóm AgentTest: SYNTHETIC tiến độ thế nào?"
        )
        model = ScriptedModel([])
        self.assertEqual((await OwnerDM(self.plugin).prepare_one(model=model))["status"], "prepared")
        self.assertEqual(model.requests, [])
        return event

    async def test_dm_question_draft_and_ack_commit_once_without_group_send_or_private_retrieval(self):
        await self.dm_question_ready()
        body = "Nhờ bạn hỏi SYNTHETIC recipient trong nhóm AgentTest: Nhắc tôi tiến độ đã đến đâu?"
        event = await self.dm_question_prepare(body=body)
        rows = await self.dm_question_rows()
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual((row["origin_event_id"], row["origin_access_revision"]), (event["event_id"], 1))
        self.assertIn("Nhắc tôi tiến độ đã đến đâu?", row["public_text"])
        self.assertNotIn("Nhờ bạn hỏi", row["public_text"])
        self.assertEqual(row["publication_status"], "draft")
        self.assertEqual(await self.plugin.tasks(self.owner), [])
        group_send = AsyncMock()
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=group_send))["status"], "idle")
        group_send.assert_not_awaited()
        ack = AsyncMock(return_value={"status": "provider_sent"})
        await OwnerDM(self.plugin).tick(send=ack)
        self.assertEqual(ack.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertIn("chưa gửi", ack.await_args.args[0]["text"])
        await self.dm_message(mid="synthetic-question-command", body=body)
        self.assertEqual((await OwnerDM(self.plugin).tick(send=ack))["status"], "idle")
        self.assertEqual(len(await self.dm_question_rows()), 1)
        ack.assert_awaited_once()

    async def test_dm_question_explicit_report_is_reviewed_then_sent_to_current_owner_with_source(self):
        await self.dm_question_ready()
        await self.dm_question_prepare(
            body="Hỏi SYNTHETIC recipient trong nhóm AgentTest rồi báo tôi: SYNTHETIC còn vướng gì?"
        )
        row = (await self.dm_question_rows())[0]
        self.assertEqual((await self.question_row(row))["notification_status"], "awaiting_result")
        sent = AsyncMock(return_value={"status": "provider_sent"})
        await self.question_send(row, sent)
        self.assertEqual(sent.await_args.args[0]["thread_id"], "synthetic-group")
        source = await self.question_reply(row)
        self.qclock[0] = datetime.now(UTC) + timedelta(seconds=31)
        await self.question_tick()
        self.assertEqual(
            (await self.questions.result(self.owner, row["id"]))["evidence"]["id"], source["event_id"]
        )
        report = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual(
            (await QuestionResults(self.plugin, clock=lambda: self.qclock[0]).tick(send=report))["status"],
            "provider_sent",
        )
        self.assertEqual(report.await_args.args[0]["thread_id"], "synthetic-owner")
        self.assertEqual(await self.plugin.tasks(self.owner), [])
        sent.assert_awaited_once()
        report.assert_awaited_once()

    async def test_dm_question_ambiguous_person_wrong_group_and_missing_uid_do_not_create(self):
        await self.dm_question_ready()
        people = PeopleService(self.plugin)
        person = await people.create(self.owner, "SYNTHETIC recipient")
        await people.confirm(
            self.owner,
            {"provider": "zalo", "account": "test", "external_id": "second-uid", "person_id": person["id"]},
        )
        for index, body in enumerate(
            (
                "Hỏi SYNTHETIC recipient trong nhóm AgentTest: SYNTHETIC ambiguous",
                "Hỏi UID foreign-uid trong nhóm AgentTest: SYNTHETIC wrong UID",
                "Hỏi UID SYNTHETIC-RECIPIENT trong nhóm AgentTest: SYNTHETIC wrong case UID",
                "Hỏi UID synthetic-recipient trong nhóm Unknown: SYNTHETIC group",
            )
        ):
            event = await self.dm_question_prepare(body=body, mid=f"ambiguous-{index}")
            await OwnerDM(self.plugin).deliver(
                event["event_id"], send=AsyncMock(return_value={"status": "provider_sent"})
            )
        self.assertEqual(await self.dm_question_rows(), [])
        await self.dm_question_prepare(
            body="Hỏi UID synthetic-recipient trong nhóm AgentTest: SYNTHETIC exact UID", mid="exact-uid"
        )
        self.assertEqual((await self.dm_question_rows())[0]["recipient_identity_id"], self.qidentity["id"])

    async def test_dm_question_negated_meta_scheduled_or_missing_group_clarifies_without_model(self):
        await self.dm_question_ready()
        for index, body in enumerate(
            (
                "Đừng hỏi SYNTHETIC recipient trong nhóm AgentTest: SYNTHETIC no",
                "Ví dụ hỏi SYNTHETIC recipient trong nhóm AgentTest: SYNTHETIC no",
                "Ngày mai hỏi SYNTHETIC recipient trong nhóm AgentTest: SYNTHETIC no",
                "Hỏi SYNTHETIC recipient tiến độ rồi báo tôi",
            )
        ):
            event = await self.dm_question_prepare(body=body, mid=f"clarify-{index}")
            await OwnerDM(self.plugin).deliver(
                event["event_id"], send=AsyncMock(return_value={"status": "provider_sent"})
            )
        self.assertEqual(await self.dm_question_rows(), [])

    async def test_dm_question_off_engine_draft_never_enables_or_sends_and_feature_off_creates_nothing(self):
        await self.dm_question_ready()
        self.qconfig[0] = CasesConfig(enabled=False)
        event = await self.dm_question_prepare()
        row = (await self.dm_question_rows())[0]
        self.assertEqual(row["publication_status"], "draft")
        with self.assertRaises(CnbError):
            await self.publication_approve({"id": row["publication_id"]})
        self.assertFalse((await self.questions.runtime())["enabled"])
        await OwnerDM(self.plugin).deliver(
            event["event_id"], send=AsyncMock(return_value={"status": "provider_sent"})
        )
        self.plugin.ctx.config["group_questions_enabled"] = False
        await self.dm_question_prepare(
            body="Hỏi SYNTHETIC recipient trong nhóm AgentTest: SYNTHETIC disabled", mid="disabled"
        )
        self.assertEqual(len(await self.dm_question_rows()), 1)

    async def test_dm_question_source_delete_cascades_all_records_and_revoked_grant_blocks_send(self):
        await self.dm_question_ready()
        event = await self.dm_question_prepare(
            body="Hỏi SYNTHETIC recipient trong nhóm AgentTest rồi báo tôi: SYNTHETIC source-bound"
        )
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        self.assertEqual(await self.dm_question_rows(), [])
        self.assertEqual(
            await self.plugin._all(
                "SELECT question_id FROM agent_rt.cnb_question_delivery WHERE tenant_id=:tenant AND agent=:agent",
                {},
            ),
            [],
        )
        await self.dm_question_prepare(mid="new-command")
        row = (await self.dm_question_rows())[0]
        await self.question_tick()
        await self.publication_approve({"id": row["publication_id"]})
        worker = PublicationWorker(self.plugin)
        await worker.stage(row["publication_id"], self.owner)
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(revision=1, enabled=False)
            )
        sent = AsyncMock()
        await worker.deliver(row["publication_id"], self.owner, send=sent)
        sent.assert_not_awaited()
        self.assertEqual((await self.question_row(row))["status"], "unavailable")

    async def test_dm_question_short_report_grant_rolls_back_question_and_publication(self):
        await self.dm_question_ready()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_owner_dm SET expires_at=now()+interval '30 minutes' WHERE tenant_id=:tenant"
                ),
                {"tenant": self.tenant},
            )
        await self.dm_question_prepare(
            body="Hỏi SYNTHETIC recipient trong nhóm AgentTest rồi báo tôi: SYNTHETIC too short"
        )
        self.assertEqual(await self.dm_question_rows(), [])
        self.assertEqual(
            await self.plugin._all(
                "SELECT id FROM agent_rt.cnb_publication WHERE tenant_id=:tenant AND agent=:agent", {}
            ),
            [],
        )
        self.assertIn("chưa tạo hoặc gửi", (await OwnerDM(self.plugin).load())["prepared_text"])

    async def test_dm_question_exception_before_ack_rolls_back_and_new_worker_recovers_once(self):
        await self.dm_question_ready()
        await self.dm_message(body="Hỏi SYNTHETIC recipient trong nhóm AgentTest: SYNTHETIC crash recovery")
        original = QuestionDrafts.prepare_on

        async def interrupted(service, *args):
            await original(service, *args)
            raise RuntimeError("SYNTHETIC crash before commit")

        with patch.object(QuestionDrafts, "prepare_on", new=interrupted):
            with self.assertRaises(RuntimeError):
                await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([]))
        self.assertEqual(await self.dm_question_rows(), [])
        await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([]))
        self.assertEqual(len(await self.dm_question_rows()), 1)

    async def test_dm_question_retention_caps_all_records_and_disabled_private_feature_blocks_review(self):
        await self.dm_question_ready()
        event = await self.dm_message(
            body="Hỏi SYNTHETIC recipient trong nhóm AgentTest rồi báo tôi: SYNTHETIC retention"
        )
        async with self.engine.begin() as conn:
            received = (
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_event SET received_at=now()-interval '29 days' WHERE tenant_id=:tenant AND id=:id RETURNING received_at"
                    ),
                    {"tenant": self.tenant, "id": event["event_id"]},
                )
            ).scalar_one()
        await OwnerDM(self.plugin).prepare_one(model=ScriptedModel([]))
        row = (await self.dm_question_rows())[0]
        self.assertEqual(row["retain_until"], received + timedelta(days=30))
        self.assertEqual(row["publication_retention"], row["retain_until"])
        delivery = (
            await self.plugin._all(
                "SELECT retain_until FROM agent_rt.cnb_question_delivery WHERE tenant_id=:tenant AND agent=:agent",
                {},
            )
        )[0]
        self.assertEqual(delivery["retain_until"], row["retain_until"])
        self.plugin.ctx.config["owner_dm_enabled"] = False
        with self.assertRaises(CnbError):
            await self.publication_approve({"id": row["publication_id"]})
