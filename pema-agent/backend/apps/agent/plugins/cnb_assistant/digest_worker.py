"""One bounded scheduler/outbox worker. Canonical reports are generated before any private send."""

from __future__ import annotations

import asyncio
import hashlib
import json
from datetime import timedelta

from sqlalchemy import text

from .connector_auth import ConnectorAdmin
from .digest_calendar import in_quiet, latest_slot, next_slots
from .digest_origin import check_origin
from .digests import Digests
from .domain import CnbError
from .project_briefs import ProjectBriefs
from .report_periods import resolve_period
from .reports import ReportService


class DigestWorker:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.service = Digests(plugin, clock=clock)
        self.scope = self.service.scope
        self.clock = self.service.clock

    async def metadata(self, error=None):
        async with self.plugin.db.engine.begin() as conn:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_digest_runtime(tenant_id,agent,last_tick_at,last_error_code)
              VALUES(:tenant,:agent,:at,:error) ON CONFLICT(tenant_id,agent) DO UPDATE SET last_tick_at=:at,last_error_code=:error"""),
                {**self.scope, "at": self.clock(), "error": error},
            )

    async def finish(self, conn, rid, status, error=None):
        await conn.execute(
            text(
                "UPDATE agent_rt.cnb_digest_run SET status=:status,error_code=:error,finished_at=:at,revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
            ),
            {**self.scope, "id": rid, "status": status, "error": error, "at": self.clock()},
        )

    async def prune(self):
        async with self.plugin.db.engine.begin() as conn:
            # Removing the source-bound schedule cascades runs and canonical report bodies.
            await conn.execute(
                text("""DELETE FROM agent_rt.cnb_digest_schedule s WHERE s.tenant_id=:tenant AND s.agent=:agent
                AND s.origin_event_id IS NOT NULL AND (s.origin_retain_until<=:at OR EXISTS (
                SELECT 1 FROM agent_rt.cnb_event e JOIN agent_rt.cnb_owner_dm a
                ON (a.tenant_id,a.agent,a.conversation_id)=(e.tenant_id,e.agent,e.conversation_id)
                WHERE (e.tenant_id,e.agent,e.id)=(s.tenant_id,s.agent,s.origin_event_id)
                AND e.received_at+make_interval(days=>a.retention_days)<=:at))"""),
                {**self.scope, "at": self.clock()},
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_digest_run SET status='unknown',error_code='worker_interrupted',finished_at=:at,revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND status='sending'"""),
                {**self.scope, "at": self.clock()},
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_digest_run SET status=CASE WHEN attempts<3 AND scheduled_at>:cutoff THEN 'queued' ELSE 'error' END,
              error_code='generation_interrupted',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND status='generating'"""),
                {**self.scope, "cutoff": self.clock() - timedelta(minutes=15)},
            )
            await conn.execute(
                text(
                    "DELETE FROM agent_rt.cnb_report WHERE tenant_id=:tenant AND agent=:agent AND digest_run_id IS NOT NULL AND retain_until<=:at"
                ),
                {**self.scope, "at": self.clock()},
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_digest_run SET report_refs='[]',project_refs='[]',identity_id=NULL,access_revision=NULL,
              status=CASE WHEN status IN ('queued','generating','ready') THEN 'expired' ELSE status END,error_code='retention_expired',revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND retain_until<=:at AND (project_refs<>'[]' OR report_refs<>'[]' OR identity_id IS NOT NULL)"""),
                {**self.scope, "at": self.clock()},
            )

    async def authority(self, conn, actor, schedule, *, lock=False):
        await check_origin(self.plugin, conn, actor, schedule, self.clock(), lock=lock)
        await ProjectBriefs(self.plugin).verify(actor, schedule["project_refs"], conn=conn, lock=lock)
        if schedule["route"] == "zalo":
            policy = await self.service.policy_on(conn, actor, schedule["identity_id"], lock=lock)
            if not policy or policy["revision"] != schedule["access_revision"]:
                raise CnbError(409, "Quyền chat riêng đã thay đổi.")
            return policy
        return None

    async def materialize(self):
        async with self.plugin.db.engine.begin() as conn:
            rows = await self.service.rows(
                conn,
                "SELECT * FROM agent_rt.cnb_digest_schedule WHERE tenant_id=:tenant AND agent=:agent AND enabled AND next_run_at<=:at ORDER BY next_run_at,id LIMIT 1 FOR UPDATE SKIP LOCKED",
                {"at": self.clock()},
            )
            if not rows:
                return
            schedule = rows[0]
            actor = self.plugin.owner(schedule["owner_subject"])
            try:
                await self.authority(conn, actor, schedule)
            except CnbError:
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_digest_schedule SET enabled=false,error_code='scope_or_access_changed',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                    ),
                    {**self.scope, "id": schedule["id"]},
                )
                return
            slot = latest_slot(schedule, self.clock())
            if slot < schedule["next_run_at"]:
                return
            if slot > schedule["next_run_at"]:
                await self.service.insert_run(
                    conn, schedule, schedule["next_run_at"], "scheduled", status="missed", gap=slot
                )
            await self.service.insert_run(
                conn,
                schedule,
                slot,
                "scheduled",
                status="queued" if slot > self.clock() - timedelta(minutes=15) else "missed",
            )
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_digest_schedule SET next_run_at=:next WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                ),
                {**self.scope, "id": schedule["id"], "next": next_slots(schedule, self.clock(), 1)[0]},
            )

    async def generate(self, rid, actor):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.service.run_on(conn, actor, rid, lock=True)
            if row["status"] != "queued":
                return {"status": row["status"]}
            schedule = await self.service.row_on(conn, actor, row["schedule_id"])
            if schedule["revision"] != row["schedule_revision"] or (
                row["purpose"] == "scheduled" and not schedule["enabled"]
            ):
                await self.finish(conn, rid, "canceled", "schedule_changed")
                return {"status": "canceled"}
            if row["scheduled_at"] < self.clock() - timedelta(minutes=15):
                await self.finish(conn, rid, "missed", "generation_window_expired")
                return {"status": "missed"}
            try:
                if row["purpose"] == "scheduled":
                    await self.authority(conn, actor, schedule)
                else:
                    await check_origin(self.plugin, conn, actor, schedule, self.clock())
                    await ProjectBriefs(self.plugin).verify(actor, row["project_refs"], conn=conn)
            except CnbError:
                await self.finish(conn, rid, "blocked", "scope_or_access_changed")
                return {"status": "blocked"}
            if row["attempts"] >= 3:
                await self.finish(conn, rid, "error", "generation_budget")
                return {"status": "error"}
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_digest_run SET status='generating',attempts=attempts+1,revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                ),
                {**self.scope, "id": rid},
            )
        try:
            refs = []
            for project in await self.plugin.projects(actor):
                if project["id"] not in {r["project_id"] for r in row["project_refs"]}:
                    continue
                window = resolve_period(
                    row["scheduled_at"],
                    project["timezone"],
                    kind=schedule["report_kind"],
                    previous=schedule["previous"],
                )
                service = ReportService(self.plugin, clock=self.clock)
                made = await service.generate(actor, project["id"], period=window.key, digest_run_id=rid)
                report = await service.read(actor, project["id"], made["id"])
                refs.append(
                    {
                        "project_id": project["id"],
                        "id": made["id"],
                        "revision": report["revision"],
                        "label": report["artifact"]["label"],
                    }
                )
            async with self.plugin.db.engine.begin() as conn:
                current = await self.service.run_on(conn, actor, rid, lock=True)
                if current["status"] != "generating":
                    return {"status": current["status"]}
                await self.service.verify_run(conn, actor, {**current, "report_refs": refs})
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_digest_run SET report_refs=CAST(:refs AS jsonb),status=:status,error_code=NULL,finished_at=:finished,revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                    ),
                    {
                        **self.scope,
                        "id": rid,
                        "refs": json.dumps(refs),
                        "status": "web_ready" if row["route"] == "web" else "ready",
                        "finished": self.clock() if row["route"] == "web" else None,
                    },
                )
                await self.plugin._audit(conn, actor, "digest.report.ready", "digest_run", rid)
            return {"status": "web_ready" if row["route"] == "web" else "ready", "id": rid}
        except CnbError:
            async with self.plugin.db.engine.begin() as conn:
                current = await self.service.run_on(conn, actor, rid, lock=True)
                if current["status"] == "generating":
                    await self.finish(conn, rid, "blocked", "scope_or_report_changed")
            return {"status": "blocked"}
        except Exception:
            async with self.plugin.db.engine.begin() as conn:
                current = await self.service.run_on(conn, actor, rid, lock=True)
                if current["status"] == "generating":
                    await conn.execute(
                        text(
                            "UPDATE agent_rt.cnb_digest_run SET status=:status,error_code='generation_failed',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                        ),
                        {**self.scope, "id": rid, "status": "queued" if current["attempts"] < 3 else "error"},
                    )
            return {"status": "retry_pending"}

    async def stage(self, rid, actor):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.service.run_on(conn, actor, rid, lock=True)
            if row["status"] != "ready":
                return {"status": row["status"]}
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_digest_run SET status='sending',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                ),
                {**self.scope, "id": rid},
            )
        return {"status": "sending"}

    async def deliver(self, rid, actor, *, send=None):
        async with self.plugin.db.engine.begin() as conn:
            row = await self.service.run_on(conn, actor, rid)
            if row["status"] != "sending":
                return {"status": row["status"]}
            try:
                await self.service.verify_run(conn, actor, row, lock=True)
                schedule = await self.service.row_on(conn, actor, row["schedule_id"])
                policy = await self.authority(conn, actor, schedule, lock=True)
                held = await self.service.rows(
                    conn,
                    "SELECT enabled,revision FROM agent_rt.cnb_digest_schedule WHERE tenant_id=:tenant AND agent=:agent AND id=:id FOR SHARE",
                    {"id": schedule["id"]},
                )
                if (
                    not self.service.enabled()
                    or row["purpose"] != "scheduled"
                    or row["route"] != "zalo"
                    or not policy
                    or held[0]["revision"] != row["schedule_revision"]
                    or not held[0]["enabled"]
                    or row["identity_id"] != schedule["identity_id"]
                    or row["access_revision"] != policy["revision"]
                    or in_quiet(schedule, self.clock())
                ):
                    raise CnbError(409, "Lịch hoặc quyền nhận đã đổi, hoặc đang trong giờ yên lặng.")
                if row["scheduled_at"] < self.clock() - timedelta(minutes=15):
                    raise CnbError(410, "Đã quá khung gửi báo cáo.")
            except CnbError:
                current = await self.service.run_on(conn, actor, rid, lock=True)
                if current["status"] == "sending":
                    await self.finish(conn, rid, "blocked", "scope_schedule_or_access_changed")
                return {"status": "blocked"}
            current = await self.service.run_on(conn, actor, rid, lock=True)
            if current["status"] != "sending":
                return {"status": current["status"]}
            lines = [f"Báo cáo riêng theo lịch: {schedule['title'][:120]}"]
            for ref in row["report_refs"]:
                reports = await self.service.rows(
                    conn,
                    "SELECT artifact FROM agent_rt.cnb_report WHERE tenant_id=:tenant AND agent=:agent AND id=:id",
                    {"id": ref["id"]},
                )
                a = reports[0]["artifact"]
                c = a["current"]
                lines += [
                    f"{a['project_title'][:100]} · {a['label']} ({a['timezone']}): chưa xác nhận xong {c['open_tasks']}, quá hạn {c['overdue_tasks']}, báo xong chờ xác nhận {c['reported_done']}."
                ]
                if a["activity"]:
                    lines += [
                        f"Trong kỳ: {a['activity']['tasks_created']} việc mới, {a['activity']['requests_created']} yêu cầu mới."
                    ]
            lines += [
                "Số liệu theo bản đã lưu của từng dự án, không phải tỷ lệ tiến độ. Xem kỳ, thời điểm và nguồn trên Web → Lịch báo cáo."
            ]
            body = {
                "delivery_id": "cnb-"
                + hashlib.sha256(
                    f"{self.plugin.tenant}:{self.plugin.agent}:digest:{rid}".encode()
                ).hexdigest(),
                "thread_id": policy["thread_id"],
                "text": "\n".join(lines),
            }
            try:
                outcome = (
                    await send(body)
                    if send
                    else await ConnectorAdmin(self.plugin.ctx).call(
                        actor,
                        "POST",
                        "/accounts/" + policy["channel"].removeprefix("zalo-") + "/owner-dm-reply",
                        body,
                    )
                )
                status = "provider_sent" if outcome.get("status") == "provider_sent" else "unknown"
            except Exception:
                status = "unknown"
            await self.finish(conn, rid, status)
            await self.plugin._audit(conn, actor, "digest." + status, "digest_run", rid)
        return {"status": status, "id": rid}

    async def tick(self, *, send=None):
        if not self.service.enabled():
            return {"status": "disabled"}
        async with self.plugin.db.engine.connect() as guard:
            key = {"key": f"{self.plugin.tenant}:{self.plugin.agent}:digest-worker"}
            if not (
                await guard.execute(text("SELECT pg_try_advisory_lock(hashtextextended(:key,0))"), key)
            ).scalar_one():
                return {"status": "busy"}
            try:
                await self.prune()
                await self.metadata()
                await self.materialize()
                rows = await self.service.rows(
                    guard,
                    """SELECT d.id,s.owner_subject,d.status FROM agent_rt.cnb_digest_run d JOIN agent_rt.cnb_digest_schedule s
                  ON (s.tenant_id,s.agent,s.id)=(d.tenant_id,d.agent,d.schedule_id) WHERE d.tenant_id=:tenant AND d.agent=:agent AND d.status IN ('queued','ready')
                  ORDER BY d.created_at,d.id LIMIT 1""",
                )
                if not rows:
                    return {"status": "idle"}
                row = rows[0]
                actor = self.plugin.owner(row["owner_subject"])
                if row["status"] == "queued":
                    generated = await self.generate(row["id"], actor)
                    if generated["status"] != "ready":
                        return generated
                staged = await self.stage(row["id"], actor)
                return (
                    await self.deliver(row["id"], actor, send=send)
                    if staged["status"] == "sending"
                    else staged
                )
            finally:
                await guard.execute(text("SELECT pg_advisory_unlock(hashtextextended(:key,0))"), key)

    async def run(self):
        while True:
            try:
                await self.tick()
            except asyncio.CancelledError:
                raise
            except Exception:
                await self.metadata("digest_worker_failed")
            await asyncio.sleep(10)
