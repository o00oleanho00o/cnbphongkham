"""Two reviewed rounds, same group/UID, source and privacy guards on disposable PostgreSQL."""

import asyncio
from datetime import timedelta
from unittest.mock import AsyncMock

import httpx
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.publications import PublicationWorker
from cnb_assistant.routes import routes
from fastapi import FastAPI
from sqlalchemy import text

from agent_app.auth import ADMIN, CHAT, Principal


class FollowupCases:
    async def test_followup_explicit_private_route_is_retained_with_parent_and_revoke_blocks(self):
        from unittest.mock import patch

        from cnb_assistant.owner_access import OwnerAccess

        await self.followup_ready(dm=True)
        cutoff = self.qclock[0] + timedelta(days=2)
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_group_question SET retain_until=:at WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": self.root_row["id"], "at": cutoff},
            )
        child = await self.followup_make(result_route="zalo", result_identity_id=self.dm_identity["id"])
        delivery = await self.delivery_row(child)
        self.assertEqual(delivery["retain_until"], cutoff)
        self.assertEqual(delivery["status"], "awaiting_result")
        with patch("cnb_assistant.owner_access.GroupChannels.sync", new=AsyncMock()):
            await OwnerAccess(self.plugin).configure(
                self.owner, self.dm_identity["id"], self.dm_values(enabled=False, revision=1)
            )
        await self.question_tick()
        with self.assertRaises(CnbError):
            await self.publication_approve({"id": child["publication_id"]})

    async def test_followup_source_deleted_and_short_parent_retention_prevent_draft_or_send(self):
        await self.followup_ready()
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_group_question SET retain_until=:at WHERE tenant_id=:tenant AND id=:id"
                ),
                {
                    "tenant": self.tenant,
                    "id": self.root_row["id"],
                    "at": self.qclock[0] + timedelta(minutes=30),
                },
            )
        with self.assertRaises(CnbError):
            await self.followup_make()
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": self.root_source["event_id"]},
            )
        with self.assertRaises(CnbError):
            await self.followup_make(wait_minutes=15)
        self.assertEqual(len((await self.questions.list(self.owner))["items"]), 1)

    async def followup_ready(self, *, dm=False):
        if dm:
            await self.result_ready()
        else:
            await self.question_ready()
        self.root_question = await self.question_make()
        await self.question_send(self.root_question)
        self.root_source = await self.question_reply(self.root_question, mid="synthetic-root-answer")
        self.qclock[0] += timedelta(seconds=31)
        await self.question_tick()
        self.root_row = await self.question_row(self.root_question)
        self.assertEqual(self.root_row["status"], "answered")

    def followup_values(self, **changes):
        return {
            "parent_revision": self.root_row["revision"],
            "question": "SYNTHETIC còn thiếu tài liệu nào?",
            "wait_minutes": 60,
            "request_key": "synthetic-followup",
            "result_route": "web",
            "result_identity_id": None,
            **changes,
        }

    async def followup_make(self, **changes):
        return await self.questions.followup(
            self.owner, self.root_question["id"], self.followup_values(**changes)
        )

    async def test_followup_two_reviewed_rounds_restart_and_sources_are_linked(self):
        await self.followup_ready()
        child = await self.followup_make()
        row = await self.question_row(child)
        self.assertEqual((row["round_number"], row["parent_question_id"]), (2, self.root_row["id"]))
        self.assertEqual(row["conversation_id"], self.root_row["conversation_id"])
        self.assertEqual(row["recipient_identity_id"], self.root_row["recipient_identity_id"])
        self.assertEqual(row["notification_status"], "web_only")
        self.assertNotIn("SYNTHETIC đã làm xong", row["public_text"])
        provider = AsyncMock(return_value={"status": "provider_sent"})
        self.assertEqual((await PublicationWorker(self.plugin).tick(send=provider))["status"], "idle")
        provider.assert_not_awaited()
        self.restart_question_engine()
        await self.question_tick()
        await self.publication_approve({"id": child["publication_id"]})
        self.assertEqual(
            (await PublicationWorker(self.plugin, clock=lambda: self.qclock[0]).tick(send=provider))[
                "status"
            ],
            "provider_sent",
        )
        answer = await self.question_reply(child, mid="synthetic-child-answer")
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_event SET received_at=:at WHERE tenant_id=:tenant AND id=:id"),
                {
                    "tenant": self.tenant,
                    "id": answer["event_id"],
                    "at": self.qclock[0] + timedelta(seconds=1),
                },
            )
        self.qclock[0] += timedelta(seconds=31)
        await self.question_tick()
        result = await self.questions.result(self.owner, child["id"])
        self.assertEqual(result["round_number"], 2)
        self.assertNotEqual(result["evidence"]["id"], self.root_source["event_id"])
        await self.question_tick()
        provider.assert_awaited_once()
        self.assertEqual(
            (await self.questions.result(self.owner, self.root_row["id"]))["followup_id"], child["id"]
        )
        self.assertEqual(await self.plugin.tasks(self.owner), [])

    async def test_followup_duplicate_create_concurrent_is_one_child_and_branch_is_denied(self):
        await self.followup_ready()
        one, two = await asyncio.gather(self.followup_make(), self.followup_make())
        self.assertEqual(one["id"], two["id"])
        with self.assertRaises(CnbError):
            await self.followup_make(request_key="synthetic-another-child")
        with self.assertRaises(CnbError):
            await self.followup_make(question="SYNTHETIC changed same key")
        self.assertEqual(len((await self.questions.list(self.owner))["items"]), 2)

    async def test_followup_third_round_and_unanswered_parent_are_denied(self):
        await self.followup_ready()
        child = await self.followup_make()
        with self.assertRaises(CnbError):
            await self.questions.followup(
                self.owner,
                child["id"],
                self.followup_values(parent_revision=1, request_key="synthetic-third"),
            )
        self.assertEqual((await self.question_row(child))["status"], "pending")

    async def test_followup_stale_parent_revision_and_deadline_are_denied(self):
        await self.followup_ready()
        with self.assertRaises(CnbError):
            await self.followup_make(parent_revision=1)
        self.qclock[0] = self.root_row["created_at"] + timedelta(days=2)
        with self.assertRaises(CnbError):
            await self.followup_make()
        self.assertEqual(len((await self.questions.list(self.owner))["items"]), 1)

    async def test_followup_parent_source_changed_between_stage_and_send_is_blocked(self):
        await self.followup_ready()
        child = await self.followup_make()
        await self.question_tick()
        await self.publication_approve({"id": child["publication_id"]})
        worker = PublicationWorker(self.plugin)
        await worker.stage(child["publication_id"], self.owner)
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET body='SYNTHETIC changed answer' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": self.root_source["event_id"]},
            )
        provider = AsyncMock()
        await worker.deliver(child["publication_id"], self.owner, send=provider)
        provider.assert_not_awaited()
        self.assertEqual((await self.question_row(child))["status"], "unavailable")
        with self.assertRaises(CnbError):
            await self.questions.result(self.owner, child["id"])

    async def test_followup_parent_deletion_preserves_round_and_fails_closed(self):
        await self.followup_ready()
        child = await self.followup_make()
        async with self.engine.begin() as conn:
            await conn.execute(
                text("DELETE FROM agent_rt.cnb_publication WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": self.root_row["publication_id"]},
            )
        row = await self.question_row(child)
        self.assertEqual(
            (row["round_number"], row["parent_question_id"], row["status"]), (2, None, "unavailable")
        )
        provider = AsyncMock()
        await PublicationWorker(self.plugin).tick(send=provider)
        provider.assert_not_awaited()

    async def test_followup_retention_shortening_propagates_to_child_and_publication(self):
        await self.followup_ready()
        child = await self.followup_make()
        cutoff = self.qclock[0] + timedelta(minutes=30)
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_group_question SET retain_until=:at WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": self.root_row["id"], "at": cutoff},
            )
            retained = (
                (
                    await conn.execute(
                        text(
                            "SELECT q.retain_until,p.retain_until publication_retention FROM agent_rt.cnb_group_question q JOIN agent_rt.cnb_publication p ON (p.tenant_id,p.agent,p.id)=(q.tenant_id,q.agent,q.publication_id) WHERE q.tenant_id=:tenant AND q.id=:id"
                        ),
                        {"tenant": self.tenant, "id": child["id"]},
                    )
                )
                .mappings()
                .one()
            )
            self.assertEqual(retained["retain_until"], cutoff)
            self.assertEqual(retained["publication_retention"], cutoff)
        self.qclock[0] = cutoff + timedelta(seconds=1)
        self.assertEqual((await self.questions.list(self.owner))["items"], [])

    async def test_followup_owner_only_extra_destination_and_private_route_are_denied(self):
        await self.followup_ready()
        with self.assertRaises(CnbError):
            await self.questions.followup(
                ActorContext("other", "owner"), self.root_row["id"], self.followup_values()
            )
        with self.assertRaises(CnbError):
            await self.followup_make(result_route="zalo", result_identity_id=self.qidentity["id"])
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
            url = "/group-questions/" + self.root_row["id"] + "/followup"
            self.assertEqual((await client.post(url, json=self.followup_values())).status_code, 401)
            principal[0] = Principal(self.owner.subject, frozenset({CHAT}))
            self.assertEqual((await client.post(url, json=self.followup_values())).status_code, 401)
            principal[0] = Principal(self.owner.subject, frozenset({ADMIN}))
            self.assertEqual(
                (await client.post(url, json=self.followup_values(conversation_id="other"))).status_code, 422
            )
            self.assertEqual((await client.post(url, json=self.followup_values())).status_code, 201)
