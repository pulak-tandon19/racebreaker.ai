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
        self.vulnerabilities = []
        self.current_function = None

    def visit_FunctionDef(self, node: cst.FunctionDef):
        self.current_function = node.name.value
        
    def visit_SimpleString(self, node: cst.SimpleString):
        val = node.value.upper()
        if 'SELECT' in val and 'UPDATE' in val and 'FOR UPDATE' not in val:
            self.vulnerabilities.append(Vulnerability(
                type="missing_for_update",
                file=self.filename,
                line=0,  # Would need PositionProvider for real lines
                description=f"SELECT+UPDATE without FOR UPDATE in {self.current_function}",
                severity="high"
            ))

    def visit_Await(self, node: cst.Await):
        # Extremely simplified AST check for sequential awaits
        pass

def analyze_file(path: str) -> List[Vulnerability]:
    with open(path, 'r', encoding='utf-8') as f:
        source = f.read()
    
    tree = cst.parse_module(source)
    visitor = RaceConditionVisitor(path)
    tree.visit(visitor)
    
    return visitor.vulnerabilities
