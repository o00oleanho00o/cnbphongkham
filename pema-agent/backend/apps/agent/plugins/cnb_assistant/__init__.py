"""CNB Assistant scoped state, owner API and opt-in durable connector ingress."""

from __future__ import annotations

from agent_app.plugins import PluginContext

from .connector_auth import ConnectorAdmin, public_routes
from .group_replies import GroupReplies
from .owner_dm import OwnerDM
from .plugin import CnbPlugin
from .processing import ProcessingService
from .publications import PublicationWorker
from .reminders import ReminderWorker
from .routes import routes


def register(ctx: PluginContext) -> None:
    plugin = CnbPlugin(ctx)
    ctx.provide("cnb-assistant", plugin)
    ctx.register_routes(routes(plugin))
    ctx.register_routes(public_routes(ConnectorAdmin(ctx)), kind="hooks")
    if ctx.config.get("publications_enabled", False):
        ctx.register_job("publications", PublicationWorker(plugin).run)
    if ctx.config.get("reminders_enabled", False):
        ctx.register_job("reminders", ReminderWorker(plugin).run)
    if ctx.config.get("owner_dm_enabled", False):
        ctx.register_job("owner-dm", OwnerDM(plugin).run)
    if ctx.config.get("background_intake_enabled", False):
        ctx.register_job("intake", ProcessingService(plugin).run)
    if ctx.config.get("group_replies_enabled", False):
        ctx.register_job("group-replies", GroupReplies(plugin).run)
