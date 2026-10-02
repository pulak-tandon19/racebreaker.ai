import difflib
from typing import List, Tuple

def generate_diff(original: str, patched: str, filename: str = 'file.py') -> str:
    """Produces a unified diff between original and patched code."""
    orig_lines = original.splitlines(keepends=True)
    patched_lines = patched.splitlines(keepends=True)
    
    diff = difflib.unified_diff(
        orig_lines, 
        patched_lines, 
        fromfile=filename, 
        tofile=filename
    )
    return ''.join(diff)

def generate_side_by_side(original: str, patched: str) -> List[Tuple[str, str]]:
    """Line-by-line comparison."""
    orig_lines = original.splitlines()
    patched_lines = patched.splitlines()
    
    max_len = max(len(orig_lines), len(patched_lines))
    
    result = []
    for i in range(max_len):
        o = orig_lines[i] if i < len(orig_lines) else ""
        p = patched_lines[i] if i < len(patched_lines) else ""
        result.append((o, p))
        
    return result
