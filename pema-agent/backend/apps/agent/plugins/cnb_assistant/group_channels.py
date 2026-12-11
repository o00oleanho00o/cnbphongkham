"""Owner-approved group policies. Discovery is separate from content collection."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import text

from .connector_auth import ConnectorAdmin
from .domain import ActorContext, CnbError


class GroupChannels:
    def __init__(self, plugin):
        self.plugin = plugin
        self.scope = {"tenant": plugin.tenant, "agent": plugin.agent}

    async def configure(self, actor: ActorContext, account: str, thread: str, values: dict[str, Any]):
        actor.require_owner()
        mode = values["mode"]
        note = str(values.get("reply_note", "")).strip()
        if mode == "reply" and (
            not getattr(self.plugin.ctx, "config", {}).get("group_replies_enabled", False)
            or not values.get("confirm_sharing")
            or not note
        ):
            raise CnbError(
                422, "Để bật trả lời, cần xác nhận nội dung được phép chia sẻ cho mọi thành viên nhóm."
            )
        if any(len(line) > 800 for line in note.splitlines()):
            raise CnbError(422, "Mỗi dòng thông tin trả lời tối đa 800 ký tự. Hãy chia thành các ý ngắn.")
        if len([line for line in note.splitlines() if line.strip()]) > 40:
            raise CnbError(422, "Tối đa 40 ý trả lời được duyệt cho mỗi nhóm.")
        async with self.plugin.db.engine.begin() as conn:
            params = {
                **self.scope,
                "channel": "zalo-" + account,
                "thread": thread,
                "project": values["project_id"],
            }
            await conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtext(:channel || ':' || :thread))"), params
            )
            project = (
                (
                    await conn.execute(
                        text(
                            "SELECT status,retention_days FROM agent_rt.cnb_project WHERE tenant_id=:tenant AND agent=:agent AND id=:project FOR UPDATE"
                        ),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if not project or (
                mode != "off" and (project["status"] != "active" or project["retention_days"] is None)
            ):
                raise CnbError(422, "Chọn project đang hoạt động và có thời hạn lưu dữ liệu trước.")
            current = (
                (
                    await conn.execute(
                        text(
                            "SELECT id,project_id,revision FROM agent_rt.cnb_conversation WHERE tenant_id=:tenant AND agent=:agent AND channel=:channel AND thread_id=:thread AND is_group FOR UPDATE"
                        ),
                        params,
                    )
                )
                .mappings()
                .first()
            )
            if current and (
                current["project_id"] != values["project_id"] or current["revision"] != values.get("revision")
            ):
                raise CnbError(409, "Nhóm đã được cấu hình hoặc thuộc project khác. Tải lại trước khi sửa.")
            cid = current["id"] if current else uuid.uuid4().hex
            params.update(
                id=cid,
                title=values["title"],
                listen=mode != "off",
                respond=mode == "reply",
                note=note,
                expires=datetime.now(UTC) + timedelta(days=values["expires_days"])
                if mode == "reply"
                else None,
                by=actor.subject,
            )
            if current:
                await conn.execute(
                    text(
                        "UPDATE agent_rt.cnb_conversation SET title=:title,listen=:listen,respond=:respond,reply_note=:note,share_expires_at=:expires,revision=revision+1,approved_by=:by,approved_at=now() WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                    ),
                    params,
                )
            else:
                await conn.execute(
                    text(
                        "INSERT INTO agent_rt.cnb_conversation(tenant_id,agent,id,project_id,channel,thread_id,is_group,title,listen,respond,reply_note,share_expires_at,approved_by) VALUES(:tenant,:agent,:id,:project,:channel,:thread,true,:title,:listen,:respond,:note,:expires,:by)"
                    ),
                    params,
                )
            await self.plugin._audit(conn, actor, "group.policy." + mode, "conversation", cid)
        return {"id": cid, "revision": current["revision"] + 1 if current else 1, "mode": mode}

    async def sync(self, actor: ActorContext, account: str):
        policy = await self.plugin.connector_listen_policy(actor, account)
        await ConnectorAdmin(self.plugin.ctx).call(actor, "PATCH", "/accounts/" + account, policy)
