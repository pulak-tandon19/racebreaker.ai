import libcst as cst
from pydantic import BaseModel
from typing import List


class Vulnerability(BaseModel):
    type: str
    file: str
    line: int
    description: str
    severity: str


class RaceConditionVisitor(cst.CSTVisitor):
    def __init__(self, filename: str):
        super().__init__()
        self.filename = filename
        self.vulnerabilities: List[Vulnerability] = []
        self.current_function: str | None = None
        self._has_select = False
        self._has_update = False
        self._has_for_update = False
        self._has_transaction = False

    def visit_FunctionDef(self, node: cst.FunctionDef):
        self.current_function = node.name.value
        self._has_select = False
        self._has_update = False
        self._has_for_update = False
        self._has_transaction = False

    def leave_FunctionDef(self, node: cst.FunctionDef):
        if self._has_select and self._has_update and (not self._has_for_update or not self._has_transaction):
            self.vulnerabilities.append(
                Vulnerability(
                    type="unshielded_read_modify_write",
                    file=self.filename,
                    line=0,
                    description=(
                        f"Function '{self.current_function}' performs SELECT + UPDATE without "
                        "transaction-scoped 'SELECT ... FOR UPDATE' row locking."
                    ),
                    severity="critical",
                )
            )
        self.current_function = None

    def visit_SimpleString(self, node: cst.SimpleString):
        val = node.value.upper()
        if "SELECT" in val and "FROM" in val:
            self._has_select = True
            if "FOR UPDATE" in val:
                self._has_for_update = True
        if "UPDATE" in val and "SET" in val:
            self._has_update = True

    def visit_Attribute(self, node: cst.Attribute):
        if node.attr.value == "transaction":
            self._has_transaction = True


def analyze_file(path: str) -> List[Vulnerability]:
    with open(path, "r", encoding="utf-8") as f:
        source = f.read()

    tree = cst.parse_module(source)
    visitor = RaceConditionVisitor(path)
    tree.visit(visitor)

    return visitor.vulnerabilities
