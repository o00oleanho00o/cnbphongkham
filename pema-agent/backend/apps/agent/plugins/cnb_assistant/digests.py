"""Opt-in private digest schedules and canonical report references. No model or group route."""

from __future__ import annotations

import hashlib
import json
import uuid
from datetime import UTC, datetime, timedelta

from sqlalchemy import text

from .digest_calendar import calendar, clock_value, in_quiet, next_slots
from .digest_origin import check_origin, check_run_origin
from .domain import CnbError
from .owner_access import OwnerAccess
from .project_briefs import ProjectBriefs
from .reports import ReportService, rows_on


class Digests:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}
        self.clock = clock or (lambda: datetime.now(UTC))

    def enabled(self):
        config = getattr(self.plugin.ctx, "config", {})
        return bool(config.get("digests_enabled", False) and config.get("report_generation_enabled", False))

    async def rows(self, conn, query, params=None):
        return await rows_on(conn, query, {**self.scope, **(params or {})})

    async def owner_on(self, conn, actor):
        await ProjectBriefs(self.plugin).owner_on(actor, conn)

    async def policy_on(self, conn, actor, identity_id, *, lock=False):
        if not getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False):
            return None
        found = await self.rows(
            conn,
            """SELECT a.conversation_id,c.thread_id FROM agent_rt.cnb_owner_dm a
          JOIN agent_rt.cnb_conversation c ON (c.tenant_id,c.agent,c.id)=(a.tenant_id,a.agent,a.conversation_id)
          WHERE a.tenant_id=:tenant AND a.agent=:agent AND a.owner_subject=:owner AND a.identity_id=:identity""",
            {"owner": actor.subject, "identity": identity_id},
        )
        if not found:
            return None
        policy = await OwnerAccess(self.plugin).active(
            found[0]["conversation_id"], found[0]["thread_id"], conn=conn, lock=lock
        )
        return policy if policy and policy["expires_at"] > self.clock() else None

    async def projects_on(self, conn, actor, ids, *, lock=False):
        await self.owner_on(conn, actor)
        if (
            not 1 <= len(ids) <= 4
            or len(set(ids)) != len(ids)
            or any(not isinstance(pid, str) or not 1 <= len(pid) <= 128 for pid in ids)
        ):
            raise CnbError(422, "Chọn từ1 đến4 dự án khác nhau cho mỗi lịch.")
        projects = await self.rows(
            conn,
            """SELECT id,title,timezone,revision,retention_days FROM agent_rt.cnb_project
          WHERE tenant_id=:tenant AND agent=:agent AND id=ANY(CAST(:ids AS text[])) AND status='active'
          AND retention_days IS NOT NULL ORDER BY id"""
            + (" FOR SHARE" if lock else ""),
            {"ids": ids},
        )
        if len(projects) != len(ids):
            raise CnbError(409, "Dự án cần còn hoạt động và có thời hạn lưu trước khi dùng trong lịch.")
        return projects

    async def config_on(self, conn, actor, values, *, lock=False):
        if not self.enabled():
            raise CnbError(409, "Báo cáo định kỳ đang tắt trên server.")
        calendar(values)
        clock_value(values["quiet_start"])
        clock_value(values["quiet_end"])
        in_quiet(values)
        title = values["title"].strip()
        if not 1 <= len(title) <= 120:
            raise CnbError(422, "Tên lịch cần từ1 đến120ký tự.")
        if values["report_kind"] not in ("snapshot", "daily", "weekly", "monthly") or (
            values["report_kind"] == "snapshot" and values["previous"]
        ):
            raise CnbError(422, "Chọn đúng loại và kỳ báo cáo; bản hiện tại không dùng kỳ trước.")
        if values["route"] not in ("web", "zalo") or (values["route"] == "web" and values.get("identity_id")):
            raise CnbError(422, "Chọn chỉ lưu Web hoặc chat riêng đúng UID chủ đã cấp quyền.")
        projects = await self.projects_on(conn, actor, values["project_ids"], lock=lock)
        slots = next_slots(values, self.clock())
        policy = None
        if values["route"] == "zalo":
            if in_quiet(values):
                raise CnbError(
                    422,
                    "Giờ nhận Zalo nằm trong khung yên lặng. Đổi giờ hoặc tắt khung yên lặng cho lịch này.",
                )
            policy = await self.policy_on(conn, actor, values.get("identity_id"), lock=lock)
            if not policy or policy["expires_at"] < slots[0] + timedelta(minutes=15):
                raise CnbError(
                    409,
                    "Quyền chat riêng của chủ cần còn hiệu lực qua lần chạy kế tiếp và15phút sau đó. Gia hạn hoặc chọn Web.",
                )
        return {
            **values,
            "title": title,
            "project_refs": [{"project_id": p["id"], "revision": p["revision"]} for p in projects],
            "projects": projects,
            "next_runs": slots,
            "access_revision": policy["revision"] if policy else None,
            "identity_id": values.get("identity_id") if policy else None,
            "destination": {
                "account": policy["channel"].removeprefix("zalo-"),
                "uid": policy["thread_id"],
                "expires_at": policy["expires_at"],
            }
            if policy
            else None,
        }

    async def require_health(self, conn):
        runtime = await self.rows(
            conn,
            "SELECT last_tick_at,last_error_code FROM agent_rt.cnb_digest_runtime WHERE tenant_id=:tenant AND agent=:agent",
        )
        if (
            not runtime
            or runtime[0]["last_error_code"]
            or runtime[0]["last_tick_at"] < self.clock() - timedelta(minutes=1)
        ):
            raise CnbError(
                409,
                "Bộ lịch chưa có nhịp hoạt động mới hoặc đang lỗi. Lưu lịch tắt và kiểm tra server trước khi bật/chạy thử.",
            )

    async def preview(self, actor, values):
        async with self.plugin.db.engine.connect() as conn:
            config = await self.config_on(conn, actor, values)
        return {
            k: config[k]
            for k in ("projects", "next_runs", "destination", "timezone", "report_kind", "previous", "route")
        }

    async def row_on(self, conn, actor, sid, *, lock=False):
        await self.owner_on(conn, actor)
        rows = await self.rows(
            conn,
            "SELECT * FROM agent_rt.cnb_digest_schedule WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner AND id=:id"
            + (" FOR UPDATE" if lock else ""),
            {"owner": actor.subject, "id": sid},
        )
        if not rows:
            raise CnbError(404, "Không tìm thấy lịch riêng của bạn.")
        return rows[0]

    async def save(self, actor, values, sid=None, *, review_digest=None):
        async with self.plugin.db.engine.begin() as conn:
            return await self.save_on(conn, actor, values, sid, review_digest=review_digest)

    async def save_on(self, conn, actor, values, sid=None, *, origin=None, review_digest=None):
        if origin and (sid or values.get("enabled")):
            raise CnbError(422, "Lệnh chat riêng chỉ được tạo lịch tắt mới.")
        digest = hashlib.sha256(
            json.dumps(
                {
                    **{k: v for k, v in values.items() if k not in ("request_key", "revision")},
                    **(
                        {
                            "origin_event_id": origin["origin_event_id"],
                            "origin_access_revision": origin["origin_access_revision"],
                        }
                        if origin
                        else {}
                    ),
                },
                sort_keys=True,
            ).encode()
        ).hexdigest()
        await self.owner_on(conn, actor)
        await conn.execute(
            text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
            {"key": f"{self.plugin.tenant}:{self.plugin.agent}:digest-owner:{actor.subject}"},
        )
        if sid is None:
            old = await self.rows(
                conn,
                "SELECT * FROM agent_rt.cnb_digest_schedule WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner AND request_key=:key",
                {"owner": actor.subject, "key": values["request_key"]},
            )
            if old:
                if old[0]["request_digest"] != digest:
                    raise CnbError(409, "Mã yêu cầu đã dùng cho lịch khác. Tải lại trước khi lưu.")
                if old[0].get("origin_event_id"):
                    await check_origin(self.plugin, conn, actor, old[0], self.clock())
                return {"id": old[0]["id"], "duplicate": True}
        current = await self.row_on(conn, actor, sid) if sid else None
        # Source and access locks precede schedule locks: source deletion cascades schedules.
        bound = current or origin or {}
        origin_policy = await check_origin(self.plugin, conn, actor, bound, self.clock(), lock=True)
        current = await self.row_on(conn, actor, sid, lock=True) if sid else None
        if current and current["revision"] != values["revision"]:
            raise CnbError(409, "Lịch đã được sửa. Tải lại để tránh ghi đè.")
        config = await self.config_on(conn, actor, values, lock=True)
        if (
            origin_policy
            and config["next_runs"][0] + timedelta(minutes=15 if values["route"] == "zalo" else 0)
            > origin_policy["retain_until"]
        ):
            raise CnbError(
                409,
                "Thời hạn lưu tin gốc không đủ cho lần chạy kế tiếp. Tạo lịch mới trên Web với hạn phù hợp.",
            )
        if current and origin_policy and values["enabled"]:
            if review_digest != self.review_hash(current, config, origin_policy):
                raise CnbError(
                    409,
                    "Xem trước lịch từ chat riêng trước khi bật. Nội dung, quyền hoặc lần chạy có thể đã đổi.",
                )
        counts = await self.rows(
            conn,
            "SELECT count(*) total,count(*) FILTER(WHERE enabled AND id<>:id) active FROM agent_rt.cnb_digest_schedule WHERE tenant_id=:tenant AND agent=:agent AND owner_subject=:owner",
            {"owner": actor.subject, "id": sid or ""},
        )
        if (not sid and counts[0]["total"] >= 20) or (values["enabled"] and counts[0]["active"] >= 3):
            raise CnbError(409, "Tối đa20lịch đã lưu và3lịch đang bật. Sửa hoặc tắt lịch cũ để tiếp tục.")
        if values["enabled"]:
            await self.require_health(conn)
        sid = sid or uuid.uuid4().hex
        params = {
            **self.scope,
            **config,
            "id": sid,
            "owner": actor.subject,
            "refs": json.dumps(config["project_refs"]),
            "next": config["next_runs"][0],
            "at": self.clock(),
            "key": values.get("request_key"),
            "digest": digest,
            "origin": bound.get("origin_event_id"),
            "origin_revision": bound.get("origin_access_revision"),
            "origin_hash": bound.get("origin_content_hash"),
            "origin_retain": origin_policy["retain_until"] if origin_policy else None,
        }
        if current:
            await conn.execute(
                text("""UPDATE agent_rt.cnb_digest_schedule SET title=:title,project_refs=CAST(:refs AS jsonb),
              timezone=:timezone,cadence=:cadence,weekday=:weekday,local_time=:local_time,report_kind=:report_kind,previous=:previous,
              route=:route,identity_id=:identity_id,access_revision=:access_revision,quiet_enabled=:quiet_enabled,quiet_start=:quiet_start,
              quiet_end=:quiet_end,enabled=:enabled,next_run_at=:next,revision=revision+1,updated_at=:at,error_code=NULL,origin_retain_until=:origin_retain
              WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                params,
            )
            await conn.execute(
                text("""UPDATE agent_rt.cnb_digest_run SET status='canceled',finished_at=:at,error_code='schedule_changed',revision=revision+1
              WHERE tenant_id=:tenant AND agent=:agent AND schedule_id=:id AND status IN ('queued','generating','ready')"""),
                params,
            )
        else:
            await conn.execute(
                text("""INSERT INTO agent_rt.cnb_digest_schedule
              (tenant_id,agent,id,owner_subject,title,project_refs,timezone,cadence,weekday,local_time,report_kind,previous,route,
              identity_id,access_revision,quiet_enabled,quiet_start,quiet_end,enabled,next_run_at,request_key,request_digest,origin_event_id,origin_access_revision,origin_retain_until,origin_content_hash)
              VALUES(:tenant,:agent,:id,:owner,:title,CAST(:refs AS jsonb),:timezone,:cadence,:weekday,:local_time,:report_kind,:previous,:route,
              :identity_id,:access_revision,:quiet_enabled,:quiet_start,:quiet_end,:enabled,:next,:key,:digest,:origin,:origin_revision,:origin_retain,:origin_hash)"""),
                params,
            )
        await self.plugin._audit(conn, actor, "digest.schedule.saved", "digest_schedule", sid)
        return {"id": sid, "revision": current["revision"] + 1 if current else 1, "duplicate": False}

    def values(self, row):
        keys = (
            "title",
            "timezone",
            "cadence",
            "weekday",
            "local_time",
            "report_kind",
            "previous",
            "route",
            "identity_id",
            "quiet_enabled",
            "quiet_start",
            "quiet_end",
            "enabled",
            "revision",
        )
        return {**{k: row[k] for k in keys}, "project_ids": [r["project_id"] for r in row["project_refs"]]}

    def review_hash(self, row, config, origin_policy):
        fields = (
            "title",
            "timezone",
            "cadence",
            "weekday",
            "local_time",
            "report_kind",
            "previous",
            "route",
            "identity_id",
            "quiet_enabled",
            "quiet_start",
            "quiet_end",
            "project_refs",
            "destination",
            "next_runs",
        )
        payload = {
            "id": row["id"],
            "revision": row["revision"],
            "config": {k: config[k] for k in fields},
            "origin_until": origin_policy["retain_until"] if origin_policy else None,
        }
        return hashlib.sha256(json.dumps(payload, sort_keys=True, default=str).encode()).hexdigest()

    async def review(self, actor, sid, revision):
        async with self.plugin.db.engine.connect() as conn:
            row = await self.row_on(conn, actor, sid)
            if row["revision"] != revision:
                raise CnbError(409, "Lịch đã đổi. Tải lại trước khi xem trước và bật.")
            origin_policy = await check_origin(self.plugin, conn, actor, row, self.clock())
            config = await self.config_on(conn, actor, self.values(row))
            if (
                origin_policy
                and config["next_runs"][0] + timedelta(minutes=15 if row["route"] == "zalo" else 0)
                > origin_policy["retain_until"]
            ):
                raise CnbError(409, "Tin gốc sẽ hết hạn trước lần chạy kế tiếp. Tạo lịch mới trên Web.")
        return {
            "id": sid,
            "revision": revision,
            "review_digest": self.review_hash(row, config, origin_policy),
            "title": row["title"],
            "cadence": row["cadence"],
            "weekday": row["weekday"],
            "local_time": row["local_time"],
            "quiet_enabled": row["quiet_enabled"],
            "quiet_start": row["quiet_start"],
            "quiet_end": row["quiet_end"],
            **{
                k: config[k]
                for k in (
                    "projects",
                    "next_runs",
                    "destination",
                    "timezone",
                    "report_kind",
                    "previous",
                    "route",
                )
            },
            "origin_retain_until": origin_policy["retain_until"] if origin_policy else None,
        }

    async def toggle(self, actor, sid, revision, enabled, *, review_digest=None):
        async with self.plugin.db.engine.connect() as conn:
            row = await self.row_on(conn, actor, sid)
        if row["revision"] != revision:
            raise CnbError(409, "Lịch đã đổi. Tải lại trước khi bật/tắt.")
        if enabled:
            return await self.save(
                actor, {**self.values(row), "enabled": True}, sid, review_digest=review_digest
            )
        async with self.plugin.db.engine.begin() as conn:
            row = await self.row_on(conn, actor, sid, lock=True)
            if row["revision"] != revision:
                raise CnbError(409, "Lịch đã đổi. Tải lại trước khi tắt.")
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_digest_schedule SET enabled=false,revision=revision+1,updated_at=:at,error_code=NULL WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                ),
                {**self.scope, "id": sid, "at": self.clock()},
            )
            await conn.execute(
                text(
                    "UPDATE agent_rt.cnb_digest_run SET status='canceled',finished_at=:at,error_code='schedule_disabled',revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND schedule_id=:id AND status IN ('queued','generating','ready')"
                ),
                {**self.scope, "id": sid, "at": self.clock()},
            )
            await self.plugin._audit(conn, actor, "digest.schedule.disabled", "digest_schedule", sid)
        return {"id": sid, "revision": revision + 1, "enabled": False}

    async def list(self, actor):
        async with self.plugin.db.engine.connect() as conn:
            await self.owner_on(conn, actor)
            schedules = await self.rows(
                conn,
                """SELECT s.*,i.account,i.external_id FROM agent_rt.cnb_digest_schedule s
              LEFT JOIN agent_rt.cnb_identity i ON (i.tenant_id,i.agent,i.id)=(s.tenant_id,s.agent,s.identity_id)
              WHERE s.tenant_id=:tenant AND s.agent=:agent AND s.owner_subject=:owner ORDER BY s.created_at DESC,s.id LIMIT 20""",
                {"owner": actor.subject},
            )
            runtime = await self.rows(
                conn,
                "SELECT last_tick_at,last_error_code FROM agent_rt.cnb_digest_runtime WHERE tenant_id=:tenant AND agent=:agent",
            )
            visible = []
            for row in schedules:
                try:
                    origin_policy = await check_origin(self.plugin, conn, actor, row, self.clock())
                    visible.append(
                        {
                            **{
                                k: v
                                for k, v in row.items()
                                if k
                                not in ("origin_event_id", "origin_content_hash", "origin_access_revision")
                            },
                            "from_owner_dm": bool(origin_policy),
                            "origin_status": "valid" if origin_policy else "independent",
                            "origin_retain_until": origin_policy["retain_until"] if origin_policy else None,
                        }
                    )
                except CnbError:
                    visible.append(
                        {
                            "id": row["id"],
                            "revision": row["revision"],
                            "enabled": row["enabled"],
                            "title": "Lịch từ chat riêng đã bị chặn",
                            "from_owner_dm": True,
                            "origin_status": "blocked",
                            "error_code": "origin_changed",
                        }
                    )
        return {
            "items": visible,
            "configured": self.enabled(),
            "runtime": runtime[0] if runtime else None,
            "owner_dm_configured": bool(
                getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False)
            ),
        }

    async def run_on(self, conn, actor, rid, *, lock=False):
        await self.owner_on(conn, actor)
        rows = await self.rows(
            conn,
            """SELECT d.* FROM agent_rt.cnb_digest_run d JOIN agent_rt.cnb_digest_schedule s
          ON (s.tenant_id,s.agent,s.id)=(d.tenant_id,d.agent,d.schedule_id)
          WHERE d.tenant_id=:tenant AND d.agent=:agent AND d.id=:id AND s.owner_subject=:owner"""
            + (" FOR UPDATE OF d" if lock else ""),
            {"id": rid, "owner": actor.subject},
        )
        if not rows:
            raise CnbError(404, "Không tìm thấy lần chạy báo cáo riêng.")
        return rows[0]

    async def history(self, actor, page=0):
        async with self.plugin.db.engine.connect() as conn:
            await self.owner_on(conn, actor)
            rows = await self.rows(
                conn,
                """SELECT d.*,s.title FROM agent_rt.cnb_digest_run d JOIN agent_rt.cnb_digest_schedule s
              ON (s.tenant_id,s.agent,s.id)=(d.tenant_id,d.agent,d.schedule_id)
              WHERE d.tenant_id=:tenant AND d.agent=:agent AND s.owner_subject=:owner
              ORDER BY d.created_at DESC,d.id LIMIT 31 OFFSET :offset""",
                {"owner": actor.subject, "offset": max(0, page) * 30},
            )
            visible = []
            for row in rows[:30]:
                try:
                    await check_run_origin(self.plugin, conn, actor, row["id"], self.clock())
                    visible.append({**row, "origin_status": "valid"})
                except CnbError:
                    visible.append(
                        {
                            k: row[k]
                            for k in (
                                "id",
                                "schedule_id",
                                "purpose",
                                "status",
                                "scheduled_at",
                                "skipped_through",
                            )
                        }
                        | {
                            "title": "Bản từ chat riêng đã bị chặn",
                            "origin_status": "blocked",
                            "route": "restricted",
                            "error_code": "origin_changed",
                        }
                    )
        return {"items": visible, "has_more": len(rows) > 30, "page": max(0, page)}

    async def verify_run(self, conn, actor, row, *, lock=False):
        await check_run_origin(self.plugin, conn, actor, row["id"], self.clock(), lock=lock)
        if row["retain_until"] <= self.clock() or not row["project_refs"]:
            raise CnbError(410, "Bản theo lịch đã hết thời hạn lưu.")
        await ProjectBriefs(self.plugin).verify(actor, row["project_refs"], conn=conn, lock=lock)
        await ReportService(self.plugin, clock=self.clock).verify_refs(
            actor, row["report_refs"], conn=conn, lock=lock
        )
        if len(row["report_refs"]) != len(row["project_refs"]):
            raise CnbError(409, "Báo cáo chưa tạo đủ các dự án đã chọn.")
        # The project's report locks serialize source invalidation. Read source age/hash without
        # a source row lock, avoiding the source-delete -> project lock inversion.
        for ref in row["report_refs"]:
            reports = await self.rows(
                conn,
                "SELECT artifact FROM agent_rt.cnb_report WHERE tenant_id=:tenant AND agent=:agent AND id=:id",
                {"id": ref["id"]},
            )
            for source in reports[0]["artifact"].get("source_refs", []):
                matches = await self.rows(
                    conn,
                    """SELECT s.id FROM agent_rt.cnb_source s JOIN agent_rt.cnb_project p
                  ON (p.tenant_id,p.agent,p.id)=(s.tenant_id,s.agent,s.project_id)
                  WHERE s.tenant_id=:tenant AND s.agent=:agent AND s.id=:id AND s.project_id=:project
                  AND s.content_hash=:hash AND s.created_at+make_interval(days=>p.retention_days)>:at""",
                    {
                        "id": source["source_id"],
                        "project": ref["project_id"],
                        "hash": source["source_hash"],
                        "at": self.clock(),
                    },
                )
                if not matches:
                    raise CnbError(409, "Nguồn báo cáo đã đổi hoặc hết thời hạn lưu.")

    async def read_run(self, actor, rid):
        async with self.plugin.db.engine.connect() as conn:
            row = await self.run_on(conn, actor, rid)
            await self.verify_run(conn, actor, row)
        reports = []
        for ref in row["report_refs"]:
            reports.append(
                {
                    **ref,
                    "report": await ReportService(self.plugin, clock=self.clock).read(
                        actor, ref["project_id"], ref["id"], ref["revision"]
                    ),
                }
            )
        return {"run": row, "reports": reports}

    async def enqueue_preview(self, actor, sid, key):
        async with self.plugin.db.engine.begin() as conn:
            await self.owner_on(conn, actor)
            await conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtextextended(:key,0))"),
                {"key": f"{self.plugin.tenant}:{self.plugin.agent}:digest-owner:{actor.subject}"},
            )
            schedule = await self.row_on(conn, actor, sid, lock=True)
            if not self.enabled():
                raise CnbError(409, "Bộ lịch đang tắt trên server.")
            await self.require_health(conn)
            await check_origin(self.plugin, conn, actor, schedule, self.clock())
            await ProjectBriefs(self.plugin).verify(actor, schedule["project_refs"], conn=conn)
            old = await self.rows(
                conn,
                "SELECT id FROM agent_rt.cnb_digest_run WHERE tenant_id=:tenant AND agent=:agent AND schedule_id=:schedule AND occurrence_key=:key",
                {"schedule": sid, "key": "preview:" + key},
            )
            if old:
                return {"id": old[0]["id"], "duplicate": True}
            count = await self.rows(
                conn,
                """SELECT count(*) n FROM agent_rt.cnb_digest_run d JOIN agent_rt.cnb_digest_schedule s
              ON (s.tenant_id,s.agent,s.id)=(d.tenant_id,d.agent,d.schedule_id)
              WHERE d.tenant_id=:tenant AND d.agent=:agent AND s.owner_subject=:owner AND d.purpose='preview' AND d.created_at>:since""",
                {"owner": actor.subject, "since": self.clock() - timedelta(hours=1)},
            )
            if count[0]["n"] >= 4:
                raise CnbError(409, "Đã tạo4bản xem thử trong1giờ. Xem lịch sử hoặc chờ trước khi thử tiếp.")
            rid = await self.insert_run(conn, schedule, self.clock(), "preview", key="preview:" + key)
            await self.plugin._audit(conn, actor, "digest.preview.queued", "digest_run", rid)
        return {"id": rid, "status": "queued", "duplicate": False}

    async def insert_run(self, conn, schedule, slot, purpose, *, status="queued", key=None, gap=None):
        projects = await self.projects_on(
            conn,
            self.plugin.owner(schedule["owner_subject"]),
            [r["project_id"] for r in schedule["project_refs"]],
        )
        retention = min(p["retention_days"] for p in projects)
        route = schedule["route"] if purpose == "scheduled" else "web"
        if route == "zalo":
            policy = await self.policy_on(
                conn, self.plugin.owner(schedule["owner_subject"]), schedule["identity_id"]
            )
            if policy:
                retention = min(retention, policy["retention_days"])
        origin_policy = await check_origin(
            self.plugin, conn, self.plugin.owner(schedule["owner_subject"]), schedule, self.clock()
        )
        retain = self.clock() + timedelta(days=retention)
        if origin_policy:
            retain = min(retain, origin_policy["retain_until"])
        rid = uuid.uuid4().hex
        made = await self.rows(
            conn,
            """INSERT INTO agent_rt.cnb_digest_run
          (tenant_id,agent,id,schedule_id,schedule_revision,purpose,occurrence_key,scheduled_at,skipped_through,
          project_refs,route,identity_id,access_revision,status,created_at,retain_until,finished_at)
          VALUES(:tenant,:agent,:id,:schedule,:revision,:purpose,:key,:slot,:gap,CAST(:refs AS jsonb),:route,:identity,:access,:status,:at,:retain,:finished)
          ON CONFLICT(tenant_id,agent,schedule_id,occurrence_key) DO NOTHING RETURNING id""",
            {
                "id": rid,
                "schedule": schedule["id"],
                "revision": schedule["revision"],
                "purpose": purpose,
                "key": key or f"{schedule['revision']}:{slot.isoformat()}",
                "slot": slot,
                "gap": gap,
                "refs": json.dumps(schedule["project_refs"]),
                "route": route,
                "identity": schedule["identity_id"] if route == "zalo" else None,
                "access": schedule["access_revision"] if route == "zalo" else None,
                "status": status,
                "at": self.clock(),
                "retain": retain,
                "finished": self.clock() if status == "missed" else None,
            },
        )
        return made[0]["id"] if made else None
