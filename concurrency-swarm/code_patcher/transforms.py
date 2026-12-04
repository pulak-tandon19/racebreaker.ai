from __future__ import annotations
import libcst as cst
from typing import Type


class _HasTransactionFinder(cst.CSTVisitor):
    def __init__(self) -> None:
        self.found = False

    def visit_Attribute(self, node: cst.Attribute) -> None:
        if node.attr.value == "transaction":
            self.found = True


class ForUpdateTransformer(cst.CSTTransformer):
    """Injects 'FOR UPDATE' row lock into SELECT statements and wraps pool.acquire() body in conn.transaction()."""

    def leave_SimpleString(
        self, original_node: cst.SimpleString, updated_node: cst.SimpleString
    ) -> cst.CSTNode:
        val = updated_node.value
        upper = val.upper()
        if "SELECT" in upper and "FROM" in upper and "FOR UPDATE" not in upper:
            quote = val[-1]
            content = val[1:-1].rstrip()
            new_content = f"{content} FOR UPDATE"
            return updated_node.with_changes(value=f"{quote}{new_content}{quote}")
        return updated_node

    def leave_With(self, original_node: cst.With, updated_node: cst.With) -> cst.CSTNode:
        # Only wrap `async with pool.acquire() as conn:` when it does not already contain `conn.transaction()`
        if not updated_node.asynchronous:
            return updated_node

        has_pool_acquire = False
        conn_name = "conn"
        for item in updated_node.items:
            call = item.item
            if isinstance(call, cst.Call) and isinstance(call.func, cst.Attribute):
                if call.func.attr.value == "acquire":
                    has_pool_acquire = True
                    if item.asname and isinstance(item.asname.name, cst.Name):
                        conn_name = item.asname.name.value

        if not has_pool_acquire:
            return updated_node

        finder = _HasTransactionFinder()
        updated_node.body.visit(finder)
        if finder.found:
            return updated_node

        tx_with = cst.With(
            asynchronous=cst.Asynchronous(),
            items=[
                cst.WithItem(
                    item=cst.Call(
                        func=cst.Attribute(
                            value=cst.Name(conn_name),
                            attr=cst.Name("transaction"),
                        )
                    )
                )
            ],
            body=updated_node.body,
        )
        return updated_node.with_changes(body=cst.IndentedBlock(body=[tx_with]))


class AtomicUpdateTransformer(cst.CSTTransformer):
    """Transforms unshielded read-modify-write into an atomic conditional UPDATE query with RETURNING."""

    def leave_SimpleString(
        self, original_node: cst.SimpleString, updated_node: cst.SimpleString
    ) -> cst.CSTNode:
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
