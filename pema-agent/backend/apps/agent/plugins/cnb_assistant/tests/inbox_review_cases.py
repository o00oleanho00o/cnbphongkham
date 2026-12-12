"""Canonical review journeys and private evidence boundaries in disposable PostgreSQL."""

import uuid

import httpx
from cnb_assistant.domain import ActorContext, CnbError
from cnb_assistant.inbox_review import InboxReview
from cnb_assistant.memory import MemoryService
from cnb_assistant.routes import routes
from fastapi import FastAPI
from sqlalchemy import text

from agent_app.auth import ADMIN, CHAT, Principal


class InboxReviewCases:
    async def review_item(self, kind, entity, *, project=None):
        item_id = uuid.uuid4().hex
        async with self.engine.begin() as conn:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_inbox(tenant_id,agent,id,project_id,reason,entity_type,entity_id)
                VALUES(:tenant,'cnb-assistant',:id,:project,'fixture_review',:kind,:entity)"""),
                {
                    "tenant": self.tenant,
                    "id": item_id,
                    "project": project or self.project["id"],
                    "kind": kind,
                    "entity": entity,
                },
            )
        return item_id

    async def test_inbox_review_fact_quote_and_review_use_canonical_record(self):
        memory = MemoryService(self.plugin)
        source = await self.plugin.source(
            self.owner,
            {
                "project_id": self.project["id"],
                "title": "SYNTHETIC evidence",
                "body": "SYNTHETIC reviewed quote.",
                "format": "text",
            },
        )
        fact = await memory.propose_fact(
            self.owner,
            self.project["id"],
            {
                "source_id": source["id"],
                "line": 1,
                "quote": "SYNTHETIC reviewed quote.",
                "statement": "SYNTHETIC proposal",
                "kind": "proposal",
            },
        )
        item = (await self.plugin.inbox(self.owner))[0]
        detail = await InboxReview(self.plugin).detail(self.owner, self.project["id"], item["id"])
        self.assertEqual(detail["entity"]["id"], fact["id"])
        self.assertEqual(detail["evidence"][0]["text"], "SYNTHETIC reviewed quote.")
        self.assertEqual(detail["evidence"][0]["source_id"], source["id"])
        await memory.review_fact(
            self.owner,
            self.project["id"],
            fact["id"],
            {"revision": 1, "status": "confirmed", "reason": "Read original"},
        )
        reread = await InboxReview(self.plugin).detail(self.owner, self.project["id"], item["id"])
        self.assertEqual(reread["item"]["state"], "resolved")
        self.assertEqual(reread["entity"]["state"], "confirmed")

    async def test_inbox_review_event_retention_and_listen_revocation_hide_content(self):
        conversation = await self.conversation()
        event = await self.fixture_event("review-private-boundary", "SYNTHETIC evidence sentinel")
        item = await self.review_item("event", event["event_id"])
        service = InboxReview(self.plugin)
        self.assertEqual(
            (await service.detail(self.owner, self.project["id"], item))["evidence"][0]["text"],
            "SYNTHETIC evidence sentinel",
        )
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_event SET received_at=now()-interval '31 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
        expired = await service.detail(self.owner, self.project["id"], item)
        self.assertIsNone(expired["entity"])
        self.assertEqual(expired["evidence"], [])
        self.assertNotIn("sentinel", str(expired))
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_event SET received_at=now() WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": event["event_id"]},
            )
            await conn.execute(
                text("UPDATE agent_rt.cnb_conversation SET listen=false WHERE tenant_id=:tenant AND id=:id"),
                {"tenant": self.tenant, "id": conversation["id"]},
            )
        self.assertEqual((await service.detail(self.owner, self.project["id"], item))["evidence"], [])

    async def test_inbox_review_missing_or_cross_project_target_does_not_leak(self):
        from cnb_assistant.work import WorkService

        other = await self.plugin.create_project(
            self.owner, {"title": "SYNTHETIC other project", "retention_days": 30}
        )
        task = await WorkService(self.plugin).create_task(
            self.owner, other["id"], {"title": "CROSS_PROJECT_SENTINEL"}
        )
        item = await self.review_item("task", task["id"])
        detail = await InboxReview(self.plugin).detail(self.owner, self.project["id"], item)
        self.assertIsNone(detail["entity"])
        self.assertNotIn("CROSS_PROJECT_SENTINEL", str(detail))
        for actor, project, expected in [
            (ActorContext("customer", "customer"), self.project["id"], 403),
            (self.owner, other["id"], 404),
        ]:
            with self.assertRaises(CnbError) as denied:
                await InboxReview(self.plugin).detail(actor, project, item)
            self.assertEqual(denied.exception.status, expected)

    async def test_inbox_review_private_event_requires_current_owner_policy(self):
        await self.dm_enabled()
        event = await self.dm_message(body="SYNTHETIC private evidence")
        rows = await self.plugin._all(
            "SELECT project_id FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent AND id=:id",
            {"id": event["event_id"]},
        )
        project = rows[0]["project_id"]
        item = await self.review_item("event", event["event_id"], project=project)
        service = InboxReview(self.plugin)
        self.assertEqual(
            (await service.detail(self.owner, project, item))["evidence"][0]["text"],
            "SYNTHETIC private evidence",
        )
        with self.assertRaises(CnbError) as denied:
            await service.detail(ActorContext("other-owner", "owner"), project, item)
        self.assertEqual(denied.exception.status, 403)
        self.plugin.ctx.config["owner_dm_enabled"] = False
        self.assertEqual((await service.detail(self.owner, project, item))["evidence"], [])
        self.plugin.ctx.config["owner_dm_enabled"] = True
        async with self.engine.begin() as conn:
            await conn.execute(
                text("UPDATE agent_rt.cnb_owner_dm SET enabled=false WHERE tenant_id=:tenant"),
                {"tenant": self.tenant},
            )
        self.assertEqual((await service.detail(self.owner, project, item))["evidence"], [])

    async def test_inbox_review_http_auth_pagination_and_type_filters(self):
        for index in range(55):
            await self.review_item("fact", f"missing-{index:03d}")
        await self.review_item("event", "other-kind")
        app = FastAPI()

        @app.middleware("http")
        async def principal(request, call_next):
            token = request.headers.get("authorization")
            if token == "Bearer owner":
                request.state.principal = Principal(self.owner.subject, frozenset({ADMIN, CHAT}))
            if token == "Bearer chat":
                request.state.principal = Principal("apikey:fixture", frozenset({CHAT}))
            return await call_next(request)

        app.include_router(routes(self.plugin))
        async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url="http://fixture") as client:
            path = f"/inbox?project_id={self.project['id']}&kind=fact"
            self.assertEqual((await client.get(path)).status_code, 401)
            self.assertEqual(
                (await client.get(path, headers={"Authorization": "Bearer chat"})).status_code, 401
            )
            headers = {"Authorization": "Bearer owner"}
            first = (await client.get(path, headers=headers)).json()
            second = (await client.get(path + "&page=1", headers=headers)).json()
            self.assertEqual((len(first["items"]), len(second["items"])), (50, 5))
            self.assertTrue(first["has_more"])
            self.assertFalse(second["has_more"])
            self.assertFalse({r["id"] for r in first["items"]} & {r["id"] for r in second["items"]})
            self.assertEqual((await client.get(path + "&state=invalid", headers=headers)).status_code, 422)
            self.assertEqual((await client.get("/inbox?kind=forged", headers=headers)).status_code, 422)
            target = f"/projects/{self.project['id']}/inbox/{first['items'][0]['id']}"
            self.assertEqual((await client.get(target)).status_code, 401)
            self.assertEqual(
                (await client.get(target, headers={"Authorization": "Bearer chat"})).status_code, 401
            )
            response = await client.get(target, headers=headers)
            self.assertEqual(response.status_code, 200)
            self.assertIsNone(response.json()["entity"])

    async def test_inbox_review_long_evidence_is_bounded_and_source_expiry_hides_entity(self):
        memory = MemoryService(self.plugin)
        quote = "SYNTHETIC " + ("x" * 5000)
        source = await self.plugin.source(
            self.owner,
            {"project_id": self.project["id"], "title": "Bounded source", "body": quote, "format": "text"},
        )
        await memory.propose_fact(
            self.owner,
            self.project["id"],
            {
                "source_id": source["id"],
                "line": 1,
                "quote": quote,
                "statement": "SOURCE_EXPIRY_SENTINEL",
                "kind": "claim",
            },
        )
        item = (await self.plugin.inbox(self.owner))[0]
        detail = await InboxReview(self.plugin).detail(self.owner, self.project["id"], item["id"])
        self.assertEqual(len(detail["evidence"][0]["text"]), 4000)
        self.assertTrue(detail["evidence"][0]["truncated"])
        async with self.engine.begin() as conn:
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_source SET created_at=now()-interval '31 days' WHERE tenant_id=:tenant AND id=:id"
                ),
                {"tenant": self.tenant, "id": source["id"]},
            )
        expired = await InboxReview(self.plugin).detail(self.owner, self.project["id"], item["id"])
        self.assertIsNone(expired["entity"])
        self.assertNotIn("SOURCE_EXPIRY_SENTINEL", str(expired))
