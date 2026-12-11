"""CNB Assistant scoped state, owner API and opt-in durable connector ingress."""

from __future__ import annotations

from agent_app.plugins import PluginContext

from .plugin import CnbPlugin
from .routes import routes


def register(ctx: PluginContext) -> None:
    plugin = CnbPlugin(ctx)
    ctx.provide("cnb-assistant", plugin)
    ctx.register_routes(routes(plugin))
