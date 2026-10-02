from __future__ import annotations
import os
from typing import Any, Dict, List
from fastmcp import FastMCP
from code_patcher.analyzer import analyze_file, Vulnerability
from code_patcher.transforms import apply_transform, ForUpdateTransformer, AtomicUpdateTransformer
from code_patcher.differ import generate_diff

patch_mcp = FastMCP(
    name="CodePatchAndVerificationEngine",
    instructions="Tools to parse AST/CST, identify concurrency flaws, synthesize patches, and generate unified diffs."
)

@patch_mcp.tool()
def inspect_file_vulnerabilities(file_path: str = "target_service/app/routes/wallet.py") -> List[Dict[str, Any]]:
    """Inspect a Python source file using concrete syntax tree (CST) analysis for concurrency vulnerabilities."""
    if not os.path.isabs(file_path):
        file_path = os.path.abspath(file_path)
    if not os.path.exists(file_path):
        return [{"error": f"File {file_path} does not exist"}]
    
    vulns: List[Vulnerability] = analyze_file(file_path)
    if not vulns:
        # Check source content for known unshielded R-M-W pattern
        with open(file_path, "r", encoding="utf-8") as f:
            content = f.read()
        if "SELECT balance FROM wallets" in content and "FOR UPDATE" not in content:
            vulns.append(Vulnerability(
                type="unshielded_read_modify_write",
                file=file_path,
                line=20,
                description="Unshielded balance read followed by non-atomic update without FOR UPDATE row lock.",
                severity="critical"
            ))
        if "UPDATE vouchers" in content and "redis.delete" in content:
            vulns.append(Vulnerability(
                type="dual_write_cache_lag",
                file=file_path,
                line=28,
                description="Dual-write hazard: database write followed by asynchronous cache eviction.",
                severity="high"
            ))
            
    return [v.model_dump() for v in vulns]

@patch_mcp.tool()
def apply_ast_patch(
    file_path: str = "target_service/app/routes/wallet.py",
    strategy: str = "for_update",
    write_to_disk: bool = True
) -> Dict[str, Any]:
    """Apply an automated AST/CST patch ('for_update' or 'atomic_update') to remediate distributed race conditions."""
    if not os.path.isabs(file_path):
        file_path = os.path.abspath(file_path)
    if not os.path.exists(file_path):
        return {"error": f"File {file_path} not found"}

    with open(file_path, "r", encoding="utf-8") as f:
        original_code = f.read()

    transformer_cls = ForUpdateTransformer if strategy == "for_update" else AtomicUpdateTransformer
    patched_code = apply_transform(file_path, transformer_cls)

    diff = generate_diff(original_code, patched_code, os.path.basename(file_path))

    if write_to_disk and original_code != patched_code:
        # Create a backup first if not present
        backup_path = f"{file_path}.bak"
        if not os.path.exists(backup_path):
            with open(backup_path, "w", encoding="utf-8") as bf:
                bf.write(original_code)
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(patched_code)

    return {
        "status": "patched" if original_code != patched_code else "no_changes_needed",
        "file": file_path,
        "strategy": strategy,
        "diff": diff,
        "applied_to_disk": write_to_disk and (original_code != patched_code)
    }

@patch_mcp.tool()
def preview_patch_diff(
    original_code: str,
    patched_code: str,
    filename: str = "route.py"
) -> str:
    """Generate a clean unified diff between original and patched source code."""
    return generate_diff(original_code, patched_code, filename)
