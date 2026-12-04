from decimal import Decimal
from typing import Optional, List, Dict, Any
import json


async def get_cached_value(redis: Any, key: str) -> Optional[str]:
    val = await redis.get(key)
    if val is None:
        return None
    return val.decode("utf-8") if isinstance(val, bytes) else str(val)


async def get_cached_balance(redis: Any, user_id: str) -> Optional[Decimal]:
    val = await get_cached_value(redis, f"balance:{user_id}")
    return Decimal(val) if val else None


async def get_cached_inventory(redis: Any, item_id: str) -> Optional[int]:
    val = await get_cached_value(redis, f"inventory:{item_id}")
    return int(val) if val else None


async def get_cached_voucher(redis: Any, code: str) -> Optional[Dict[str, Any]]:
    val = await get_cached_value(redis, f"voucher:{code}")
    return json.loads(val) if val else None


async def scan_keys(redis: Any, pattern: str) -> List[str]:
    cursor = b"0"
    keys = []
    while cursor:
        cursor, k = await redis.scan(cursor, match=pattern)
        keys.extend([x.decode("utf-8") if isinstance(x, bytes) else str(x) for x in k])
        if cursor in (b"0", 0, "0"):
            break
    return keys
