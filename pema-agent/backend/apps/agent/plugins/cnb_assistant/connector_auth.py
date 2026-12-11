"""Narrow standalone owner -> connector admin adapter; no Clinic issuer or credentials."""

from __future__ import annotations

import asyncio
import base64
import secrets
import time
from typing import TYPE_CHECKING, Any

import httpx
import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from fastapi import APIRouter

from .domain import ActorContext, CnbError

if TYPE_CHECKING:
    from agent_app.plugins import PluginContext

ISSUER = "cnb-assistant"
AUDIENCE = "cnb-zalo-admin"
KEY_RECORD = "connector-admin-signing-key"
KEY_ID = "cnb-owner-admin-v1"


class ConnectorAdmin:
    def __init__(self, ctx: PluginContext) -> None:
        self.ctx = ctx
        self.lock = asyncio.Lock()

    async def key(self) -> Ed25519PrivateKey:
        async with self.lock:
            sealed = await self.ctx.storage.get(KEY_RECORD)
            if sealed is None:
                key = Ed25519PrivateKey.generate()
                encoded = key.private_bytes(
                    serialization.Encoding.PEM,
                    serialization.PrivateFormat.PKCS8,
                    serialization.NoEncryption(),
                ).decode()
                await self.ctx.storage.put(KEY_RECORD, self.ctx.encrypt(encoded))
                return key
            loaded = serialization.load_pem_private_key(self.ctx.decrypt(str(sealed)).encode(), password=None)
            if not isinstance(loaded, Ed25519PrivateKey):
                raise CnbError(503, "Connector signing key is unavailable.")
            return loaded

    async def jwks(self) -> dict[str, Any]:
        public = (
            (await self.key())
            .public_key()
            .public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        )
        return {
            "keys": [
                {
                    "kty": "OKP",
                    "crv": "Ed25519",
                    "alg": "EdDSA",
                    "use": "sig",
                    "kid": KEY_ID,
                    "x": base64.urlsafe_b64encode(public).rstrip(b"=").decode(),
                }
            ]
        }

    async def token(self, actor: ActorContext) -> str:
        actor.require_owner()
        now = int(time.time())
        return jwt.encode(
            {
                "iss": ISSUER,
                "aud": AUDIENCE,
                "sub": actor.subject,
                "scope": "admin",
                "iat": now,
                "exp": now + 60,
                "jti": secrets.token_hex(16),
            },
            await self.key(),
            algorithm="EdDSA",
            headers={"kid": KEY_ID},
        )

    async def call(
        self, actor: ActorContext, method: str, path: str, body: dict[str, Any] | None = None
    ) -> Any:
        """Only enumerated routes use this method. Client input never supplies host or credentials."""
        actor.require_owner()
        if not self.ctx.config.get("connector_admin_enabled", False):
            raise CnbError(
                409, "Connector admin đang tắt. Hoàn tất security gates trước khi bật profile connector."
            )
        token = await self.token(actor)
        try:
            async with httpx.AsyncClient(timeout=15, trust_env=False, follow_redirects=False) as client:
                response = await client.request(
                    method,
                    "http://zalo:8089/v1/plugins/zalo" + path,
                    headers={"Authorization": "Bearer " + token},
                    json=body,
                )
        except httpx.HTTPError as err:
            raise CnbError(503, "Zalo connector chưa sẵn sàng; không thực hiện được thao tác.") from err
        if response.status_code >= 300:
            raise CnbError(
                response.status_code,
                "Zalo connector từ chối thao tác. Kiểm tra trạng thái hoặc đăng nhập lại.",
            )
        return response.json() if response.content else {"ok": True}


def public_routes(admin: ConnectorAdmin) -> APIRouter:
    router = APIRouter()

    @router.get("/jwks")
    async def jwks():
        return await admin.jwks()

    return router
