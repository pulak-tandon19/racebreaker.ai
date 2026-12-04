from __future__ import annotations
import os
from decimal import Decimal
from typing import Any, Dict
import asyncpg
import redis.asyncio as aioredis
from dotenv import load_dotenv
from fastmcp import FastMCP
from target_service.app.config import settings

load_dotenv()
from forensic_auditor.invariants import (
    check_ledger_invariant,
    check_cache_consistency,
    check_voucher_uniqueness,
    check_inventory_invariant,
    full_audit,
)
from forensic_auditor.models import InvariantResult, AuditReport

audit_mcp = FastMCP(
    name="ForensicAuditor",
    instructions="Tools to audit PostgreSQL and Redis states directly and assert mathematical invariants.",
)


async def _get_pg_pool() -> asyncpg.Pool:
    dsn = os.getenv("DATABASE_URL") or settings.DATABASE_URL
    try:
        return await asyncpg.create_pool(dsn, min_size=1, max_size=5, timeout=10.0)
    except Exception as e:
        raise RuntimeError(
            f"PostgreSQL is unreachable or misconfigured ({dsn}): {e}. "
            "Ensure PostgreSQL is running, credentials are valid, and k8s/infra/init.sql has been applied."
        ) from e


async def _get_redis() -> aioredis.Redis:
    url = os.getenv("REDIS_URL") or settings.REDIS_URL
    try:
        r = aioredis.from_url(url, socket_connect_timeout=3.0)
        await r.ping()
        return r
    except Exception as e:
        raise RuntimeError(
            f"Redis is unreachable ({url}): {e}. "
            "Ensure Redis is running on port 6379 (or update REDIS_URL in .env)."
        ) from e


@audit_mcp.tool()
async def inspect_baseline_state(
    user_id: str = "user-001",
    item_id: str = "flash-sale-item-001",
    voucher_code: str = "WELCOME50",
) -> Dict[str, Any]:
    """Query live PostgreSQL and Redis state before running a burst experiment."""
    pool = await _get_pg_pool()
    redis_client = await _get_redis()
    try:
        async with pool.acquire() as conn:
            wallet_row = await conn.fetchrow("SELECT balance FROM wallets WHERE user_id = $1", user_id)
            if not wallet_row:
                raise RuntimeError(
                    f"User '{user_id}' not found in 'wallets' table. Run k8s/infra/init.sql to seed test data."
                )
            inv_row = await conn.fetchrow("SELECT quantity FROM inventory WHERE item_id = $1", item_id)
            voucher_row = await conn.fetchrow(
                "SELECT value, redeemed FROM vouchers WHERE code = $1", voucher_code
            )
            ledger_count = await conn.fetchval(
                "SELECT COUNT(*) FROM ledger WHERE user_id = $1", user_id
            )
            res_count = await conn.fetchval(
                "SELECT COUNT(*) FROM reservations WHERE item_id = $1", item_id
            )
            redemp_count = await conn.fetchval(
                "SELECT COUNT(*) FROM redemptions WHERE code = $1", voucher_code
            )

        cached_bal = await redis_client.get(f"balance:{user_id}")
        return {
            "user_id": user_id,
            "initial_balance": float(wallet_row["balance"]),
            "ledger_entries": int(ledger_count or 0),
            "item_id": item_id,
            "initial_quantity": int(inv_row["quantity"]) if inv_row else 0,
            "reservation_entries": int(res_count or 0),
            "voucher_code": voucher_code,
            "voucher_redeemed": bool(voucher_row["redeemed"]) if voucher_row else False,
            "voucher_value": float(voucher_row["value"]) if voucher_row else 0.0,
            "redemption_entries": int(redemp_count or 0),
            "redis_cached_balance": cached_bal.decode("utf-8") if isinstance(cached_bal, bytes) else cached_bal,
        }
    finally:
        await pool.close()
        await redis_client.aclose()


@audit_mcp.tool()
async def reset_baseline_state(
    user_id: str = "user-001",
    initial_balance: float = 1000.0,
    item_id: str = "flash-sale-item-001",
    initial_quantity: int = 10,
    voucher_code: str = "WELCOME50",
) -> Dict[str, Any]:
    """Reset PostgreSQL seed rows and clear Redis test keys for a clean experiment."""
    pool = await _get_pg_pool()
    redis_client = await _get_redis()
    try:
        async with pool.acquire() as conn:
            async with conn.transaction():
                await conn.execute(
                    """
                    INSERT INTO wallets (user_id, balance) VALUES ($1, $2)
                    ON CONFLICT (user_id) DO UPDATE SET balance = EXCLUDED.balance, updated_at = now()
                    """,
                    user_id,
                    Decimal(f"{initial_balance:.2f}"),
                )
                await conn.execute("DELETE FROM ledger WHERE user_id = $1", user_id)

                await conn.execute(
                    """
                    INSERT INTO inventory (item_id, quantity, price) VALUES ($1, $2, 99.99)
                    ON CONFLICT (item_id) DO UPDATE SET quantity = EXCLUDED.quantity, updated_at = now()
                    """,
                    item_id,
                    initial_quantity,
                )
                await conn.execute("DELETE FROM reservations WHERE item_id = $1", item_id)

                await conn.execute(
                    "UPDATE vouchers SET redeemed = false, redeemed_by = NULL, redeemed_at = NULL WHERE code = $1",
                    voucher_code,
                )
                await conn.execute("DELETE FROM redemptions WHERE code = $1", voucher_code)

        await redis_client.delete(
            f"balance:{user_id}",
            f"inventory:{item_id}",
            f"voucher:{voucher_code}",
        )
        return {
            "status": "reset",
            "user_id": user_id,
            "initial_balance": initial_balance,
            "item_id": item_id,
            "initial_quantity": initial_quantity,
            "voucher_code": voucher_code,
        }
    finally:
        await pool.close()
        await redis_client.aclose()


@audit_mcp.tool()
async def verify_ledger_invariant(
    user_id: str = "user-001",
    initial_balance: float = 1000.0,
) -> Dict[str, Any]:
    """Assert mathematical invariant: Current Balance == Initial Balance - Sum(Committed Debits) + Sum(Credits)."""
    pool = await _get_pg_pool()
    try:
        res: InvariantResult = await check_ledger_invariant(
            pool, user_id, Decimal(f"{initial_balance:.2f}")
        )
        return res.model_dump()
    finally:
        await pool.close()


@audit_mcp.tool()
async def verify_cache_consistency(
    entity_type: str = "balance",
    entity_id: str = "user-001",
) -> Dict[str, Any]:
    """Assert cache consistency invariant: Redis cache matches authoritative PostgreSQL row."""
    pool = await _get_pg_pool()
    redis_client = await _get_redis()
    try:
        res: InvariantResult = await check_cache_consistency(
            pool, redis_client, entity_type, entity_id
        )
        return res.model_dump()
    finally:
        await pool.close()
        await redis_client.aclose()


@audit_mcp.tool()
async def audit_all_invariants(
    user_id: str = "user-001",
    initial_balance: float = 1000.0,
    item_id: str = "flash-sale-item-001",
    initial_quantity: int = 10,
    voucher_code: str = "WELCOME50",
) -> Dict[str, Any]:
    """Execute complete multi-datastore mathematical invariant audit against live PostgreSQL and Redis."""
    pool = await _get_pg_pool()
    redis_client = await _get_redis()
    try:
        report: AuditReport = await full_audit(
            pool,
            redis_client,
            user_id,
            Decimal(f"{initial_balance:.2f}"),
            item_id,
            initial_quantity,
            voucher_code,
        )
        return report.model_dump()
    finally:
        await pool.close()
        await redis_client.aclose()
