"""Private review of canonical inbox targets and bounded evidence; no copied truth or sends."""

from datetime import UTC, datetime, timedelta

from .domain import TRANSITIONS, CnbError
from .memory import MemoryService
from .owner_access import OwnerAccess
from .project_briefs import ProjectBriefs


class InboxReview:
    def __init__(self, plugin):
        self.plugin = plugin

    async def detail(self, actor, project_id, item_id):
        actor.require_owner()
        await ProjectBriefs(self.plugin).verify(actor, [])
        params = {"project": project_id, "id": item_id}
        rows = await self.plugin._all(
            """SELECT i.*,p.status project_status,p.retention_days FROM agent_rt.cnb_inbox i
            JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(i.tenant_id,i.agent,i.project_id)
            WHERE i.tenant_id=:tenant AND i.agent=:agent AND i.project_id=:project AND i.id=:id""",
            params,
        )
        if not rows or rows[0]["project_status"] != "active":
            raise CnbError(404, "Không tìm thấy mục cần duyệt trong dự án đang hoạt động.")
        row = rows[0]
        item = {
            k: row[k]
            for k in (
                "id",
                "project_id",
                "reason",
                "entity_type",
                "entity_id",
                "state",
                "revision",
                "created_at",
                "resolution",
            )
        }
        result = {"item": item, "entity": None, "evidence": [], "history": []}
        params["id"] = item["entity_id"]
        kind = item["entity_type"]
        queries = {
            "request": "SELECT id,title,state,revision,event_id FROM agent_rt.cnb_request",
            "fact": "SELECT id,statement title,status state,revision,source_id,line,line_end,quote FROM agent_rt.cnb_fact",
            "task": "SELECT t.id,t.title,t.state,t.revision,t.source_id,t.source_line,t.evidence_quote quote,t.command_event_id,t.request_id,p.name assignee_name FROM agent_rt.cnb_task t LEFT JOIN agent_rt.cnb_person p ON (p.tenant_id,p.agent,p.id)=(t.tenant_id,t.agent,t.assignee_id)",
        }
        if kind == "event":
            event = await self._event(actor, project_id, item["entity_id"])
            if event:
                result["entity"] = {
                    "id": item["entity_id"],
                    "type": kind,
                    "title": "Phát biểu cần chủ kiểm tra",
                    "state": "unverified",
                }
                result["evidence"] = [event]
                return result
        elif kind in queries:
            query = queries[kind]
            if kind == "task":
                query += (
                    " WHERE t.tenant_id=:tenant AND t.agent=:agent AND t.project_id=:project AND t.id=:id"
                )
            else:
                query += " WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id"
            entities = await self.plugin._all(query, params)
            if entities:
                entity = entities[0]
                evidence = []
                valid = True
                if entity.get("source_id"):
                    source = await self._source(actor, project_id, entity, row["retention_days"])
                    valid = source is not None
                    if source:
                        evidence.append(source)
                event_id = entity.get("event_id") or entity.get("command_event_id")
                if kind == "task" and entity.get("request_id"):
                    requests = await self.plugin._all(
                        "SELECT event_id FROM agent_rt.cnb_request WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND id=:id",
                        {"project": project_id, "id": entity["request_id"]},
                    )
                    if not requests:
                        valid = False
                    else:
                        event_id = requests[0]["event_id"]
                if event_id:
                    event = await self._event(actor, project_id, event_id)
                    valid = valid and event is not None
                    if event:
                        evidence.append(event)
                if valid:
                    result["entity"] = {k: entity[k] for k in ("id", "title", "state", "revision")}
                    result["entity"]["type"] = kind
                    result["evidence"] = evidence
                    if kind == "task":
                        result["entity"]["assignee_name"] = entity["assignee_name"]
                        result["entity"]["allowed_transitions"] = sorted(
                            TRANSITIONS.get(entity["state"], set())
                        )
                        result["history"] = await self.plugin._all(
                            """SELECT revision,from_state,to_state,reason,at FROM agent_rt.cnb_task_change
                            WHERE tenant_id=:tenant AND agent=:agent AND project_id=:project AND task_id=:id
                            ORDER BY revision DESC LIMIT 20""",
                            params,
                        )
                    return result
        # An inbox row can outlive its polymorphic target; never echo old derived text.
        result["item"]["resolution"] = ""
        result["unavailable"] = (
            "Đối tượng hoặc nguồn không còn khả dụng trong phạm vi và thời hạn hiện tại. Bạn có thể bỏ qua mục này có lý do."
        )
        return result

    async def _source(self, actor, project_id, entity, retention):
        try:
            source = await MemoryService(self.plugin).source(actor, project_id, entity["source_id"])
        except CnbError:
            return None
        if not retention or source["created_at"] + timedelta(days=retention) <= datetime.now(UTC):
            return None
        line = entity.get("line") or entity.get("source_line") or 1
        quote = entity.get("quote") or ""
        return {
            "kind": "source",
            "source_id": source["id"],
            "title": source["title"],
            "source_hash": source["content_hash"],
            "line_start": line,
            "line_end": entity.get("line_end") or line,
            "text": quote[:4000],
            "truncated": len(quote) > 4000,
        }

    async def _event(self, actor, project_id, event_id):
        rows = await self.plugin._all(
            """SELECT e.id,e.body,e.sender_id,e.sender_name,e.source_at,e.received_at,
            c.id conversation_id,c.thread_id,c.title,c.is_group,c.listen,p.retention_days,p.status project_status
            FROM agent_rt.cnb_event e JOIN agent_rt.cnb_conversation c
            ON (c.tenant_id,c.agent,c.id,c.project_id)=(e.tenant_id,e.agent,e.conversation_id,e.project_id)
            JOIN agent_rt.cnb_project p ON (p.tenant_id,p.agent,p.id)=(e.tenant_id,e.agent,e.project_id)
            WHERE e.tenant_id=:tenant AND e.agent=:agent AND e.project_id=:project AND e.id=:id""",
            {"project": project_id, "id": event_id},
        )
        if not rows:
            return None
        event = rows[0]
        now = datetime.now(UTC)
        if (
            not event["body"]
            or not event["listen"]
            or event["project_status"] != "active"
            or not event["retention_days"]
            or event["received_at"] + timedelta(days=event["retention_days"]) <= now
        ):
            return None
        if not event["is_group"]:
            if not getattr(self.plugin.ctx, "config", {}).get("owner_dm_enabled", False):
                return None
            policy = await OwnerAccess(self.plugin).active(event["conversation_id"], event["thread_id"])
            if (
                not policy
                or policy["owner_subject"] != actor.subject
                or event["received_at"] + timedelta(days=policy["retention_days"]) <= now
            ):
                return None
        return {
            "kind": "event",
            "id": event["id"],
            "title": event["title"] or "Hội thoại Zalo",
            "sender_name": event["sender_name"],
            "sender_uid": event["sender_id"],
            "source_at": event["source_at"],
            "received_at": event["received_at"],
            "text": event["body"][:4000],
            "truncated": len(event["body"]) > 4000,
        }
