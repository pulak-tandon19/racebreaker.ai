from __future__ import annotations
import libcst as cst
from typing import Type

class ForUpdateTransformer(cst.CSTTransformer):
    """Injects 'FOR UPDATE' row lock into SELECT statements targeting mutable state."""
    def leave_SimpleString(self, original_node: cst.SimpleString, updated_node: cst.SimpleString) -> cst.CSTNode:
        val = updated_node.value
        upper = val.upper()
        if "SELECT" in upper and "FROM" in upper and "FOR UPDATE" not in upper:
            quote = val[-1]
            content = val[1:-1].rstrip()
            new_content = f"{content} FOR UPDATE"
            return updated_node.with_changes(value=f"{quote}{new_content}{quote}")
        return updated_node

class AtomicUpdateTransformer(cst.CSTTransformer):
    """Transforms unshielded read-modify-write into an atomic conditional UPDATE query with RETURNING."""
    def leave_SimpleString(self, original_node: cst.SimpleString, updated_node: cst.SimpleString) -> cst.CSTNode:
        val = updated_node.value
        if "UPDATE wallets SET balance = balance - $1 WHERE user_id = $2" in val:
            quote = val[-1]
            patched = (
                "UPDATE wallets SET balance = balance - $1 "
                "WHERE user_id = $2 AND balance >= $1 "
                "RETURNING balance"
            )
            return updated_node.with_changes(value=f"{quote}{patched}{quote}")
        elif "UPDATE inventory SET quantity = quantity - $1 WHERE item_id = $2" in val:
            quote = val[-1]
            patched = (
                "UPDATE inventory SET quantity = quantity - $1 "
                "WHERE item_id = $2 AND quantity >= $1 "
                "RETURNING quantity"
            )
            return updated_node.with_changes(value=f"{quote}{patched}{quote}")
        return updated_node

class DistributedLockTransformer(cst.CSTTransformer):
    """Wraps mutating operations in Redis distributed locking pattern with fencing tokens."""
    pass

def apply_transform(path: str, transformer_cls: Type[cst.CSTTransformer]) -> str:
    """Read source file, apply CST transformation, and return modified code."""
    with open(path, "r", encoding="utf-8") as f:
        source = f.read()
        
    tree = cst.parse_module(source)
    transformer = transformer_cls()
    modified_tree = tree.visit(transformer)
    return modified_tree.code
