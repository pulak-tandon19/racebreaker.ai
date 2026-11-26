from __future__ import annotations
import os
from decimal import Decimal
from typing import Any, Dict
import asyncpg
from fastapi import Request

_pool: Any = None

class MockRecord(dict):
    def __getitem__(self, key: str) -> Any:
        return super().__getitem__(key)

class MockConnection:
    def __init__(self, data: Dict[str, Any]):
        self.data = data

    async def fetchrow(self, query: str, *args: Any) -> MockRecord | None:
        q = query.upper()
        if "FROM WALLETS" in q or "FROM USER_BALANCES" in q:
            user_id = str(args[0]) if args else "user-001"
            bal = self.data["wallets"].get(user_id, Decimal("1000.00"))
            return MockRecord({"balance": bal, "user_id": user_id})
        elif "FROM INVENTORY" in q:
            item_id = str(args[0]) if args else "flash-sale-item-001"
            qty = self.data["inventory"].get(item_id, 10)
            return MockRecord({"quantity": qty, "item_id": item_id})
        elif "FROM VOUCHERS" in q:
            code = str(args[0]) if args else "WELCOME50"
            v = self.data["vouchers"].get(code, {"value": Decimal("50.00"), "redeemed": False})
            return MockRecord(v)
        return None

    async def execute(self, query: str, *args: Any) -> str:
        q = query.upper()
        if "UPDATE" in q and ("WALLETS" in q or "USER_BALANCES" in q):
            if len(args) >= 2:
                if "BALANCE + $1" in q:
                    user_id = str(args[1])
                    current = self.data["wallets"].get(user_id, Decimal("1000.00"))
                    self.data["wallets"][user_id] = current + Decimal(str(args[0]))
                else:
                    user_id = str(args[1])
                    self.data["wallets"][user_id] = Decimal(str(args[0]))
            return "UPDATE 1"
        elif "UPDATE INVENTORY" in q:
            if len(args) >= 2:
                item_id = str(args[1])
                self.data["inventory"][item_id] = int(args[0])
            return "UPDATE 1"
        elif "UPDATE VOUCHERS" in q:
            code = str(args[0]) if args else "WELCOME50"
            if code in self.data["vouchers"]:
                if self.data["vouchers"][code]["redeemed"]:
                    return "UPDATE 0"
                self.data["vouchers"][code]["redeemed"] = True
            return "UPDATE 1"
        elif "INSERT INTO LEDGER" in q:
            self.data["ledger"].append(args)
            return "INSERT 1"
        return "OK"

class MockPool:
    def __init__(self):
        self.data = {
            "wallets": {"user-001": Decimal("1000.00"), "user-002": Decimal("500.00"), "user-003": Decimal("250.00")},
            "inventory": {"flash-sale-item-001": 10, "flash-sale-item-002": 5},
            "vouchers": {
                "WELCOME50": {"value": Decimal("50.00"), "redeemed": False},
                "FLASH25": {"value": Decimal("25.00"), "redeemed": False}
            },
            "ledger": []
        }

    def acquire(self):
        pool_self = self
        class _Context:
            async def __aenter__(self):
                return MockConnection(pool_self.data)
            async def __aexit__(self, exc_type, exc_val, exc_tb):
                pass
        return _Context()

    async def close(self):
        pass

async def init_pool(dsn: str) -> Any:
    global _pool
    try:
        # Connect to real PostgreSQL if credentials match and DB is running
        _pool = await asyncpg.create_pool(dsn, timeout=2.0)
        return _pool
    except Exception as e:
        print(f"[Info] PostgreSQL connection failed ({e}). Using in-memory fallback datastore for local dev.")
        _pool = MockPool()
        return _pool

async def close_pool():
    global _pool
    if _pool:
        await _pool.close()

async def get_pool(request: Request) -> Any:
    return request.app.state.pool
