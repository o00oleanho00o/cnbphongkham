"""Recheck the original owner DM for every derived schedule/run/report access."""

import hashlib
from datetime import timedelta

from sqlalchemy import text

from .domain import CnbError
from .owner_access import OwnerAccess


async def check_origin(plugin, conn, actor, schedule, at, *, lock=False):
    if not schedule.get("origin_event_id"):
        return None
    if not getattr(plugin.ctx, "config", {}).get("owner_dm_enabled", False):
        raise CnbError(409, "Chat riêng của chủ đang tắt; lịch từ tin riêng đã dừng.")
    scope = {"tenant": plugin.tenant, "agent": plugin.agent}
    event = (
        (
            await conn.execute(
                text(
                    "SELECT conversation_id,sender_id,received_at,body FROM agent_rt.cnb_event WHERE tenant_id=:tenant AND agent=:agent AND id=:id"
                    + (" FOR SHARE" if lock else "")
                ),
                {**scope, "id": schedule["origin_event_id"]},
            )
        )
        .mappings()
        .first()
    )
    policy = (
        await OwnerAccess(plugin).active(event["conversation_id"], event["sender_id"], conn=conn, lock=lock)
        if event
        else None
    )
    if (
        not policy
        or policy["owner_subject"] != actor.subject
        or policy["revision"] != schedule["origin_access_revision"]
        or policy["expires_at"] <= at
        or not event["body"]
        or hashlib.sha256(event["body"].encode()).hexdigest() != schedule["origin_content_hash"]
    ):
        raise CnbError(409, "Tin gốc hoặc quyền chat riêng của lịch đã đổi/hết hạn. Tạo yêu cầu mới.")
    retain = min(
        schedule["origin_retain_until"], event["received_at"] + timedelta(days=policy["retention_days"])
    )
    if retain <= at:
        raise CnbError(410, "Tin tạo lịch đã hết thời hạn lưu. Tạo lịch mới trên Web nếu cần tiếp tục.")
    return {"policy": policy, "retain_until": retain}


async def check_run_origin(plugin, conn, actor, run_id, at, *, lock=False):
    rows = (
        (
            await conn.execute(
                text("""SELECT s.* FROM agent_rt.cnb_digest_schedule s JOIN agent_rt.cnb_digest_run d
            ON (s.tenant_id,s.agent,s.id)=(d.tenant_id,d.agent,d.schedule_id)
            WHERE d.tenant_id=:tenant AND d.agent=:agent AND d.id=:id AND s.owner_subject=:owner"""),
                {"tenant": plugin.tenant, "agent": plugin.agent, "id": run_id, "owner": actor.subject},
            )
        )
        .mappings()
        .first()
    )
    if not rows:
        raise CnbError(404, "Không tìm thấy nguồn lịch báo cáo riêng.")
    return await check_origin(plugin, conn, actor, rows, at, lock=lock)
