"""Private calendar reports over canonical work, with a separate current backlog."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from sqlalchemy import text

from .digest_origin import check_run_origin
from .domain import CnbError
from .owner_access import OwnerAccess
from .project_briefs import ProjectBriefs
from .report_periods import resolve_period

TASK_LABELS = {
    "open": "Cần làm",
    "in_progress": "Đang làm",
    "waiting": "Đang chờ",
    "deferred": "Tạm hoãn",
    "reported_done": "Báo xong · chờ xác nhận",
    "completed": "Đã được chủ xác nhận xong",
    "canceled": "Đã hủy",
}
COMMITMENT_LABELS = {
    "recorded": "Đã ghi nhận",
    "active": "Đang theo dõi",
    "missed": "Chủ xác nhận trễ",
    "fulfilled": "Đã thực hiện",
    "renegotiated": "Đã đàm phán lại",
    "canceled": "Đã hủy",
}


async def rows_on(conn, query, params):
    return [dict(r) for r in (await conn.execute(text(query), params)).mappings().all()]


def human_body(artifact):
    zone = ZoneInfo(artifact["timezone"])

    def when(value):
        if not value:
            return "chưa đặt hạn"
        moment = datetime.fromisoformat(value) if isinstance(value, str) else value
        return moment.astimezone(zone).strftime("%d/%m/%Y %H:%M")

    current = artifact["current"]
    lines = [
        f"Báo cáo riêng · {artifact['project_title']}",
        artifact["label"],
        f"Dữ liệu lúc {when(artifact['as_of'])} ({artifact['timezone']}).",
    ]
    activity = artifact["activity"]
    if activity:
        lines += [
            "",
            "Hoạt động trong kỳ",
            f"Việc mới: {activity['tasks_created']}; yêu cầu mới: {activity['requests_created']}.",
            f"Việc có lượt báo xong: {activity['reported_done_tasks']}; việc có lượt chủ xác nhận xong: {activity['completed_tasks']}.",
        ]
        for item in activity["changes"]:
            lines.append(
                f"- {when(item['at'])}: {item['title']} · {item['from_label']} → {item['to_label']}."
            )
        if activity["changes_total"] > len(activity["changes"]):
            lines.append(
                f"Hiển thị {len(activity['changes'])}/{activity['changes_total']} lần đổi trạng thái."
            )
    lines += [
        "",
        "Việc còn cần chú ý tại thời điểm tạo",
        f"Chưa được xác nhận xong: {current['open_tasks']}; quá hạn: {current['overdue_tasks']}; báo xong chờ xác nhận: {current['reported_done']}.",
        f"Yêu cầu cần xem: {current['requests_to_review']}; cam kết chưa đóng: {current['open_commitments']}.",
    ]
    for item in current["tasks"]:
        lines.append(f"- {item['state_label']}: {item['title']} · {when(item['due_at'])}.")
    if current["open_tasks"] > len(current["tasks"]):
        lines.append(
            f"Hiển thị {len(current['tasks'])}/{current['open_tasks']} việc. Mở Công việc để xem tiếp."
        )
    for item in current["commitments"]:
        lines.append(f"- {item['status_label']}: {item['quote']} · {when(item['due_at'])}.")
    if current["open_commitments"] > len(current["commitments"]):
        lines.append(f"Hiển thị {len(current['commitments'])}/{current['open_commitments']} cam kết.")
    lines += ["", *artifact["coverage_notes"]]
    return "\n".join(lines)


class ReportService:
    def __init__(self, plugin, *, clock=None):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}
        self.clock = clock or (lambda: datetime.now(UTC))

    async def generate(
        self,
        actor,
        project_id,
        period=None,
        *,
        kind=None,
        anchor_date=None,
        previous=False,
        refresh=False,
        origin_event_id=None,
        digest_run_id=None,
    ):
        actor.require_owner()
        now = self.clock()
        if period and period.startswith("scheduled:") and not digest_run_id:
            raise CnbError(
                422,
                "Bản theo lịch được quản lý tại Lịch báo cáo. Tạo báo cáo thủ công với kỳ ngày/tuần/tháng riêng.",
            )
        async with self.plugin.db.engine.begin() as conn:
            await ProjectBriefs(self.plugin).owner_on(actor, conn)
            if digest_run_id:
                await check_run_origin(self.plugin, conn, actor, digest_run_id, now)
            if origin_event_id:
                origins = await rows_on(
                    conn,
                    """SELECT conversation_id,sender_id,received_at FROM agent_rt.cnb_event
                  WHERE tenant_id=:tenant AND agent=:agent AND id=:event""",
                    {**self.scope, "event": origin_event_id},
                )
                access = (
                    await OwnerAccess(self.plugin).active(
                        origins[0]["conversation_id"], origins[0]["sender_id"], conn=conn
                    )
                    if origins
                    else None
                )
                if (
                    not access
                    or access["owner_subject"] != actor.subject
                    or origins[0]["received_at"] < now - timedelta(days=access["retention_days"])
                ):
                    raise CnbError(403, "Tin gốc không thuộc chat riêng của chủ đang được cấp quyền.")
            params = {**self.scope, "project": project_id, "at": now, "id": uuid.uuid4().hex}
            found = await rows_on(
                conn,
                """SELECT title,timezone FROM agent_rt.cnb_project
              WHERE tenant_id=:tenant AND agent=:agent AND id=:project AND status='active' FOR UPDATE""",
                params,
            )
            if not found:
                raise CnbError(404, "Không tìm thấy dự án đang hoạt động.")
            project = found[0]
            window = resolve_period(
                now, project["timezone"], period=period, kind=kind, anchor_date=anchor_date, previous=previous
            )
            params["period"] = window.key
            params.update(digest=None, retain=None)
            if digest_run_id:
                runs = await rows_on(
                    conn,
                    """SELECT d.project_refs,d.retain_until FROM agent_rt.cnb_digest_run d
                  JOIN agent_rt.cnb_digest_schedule s ON (s.tenant_id,s.agent,s.id)=(d.tenant_id,d.agent,d.schedule_id)
                  WHERE d.tenant_id=:tenant AND d.agent=:agent AND d.id=:run AND s.owner_subject=:owner
                  AND d.status='generating' AND d.retain_until>:at""",
                    {**params, "run": digest_run_id, "owner": actor.subject},
                )
                if not runs or project_id not in {r["project_id"] for r in runs[0]["project_refs"]}:
                    raise CnbError(403, "Lần chạy báo cáo không cấp phạm vi dự án này.")
                params.update(
                    period="scheduled:" + digest_run_id + ":" + window.key,
                    digest=digest_run_id,
                    retain=runs[0]["retain_until"],
                )
            existing = await rows_on(
                conn,
                """SELECT id,status,artifact,generated_at,origin_event_id FROM agent_rt.cnb_report
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND period=:period FOR UPDATE""",
                params,
            )
            # A Web copy remains independent even when refreshed from a later DM.
            origin = None if existing and existing[0]["origin_event_id"] is None else origin_event_id
            params["origin"] = origin
            if (
                existing
                and existing[0]["status"] == "private"
                and existing[0]["artifact"]
                and not refresh
                and existing[0]["generated_at"] > now - timedelta(minutes=5)
            ):
                if existing[0]["origin_event_id"] != origin:
                    artifact = {**existing[0]["artifact"], "origin": "owner_dm" if origin else "web"}
                    await conn.execute(
                        text("""UPDATE agent_rt.cnb_report SET origin_event_id=:origin,
                      artifact=CAST(:artifact AS jsonb),revision=revision+1 WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                        {
                            **params,
                            "id": existing[0]["id"],
                            "artifact": json.dumps(artifact, ensure_ascii=False),
                        },
                    )
                return {
                    "id": existing[0]["id"],
                    "status": "private",
                    "duplicate": True,
                    "delivery": "not_requested",
                }
            tasks = await rows_on(
                conn,
                """SELECT id,title,state,due_at,source_id,source_line FROM agent_rt.cnb_task
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND state NOT IN ('completed','canceled')
              ORDER BY due_at NULLS LAST,created_at,id LIMIT 100""",
                params,
            )
            current = (
                await rows_on(
                    conn,
                    """SELECT count(*) FILTER(WHERE state NOT IN ('completed','canceled')) open_tasks,
              count(*) FILTER(WHERE state NOT IN ('completed','canceled') AND due_at<:at) overdue_tasks,
              count(*) FILTER(WHERE state='reported_done') reported_done
              FROM agent_rt.cnb_task WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project""",
                    params,
                )
            )[0]
            current["requests_to_review"] = (
                await conn.execute(
                    text("""SELECT count(*) FROM agent_rt.cnb_request
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND state IN ('new','assessing','deferred')"""),
                    params,
                )
            ).scalar_one()
            commitments = await rows_on(
                conn,
                """SELECT id,quote,source_id,source_line,status,due_at,count(*) OVER() total
              FROM agent_rt.cnb_commitment WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project
              AND status IN ('recorded','active','missed') ORDER BY due_at NULLS LAST,created_at,id LIMIT 50""",
                params,
            )
            current["open_commitments"] = commitments[0]["total"] if commitments else 0
            for item in tasks:
                item["state_label"] = TASK_LABELS[item["state"]]
            for item in commitments:
                item["status_label"] = COMMITMENT_LABELS[item["status"]]
                item.pop("total", None)
            current.update(tasks=tasks, commitments=commitments)
            activity = None
            provenance = list(tasks) + list(commitments)
            if window.start:
                params.update(start=window.start, end=min(window.end, now))
                activity = (
                    await rows_on(
                        conn,
                        """SELECT count(*) changes_total,
                  count(DISTINCT task_id) FILTER(WHERE to_state='reported_done') reported_done_tasks,
                  count(DISTINCT task_id) FILTER(WHERE to_state='completed') completed_tasks
                  FROM agent_rt.cnb_task_change WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project
                  AND at>=:start AND at<:end""",
                        params,
                    )
                )[0]
                changes = await rows_on(
                    conn,
                    """SELECT c.task_id,t.title,c.from_state,c.to_state,c.at,t.source_id,t.source_line
                  FROM agent_rt.cnb_task_change c JOIN agent_rt.cnb_task t ON (t.tenant_id,t.agent,t.id)=(c.tenant_id,c.agent,c.task_id)
                  WHERE c.tenant_id=:tenant AND c.agent=:agent AND c.project_id=:project AND c.at>=:start AND c.at<:end
                  ORDER BY c.at DESC,c.id DESC LIMIT 50""",
                    params,
                )
                for item in changes:
                    item["from_label"] = TASK_LABELS[item["from_state"]]
                    item["to_label"] = TASK_LABELS[item["to_state"]]
                activity["changes"] = changes
                activity["tasks_created"] = (
                    await conn.execute(
                        text("""SELECT count(*) FROM agent_rt.cnb_task WHERE tenant_id=:tenant AND agent=:agent
                  AND project_id=:project AND created_at>=:start AND created_at<:end"""),
                        params,
                    )
                ).scalar_one()
                activity["requests_created"] = (
                    await conn.execute(
                        text("""SELECT count(*) FROM agent_rt.cnb_request WHERE tenant_id=:tenant AND agent=:agent
                  AND project_id=:project AND created_at>=:start AND created_at<:end"""),
                        params,
                    )
                ).scalar_one()
                provenance.extend(changes)
            sources = {}
            for item in provenance:
                if item.get("source_id"):
                    sources.setdefault(item["source_id"], set()).add(item.get("source_line") or 1)
            source_rows = (
                await rows_on(
                    conn,
                    """SELECT id,title,content_hash FROM agent_rt.cnb_source WHERE tenant_id=:tenant AND agent=:agent
              AND project_id=:project AND id=ANY(CAST(:ids AS text[]))""",
                    {**params, "ids": list(sources)},
                )
                if sources
                else []
            )
            refs = [
                {
                    "source_id": s["id"],
                    "title": s["title"],
                    "line_start": line,
                    "line_end": line,
                    "source_hash": s["content_hash"],
                    "project_id": project_id,
                }
                for s in source_rows
                for line in sorted(sources[s["id"]])
            ]
            artifact = {
                "version": 1,
                "origin": "digest" if digest_run_id else "owner_dm" if origin else "web",
                "label": window.label,
                "kind": window.kind,
                "timezone": window.timezone,
                "project_id": project_id,
                "project_title": project["title"],
                "as_of": now,
                "window": {
                    "start": window.start,
                    "end_exclusive": window.end,
                    "observed_until": min(window.end, now),
                }
                if window.start
                else None,
                "current": current,
                "activity": activity,
                "source_refs": refs,
                "coverage_notes": [
                    "Hoạt động trong kỳ dựa vào lúc tạo việc/yêu cầu và nhật ký trạng thái đã lưu; không phải toàn bộ trao đổi hoặc lịch sử Zalo.",
                    "Việc còn mở là tình hình hiện tại tại thời điểm tạo, gồm cả việc có từ trước kỳ. Báo xong vẫn cần chủ xác nhận.",
                    "Các lượt báo xong/xác nhận trong kỳ có thể thuộc cùng một việc; không cộng thành tỷ lệ tiến độ. Không có công cụ gửi nhóm/nhân viên từ báo cáo này.",
                ],
            }
            artifact = json.loads(json.dumps(artifact, ensure_ascii=False, default=str))
            params.update(artifact=json.dumps(artifact, ensure_ascii=False), body=human_body(artifact))
            if existing:
                params["id"] = existing[0]["id"]
                await conn.execute(
                    text("""UPDATE agent_rt.cnb_report SET body=:body,artifact=CAST(:artifact AS jsonb),status='private',
                  revision=revision+1,generated_at=:at,origin_event_id=:origin,digest_run_id=:digest,retain_until=:retain
                  WHERE tenant_id=:tenant AND agent=:agent AND id=:id"""),
                    params,
                )
            else:
                await conn.execute(
                    text("""INSERT INTO agent_rt.cnb_report(tenant_id,agent,id,project_id,period,body,artifact,generated_at,origin_event_id,digest_run_id,retain_until)
                  VALUES(:tenant,:agent,:id,:project,:period,:body,CAST(:artifact AS jsonb),:at,:origin,:digest,:retain)"""),
                    params,
                )
            await self.plugin._audit(conn, actor, "report.generated", "report", params["id"])
        return {"id": params["id"], "status": "private", "duplicate": False, "delivery": "not_requested"}

    async def list(self, actor, project_id, page=0):
        async with self.plugin.db.engine.connect() as conn:
            await ProjectBriefs(self.plugin).owner_on(actor, conn)
            rows = await rows_on(
                conn,
                """SELECT id,period,status,revision,generated_at,digest_run_id,artifact->>'label' label,
              artifact->>'kind' kind,artifact->>'timezone' timezone FROM agent_rt.cnb_report
              WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND (retain_until IS NULL OR retain_until>:at)
              ORDER BY generated_at DESC,id LIMIT 51 OFFSET :offset""",
                {**self.scope, "project": project_id, "offset": max(0, page) * 50, "at": self.clock()},
            )
            visible = []
            for row in rows[:50]:
                try:
                    if row["digest_run_id"]:
                        await check_run_origin(self.plugin, conn, actor, row["digest_run_id"], self.clock())
                    visible.append(row)
                except CnbError:
                    continue
        return {"reports": visible, "has_more": len(rows) > 50, "page": max(0, page)}

    async def read(self, actor, project_id, report_id, revision=None):
        async with self.plugin.db.engine.connect() as conn:
            await ProjectBriefs(self.plugin).owner_on(actor, conn)
            rows = await rows_on(
                conn,
                """SELECT r.id,r.period,r.body,r.artifact,r.status,r.revision,r.generated_at,r.digest_run_id FROM agent_rt.cnb_report r
              JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(r.tenant_id,r.agent,r.project_id)
              WHERE r.tenant_id=:tenant AND r.agent=:agent AND r.project_id=:project AND r.id=:id AND r.status='private' AND p.status='active'
              AND (r.retain_until IS NULL OR r.retain_until>:at)""",
                {**self.scope, "project": project_id, "id": report_id, "at": self.clock()},
            )
        if not rows:
            raise CnbError(
                404, "Báo cáo không còn hợp lệ hoặc ngoài phạm vi này. Tạo lại từ dữ liệu hiện tại."
            )
        async with self.plugin.db.engine.connect() as conn:
            if rows[0]["digest_run_id"]:
                await check_run_origin(self.plugin, conn, actor, rows[0]["digest_run_id"], self.clock())
            await self._verify_digest_sources(conn, rows[0]["artifact"])
        if revision is not None and rows[0]["revision"] != revision:
            raise CnbError(409, "Báo cáo đã có phiên bản khác. Mở danh sách Báo cáo để đọc bản mới.")
        return {
            **rows[0],
            "delivery": "see_digest_run"
            if rows[0]["artifact"].get("origin") == "digest"
            else "not_requested",
        }

    async def verify_refs(self, actor, refs, *, conn=None, lock=False):
        if conn is None:
            async with self.plugin.db.engine.connect() as opened:
                return await self.verify_refs(actor, refs, conn=opened, lock=lock)
        await ProjectBriefs(self.plugin).owner_on(actor, conn)
        expected = {}
        for ref in refs:
            key = (ref["project_id"], ref["id"])
            if key in expected and expected[key] != ref["revision"]:
                raise CnbError(409, "Các lượt dùng phiên bản báo cáo khác nhau. Hãy tạo báo cáo mới.")
            expected[key] = ref["revision"]
        if len(expected) > 64:
            raise CnbError(409, "Quá nhiều báo cáo trong một cuộc trao đổi. Hãy thu hẹp yêu cầu.")
        if not expected:
            return
        # Lock original DM/access before report/project rows to avoid source-delete inversion.
        origins = await rows_on(
            conn,
            "SELECT DISTINCT digest_run_id FROM agent_rt.cnb_report WHERE tenant_id=:tenant AND agent=:agent AND id=ANY(CAST(:ids AS text[])) AND digest_run_id IS NOT NULL",
            {**self.scope, "ids": [key[1] for key in expected]},
        )
        for origin in origins:
            await check_run_origin(self.plugin, conn, actor, origin["digest_run_id"], self.clock(), lock=lock)
        rows = await rows_on(
            conn,
            """SELECT r.project_id,r.id,r.revision,r.artifact FROM agent_rt.cnb_report r JOIN agent_rt.cnb_project p
          ON (p.tenant_id,p.agent,p.id)=(r.tenant_id,r.agent,r.project_id) WHERE r.tenant_id=:tenant AND r.agent=:agent
          AND r.id=ANY(CAST(:ids AS text[])) AND r.status='private' AND p.status='active'
          AND (r.retain_until IS NULL OR r.retain_until>:at) ORDER BY r.project_id,r.id"""
            + (" FOR SHARE OF p,r" if lock else ""),
            {**self.scope, "ids": [key[1] for key in expected], "at": self.clock()},
        )
        if {(r["project_id"], r["id"]): r["revision"] for r in rows} != expected:
            raise CnbError(409, "Báo cáo đã đổi hoặc dữ liệu gốc bị xóa. Hãy tạo lại trước khi trả lời.")
        for row in rows:
            await self._verify_digest_sources(conn, row["artifact"])

    async def _verify_digest_sources(self, conn, artifact):
        if not artifact or artifact.get("origin") != "digest":
            return
        expected = {(ref["source_id"], ref["source_hash"]) for ref in artifact.get("source_refs", [])}
        if not expected:
            return
        # Report/project locks serialize source invalidation before send. Taking source
        # locks here would invert the source-delete -> project lock order.
        found = await rows_on(
            conn,
            """SELECT s.id,s.content_hash FROM agent_rt.cnb_source s
          JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(s.tenant_id,s.agent,s.project_id)
          WHERE s.tenant_id=:tenant AND s.agent=:agent AND s.project_id=:project
          AND s.id=ANY(CAST(:ids AS text[])) AND p.status='active'
          AND s.created_at+make_interval(days=>p.retention_days)>:at""",
            {
                **self.scope,
                "project": artifact["project_id"],
                "ids": [ref[0] for ref in expected],
                "at": self.clock(),
            },
        )
        if {(row["id"], row["content_hash"]) for row in found} != expected:
            raise CnbError(409, "Nguồn báo cáo đã đổi hoặc hết thời hạn lưu.")
