"""Local operator provisioning, run by enable-zalo.ps1 in the CNB assistant container.

Uses the existing encrypted connector registry. No Web account or JWT impersonation.
Never prints a key or replaces a revoked/disabled/mismatched connector.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import sys
from datetime import UTC, datetime
from pathlib import Path

from agent_app.home import ServiceHome
from agent_app.plugins.records import PostgresPluginRecords
from agent_app.storage import AgentDatabase
from secretcipher import decrypt_with, encrypt_with
from sqlalchemy import text
from sqlalchemy.engine import make_url


async def provision(env_path: Path) -> None:
    url = os.environ["AGENT_DATABASE_URL"]
    target = make_url(url)
    if target.host != "postgres" or target.database != "cnb_assistant":
        raise ValueError("Provisioning is restricted to the dedicated CNB database")
    values = dict(
        line.split("=", 1)
        for line in env_path.read_text().splitlines()
        if "=" in line and not line.startswith("#")
    )
    db = AgentDatabase(url)
    key = ServiceHome(Path("/data")).secret_key()
    storage = PostgresPluginRecords(
        db, agent="cnb-assistant", tenant_id="default"
    ).storage("connectors")
    try:
        async with db.engine.begin() as conn:
            await conn.execute(
                text("SELECT pg_advisory_xact_lock(hashtext('cnb-zalo-provision'))")
            )
            row = await storage.get("connector:zalo")
            configured = values.get("CNB_CONNECTOR_KEY", "").strip()
            if row is not None:
                if (
                    not isinstance(row, dict)
                    or row.get("revoked_at")
                    or row.get("disabled_at")
                ):
                    raise ValueError(
                        "Existing Zalo connector is revoked/disabled; resolve it in Connectors first"
                    )
                issued = decrypt_with(key, row["key_sealed"])
                if configured and not secrets.compare_digest(configured, issued):
                    raise ValueError(
                        "Configured connector key differs from the existing registry; no key changed"
                    )
                if not values.get("CNB_ZALO_SECRET", "").strip():
                    raise ValueError(
                        "Restore the existing CNB_ZALO_SECRET before starting an existing connector"
                    )
            else:
                issued = configured or secrets.token_urlsafe(32)
            # Write private config first: if DB write fails, rerun uses the same key.
            lines = env_path.read_text().splitlines()
            updates = {
                "CNB_CONNECTOR_KEY": issued,
                "CNB_ZALO_SECRET": values.get("CNB_ZALO_SECRET", "").strip()
                or secrets.token_hex(32),
            }
            lines = [line for line in lines if line.split("=", 1)[0] not in updates]
            env_path.write_text(
                "\n".join(
                    [*lines, *(f"{name}={value}" for name, value in updates.items())]
                )
                + "\n"
            )
            if row is None:
                await storage.put(
                    "connector:zalo",
                    {
                        "key_sealed": encrypt_with(key, issued),
                        "created_at": datetime.now(UTC).isoformat(),
                        "revoked_at": None,
                    },
                )
        print(
            "CNB Zalo connector provisioned; existing keys preserved. No account was logged in."
        )
    finally:
        await db.dispose()


if __name__ == "__main__":
    try:
        asyncio.run(provision(Path(sys.argv[1])))
    except Exception as err:
        # Driver exceptions can contain connection details. Keep the operator output redacted.
        print(
            str(err)
            if isinstance(err, ValueError)
            else f"Provisioning failed ({type(err).__name__}); credentials not printed",
            file=sys.stderr,
        )
        sys.exit(1)
