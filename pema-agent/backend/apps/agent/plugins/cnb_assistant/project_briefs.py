"""Read-only, comparable snapshots of canonical work. No inferred progress percentage."""

from __future__ import annotations

from sqlalchemy import text

from .domain import CnbError


class ProjectBriefs:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def owner_on(self, actor, conn):
        actor.require_owner()
        principals = (
            (
                await conn.execute(
                    text("""SELECT owner_subject FROM agent_rt.cnb_assistant_profile
          WHERE tenant_id=:tenant AND agent=:agent UNION SELECT confirmed_by FROM agent_rt.cnb_workspace_owner
          WHERE tenant_id=:tenant AND agent=:agent"""),
                    self.scope,
                )
            )
            .scalars()
            .all()
        )
        if any(subject != actor.subject for subject in principals):
            raise CnbError(403, "Thông tin dự án riêng thuộc chủ workspace đã thiết lập.")

    async def verify(self, actor, refs, *, conn=None, lock=False):
        if conn is None:
            async with self.plugin.db.engine.connect() as opened:
                return await self.verify(actor, refs, conn=opened, lock=lock)
        await self.owner_on(actor, conn)
        expected = {}
        for ref in refs:
            if ref["project_id"] in expected and expected[ref["project_id"]] != ref["revision"]:
                raise CnbError(409, "Các lượt trao đổi dùng phiên bản dự án khác nhau. Hãy hỏi lại.")
            expected[ref["project_id"]] = ref["revision"]
        if len(expected) > 128:
            raise CnbError(
                409, "Cuộc trao đổi có quá nhiều dự án. Hãy bắt đầu câu hỏi riêng cho các dự án cần xem."
            )
        if not expected:
            return
        rows = (
            (
                await conn.execute(
                    text(
                        """SELECT id,revision FROM agent_rt.cnb_project
          WHERE tenant_id=:tenant AND agent=:agent AND id=ANY(CAST(:ids AS text[])) AND status='active'
          ORDER BY id"""
                        + (" FOR SHARE" if lock else "")
                    ),
                    {**self.scope, "ids": list(expected)},
                )
            )
            .mappings()
            .all()
        )
        if {r["id"]: r["revision"] for r in rows} != expected:
            raise CnbError(409, "Phạm vi dự án đã thay đổi. Hãy hỏi lại để dùng thông tin hiện tại.")

    async def compare(self, actor, project_ids):
        actor.require_owner()
        if (
            not 1 <= len(project_ids) <= 4
            or any(not isinstance(pid, str) or not 1 <= len(pid) <= 128 for pid in project_ids)
            or len(set(project_ids)) != len(project_ids)
        ):
            raise CnbError(422, "Chọn từ1 đến4 dự án khác nhau để xem tình hình hoặc so sánh.")
        async with self.plugin.db.engine.connect() as conn:
            await self.owner_on(actor, conn)
            rows = (
                (
                    await conn.execute(
                        text("""SELECT p.id,p.title,p.timezone,p.revision,now() as_of,
              (SELECT count(*) FROM agent_rt.cnb_task t WHERE (t.tenant_id,t.agent,t.project_id)=(p.tenant_id,p.agent,p.id)
                AND t.state NOT IN ('completed','canceled')) open_tasks,
              (SELECT count(*) FROM agent_rt.cnb_task t WHERE (t.tenant_id,t.agent,t.project_id)=(p.tenant_id,p.agent,p.id)
                AND t.state NOT IN ('completed','canceled') AND t.due_at<now()) overdue_unconfirmed,
              (SELECT count(*) FROM agent_rt.cnb_task t WHERE (t.tenant_id,t.agent,t.project_id)=(p.tenant_id,p.agent,p.id)
                AND t.state='reported_done') reported_done,
              (SELECT count(*) FROM agent_rt.cnb_task t WHERE (t.tenant_id,t.agent,t.project_id)=(p.tenant_id,p.agent,p.id)
                AND t.state='waiting') waiting_tasks,
              (SELECT count(*) FROM agent_rt.cnb_task t WHERE (t.tenant_id,t.agent,t.project_id)=(p.tenant_id,p.agent,p.id)
                AND t.state NOT IN ('completed','canceled') AND t.due_at IS NULL) tasks_without_due,
              (SELECT count(*) FROM agent_rt.cnb_request r WHERE (r.tenant_id,r.agent,r.project_id)=(p.tenant_id,p.agent,p.id)
                AND r.state IN ('new','assessing','deferred')) requests_to_review,
              (SELECT count(*) FROM agent_rt.cnb_commitment c WHERE (c.tenant_id,c.agent,c.project_id)=(p.tenant_id,p.agent,p.id)
                AND c.status IN ('recorded','active','missed')) open_commitments,
              (SELECT count(*) FROM agent_rt.cnb_inbox i WHERE (i.tenant_id,i.agent,i.project_id)=(p.tenant_id,p.agent,p.id)
                AND i.state='open') inbox_to_review,
              (SELECT count(*) FROM agent_rt.cnb_source s WHERE (s.tenant_id,s.agent,s.project_id)=(p.tenant_id,p.agent,p.id)) documents,
              (SELECT max(e.received_at) FROM agent_rt.cnb_event e WHERE (e.tenant_id,e.agent,e.project_id)=(p.tenant_id,p.agent,p.id)) last_received_at
              FROM agent_rt.cnb_project p WHERE p.tenant_id=:tenant AND p.agent=:agent
              AND p.id=ANY(CAST(:ids AS text[])) AND p.status='active'"""),
                        {**self.scope, "ids": list(project_ids)},
                    )
                )
                .mappings()
                .all()
            )
        by_id = {r["id"]: dict(r) for r in rows}
        if len(by_id) != len(project_ids):
            raise CnbError(404, "Có dự án không còn hoạt động hoặc nằm ngoài workspace này.")
        return {
            "projects": [by_id[pid] for pid in project_ids],
            "project_refs": [{"project_id": pid, "revision": by_id[pid]["revision"]} for pid in project_ids],
            "basis": "Số liệu tại thời điểm hiển thị, cùng tiêu chí cho từng dự án; không phải tỷ lệ hoàn thành hay hoạt động phát sinh trong tuần. Việc đã báo xong vẫn chờ bạn xác nhận. Chưa có dữ liệu không có nghĩa là dự án không hoạt động. Lần nhận tin gần nhất không chứng minh đã thu đủ lịch sử Zalo.",
            "external_messages_sent": 0,
        }
