import libcst as cst
from code_patcher.transforms import ForUpdateTransformer
from code_patcher.differ import generate_diff

def test_for_update_transformer():
    original = "row = await conn.fetchrow('SELECT balance FROM wallets WHERE user_id = $1', user_id)"
    tree = cst.parse_module(original)
    transformer = ForUpdateTransformer()
    patched_tree = tree.visit(transformer)
    assert "FOR UPDATE" in patched_tree.code

def test_generate_diff():
    orig = "line 1\nline 2"
    patch = "line 1\nline 2 modified"
    diff = generate_diff(orig, patch, "test.py")
    assert "-line 2" in diff
    assert "+line 2 modified" in diff
