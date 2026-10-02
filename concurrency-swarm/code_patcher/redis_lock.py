import libcst as cst

def generate_lock_code(resource_name: str) -> str:
    return f'''
    lock_name = "{resource_name}"
    lock = redis_client.lock(lock_name, timeout=10)
    acquired = await lock.acquire(blocking=True)
    if not acquired:
        raise Exception("Could not acquire lock")
    try:
        # User code
        pass
    finally:
        await lock.release()
    '''

class RedisLockInjector(cst.CSTTransformer):
    def leave_FunctionDef(self, original_node: cst.FunctionDef, updated_node: cst.FunctionDef) -> cst.CSTNode:
        # In a real scenario, this would wrap the body in a try/finally with the lock
        return updated_node
