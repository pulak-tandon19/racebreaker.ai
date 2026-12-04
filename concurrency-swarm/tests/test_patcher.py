import libcst as cst
from code_patcher.analyzer import RaceConditionVisitor
from code_patcher.transforms import ForUpdateTransformer
from code_patcher.differ import generate_diff


def test_for_update_transformer():
    original = "row = await conn.fetchrow('SELECT balance FROM wallets WHERE user_id = $1', user_id)"
    tree = cst.parse_module(original)
    transformer = ForUpdateTransformer()
    patched_tree = tree.visit(transformer)
    assert "FOR UPDATE" in patched_tree.code


def test_for_update_wraps_transaction():
    original = (
        "async def debit(pool, user_id):\n"
        "    async with pool.acquire() as conn:\n"
        "        row = await conn.fetchrow('SELECT balance FROM wallets WHERE user_id = $1', user_id)\n"
        "        await conn.execute('UPDATE wallets SET balance = $1 WHERE user_id = $2', 0, user_id)\n"
    )
    tree = cst.parse_module(original)
    patched = tree.visit(ForUpdateTransformer()).code
    assert "async with conn.transaction():" in patched
    assert "FOR UPDATE" in patched
    compile(patched, "test_tx.py", "exec")


def test_race_condition_visitor_detects_rmw():
    vulnerable = (
        "async def debit(pool, user_id):\n"
        "    async with pool.acquire() as conn:\n"
        "        row = await conn.fetchrow('SELECT balance FROM wallets WHERE user_id = $1', user_id)\n"
        "        await conn.execute('UPDATE wallets SET balance = $1 WHERE user_id = $2', 0, user_id)\n"
    )
    tree = cst.parse_module(vulnerable)
    visitor = RaceConditionVisitor("wallet.py")
    tree.visit(visitor)
    assert len(visitor.vulnerabilities) == 1


def test_generate_diff():
    orig = "line 1\nline 2"
    patch = "line 1\nline 2 modified"
    diff = generate_diff(orig, patch, "test.py")
    assert "-line 2" in diff
    assert "+line 2 modified" in diff
