from decimal import Decimal
from typing import List, Dict, Any


async def get_wallet_balance(pool: Any, user_id: str) -> Decimal:
    async with pool.acquire() as conn:
        val = await conn.fetchval("SELECT balance FROM wallets WHERE user_id = $1", user_id)
        return Decimal(str(val)) if val is not None else Decimal("0")


async def get_total_debits(pool: Any, user_id: str) -> Decimal:
    async with pool.acquire() as conn:
        val = await conn.fetchval(
            "SELECT SUM(amount) FROM ledger WHERE user_id = $1 AND type = 'debit'",
            user_id,
        )
        return Decimal(str(val)) if val is not None else Decimal("0")


async def get_total_credits(pool: Any, user_id: str) -> Decimal:
    async with pool.acquire() as conn:
        val = await conn.fetchval(
            "SELECT SUM(amount) FROM ledger WHERE user_id = $1 AND type IN ('credit', 'redeem')",
            user_id,
        )
        return Decimal(str(val)) if val is not None else Decimal("0")


async def get_ledger_entries(pool: Any, user_id: str) -> List[Dict[str, Any]]:
    async with pool.acquire() as conn:
        records = await conn.fetch(
            "SELECT * FROM ledger WHERE user_id = $1 ORDER BY created_at",
            user_id,
        )
        return [dict(r) for r in records]


async def get_voucher_redemption_count(pool: Any, code: str) -> int:
    async with pool.acquire() as conn:
        val = await conn.fetchval("SELECT COUNT(*) FROM redemptions WHERE code = $1", code)
        return int(val or 0)


async def get_inventory_quantity(pool: Any, item_id: str) -> int:
    async with pool.acquire() as conn:
        val = await conn.fetchval("SELECT quantity FROM inventory WHERE item_id = $1", item_id)
        return int(val or 0)


async def get_total_reserved(pool: Any, item_id: str) -> int:
    async with pool.acquire() as conn:
        val = await conn.fetchval(
            "SELECT COALESCE(SUM(quantity), 0) FROM reservations WHERE item_id = $1",
            item_id,
        )
        return int(val or 0)
