# ported from: src/config/account-store.ts
"""The Zalo accounts, kept in the store: ``account:<id>`` holds the settings, ``secret:<id>``
the sealed credential (bot token, personal login cookie or OA keys), so listing accounts never reads a secret.

The secret is sealed with the service's key (``seal.Seal``) and opened through one path only
(``secret``), easy to audit; the account settings that go out through the admin routes carry
``has_credentials`` at most.
"""

from __future__ import annotations

import logging
from collections.abc import Callable
from typing import Final

from pydantic import ValidationError

from .store import Store

from .models import (
    AccountConfig,
    AccountCreate,
    AccountUpdate,
    Allowlist,
    AllowlistMode,
    ChannelKind,
    GroupAllowlist,
)

ACCOUNT: Final = "account:"
SECRET: Final = "secret:"  # noqa: S105 - a key prefix, not a secret
STATE: Final = "state:"

logger = logging.getLogger(__name__)


class AccountExistsError(ValueError):
    pass


class AccountStore:
    def __init__(
        self,
        storage: Store,
        *,
        encrypt: Callable[[str], str],
        decrypt: Callable[[str], str],
        strict_admission: bool = False,
    ) -> None:
        self._storage = storage
        self._encrypt = encrypt
        self._decrypt = decrypt
        self._strict_admission = strict_admission

    async def list(self) -> list[AccountConfig]:
        return [self._account(value) for _, value in await self._storage.list(ACCOUNT)]

    async def get(self, account_id: str) -> AccountConfig | None:
        value = await self._storage.get(ACCOUNT + account_id)
        return None if value is None else self._account(value)

    def _account(self, value: object) -> AccountConfig:
        account = AccountConfig.model_validate(value)
        if self._strict_admission:
            account = account.model_copy(update={"strict_admission": True})
        return account

    async def create(self, body: AccountCreate) -> AccountConfig:
        if await self.get(body.id) is not None:
            raise AccountExistsError(f"account {body.id} already exists")
        # Tài khoản bot mặc định ĐÓNG danh sách cho phép: ai có link cũng nhắn được bot, mở sẵn là mời người
        # lạ đốt token và thử prompt injection. Nick cá nhân thì phải là bạn bè mới nhắn được.
        allowlist = (
            Allowlist(mode=AllowlistMode.LIST)
            if self._strict_admission or body.channel is ChannelKind.ZALO_BOT
            else Allowlist()
        )
        # The groups are closed the same way: a bot added to a group does not start answering its members.
        group_allowlist = GroupAllowlist(mode=allowlist.mode)
        account = AccountConfig(
            id=body.id,
            label=body.label,
            channel=body.channel,
            allowlist=allowlist,
            group_allowlist=group_allowlist,
            strict_admission=self._strict_admission,
            respond_to_groups=not self._strict_admission,
            typing_indicator_enabled=not self._strict_admission,
        )
        await self._save(account)
        return account

    async def update(self, account_id: str, patch: AccountUpdate) -> AccountConfig | None:
        """``ValueError`` when the result is not a valid account."""
        current = await self.get(account_id)
        if current is None:
            return None
        changes = patch.model_dump(exclude_unset=True, exclude_none=True)
        try:
            merged = AccountConfig.model_validate(current.model_dump() | changes)
        except ValidationError as err:
            raise ValueError(str(err)) from err
        await self._save(merged)
        return merged

    async def delete(self, account_id: str) -> bool:
        """The account and its credential; what it said and heard stays in the agent's sessions."""
        await self._storage.delete(SECRET + account_id)
        await self._storage.delete(STATE + account_id)
        return await self._storage.delete(ACCOUNT + account_id)

    async def state(self, account_id: str) -> str | None:
        """Why a personal account cannot run until a new QR scan (``logged_out``, ``session_dead``,
        ``blocked``)."""
        value = await self._storage.get(STATE + account_id)
        return value if isinstance(value, str) else None

    async def set_state(self, account_id: str, state: str | None) -> None:
        if state is None:
            await self._storage.delete(STATE + account_id)
        else:
            await self._storage.put(STATE + account_id, state)

    async def has_secret(self, account_id: str) -> bool:
        return await self._storage.get(SECRET + account_id) is not None

    async def set_secret(self, account_id: str, secret: str | None) -> None:
        """Seals and stores the credential; None or blank removes it."""
        if secret is None or not secret.strip():
            await self._storage.delete(SECRET + account_id)
            return
        await self._storage.put(SECRET + account_id, self._encrypt(secret.strip()))

    async def secret(self, account_id: str) -> str | None:
        """The credential in clear, or None when none is stored or it no longer opens (the service key
        changed: logged, so the operator looks in the right place)."""
        sealed = await self._storage.get(SECRET + account_id)
        if not isinstance(sealed, str):
            return None
        try:
            return self._decrypt(sealed)
        except ValueError:
            logger.error(
                "the stored credential of account %s does not open; was the key changed?", account_id
            )
            return None

    async def _save(self, account: AccountConfig) -> None:
        await self._storage.put(ACCOUNT + account.id, account.model_dump(mode="json"))
