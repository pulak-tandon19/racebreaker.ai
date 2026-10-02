from __future__ import annotations
import json
import os
from typing import Any, Dict, List
from fastmcp import FastMCP
from burst_engine.models import BurstRecipe

schema_mcp = FastMCP(
    name="SchemaAnalyzer",
    instructions="Tools to ingest and analyze OpenAPI specs, DB contracts, and generate burst recipes."
)

@schema_mcp.tool()
def parse_openapi_spec(spec_path: str = "target_service/openapi.json") -> Dict[str, Any]:
    """Parse an OpenAPI specification file and list all available paths and schemas."""
    if not os.path.isabs(spec_path):
        spec_path = os.path.abspath(spec_path)
    
    if not os.path.exists(spec_path):
        # Fallback to generating spec from target_service app if file doesn't exist
        try:
            from target_service.app.main import app
            spec = app.openapi()
            os.makedirs(os.path.dirname(spec_path), exist_ok=True)
            with open(spec_path, "w") as f:
                json.dump(spec, f, indent=2)
            return spec
        except Exception as e:
            return {"error": f"OpenAPI file not found and could not generate: {e}"}

    with open(spec_path, "r", encoding="utf-8") as f:
        return json.load(f)

@schema_mcp.tool()
def identify_mutation_endpoints(spec_path: str = "target_service/openapi.json") -> List[Dict[str, Any]]:
    """Identify state-mutating HTTP endpoints (POST, PUT, PATCH, DELETE) that mutate shared state."""
    spec = parse_openapi_spec(spec_path)
    if "error" in spec:
        return []
    
    mutations = []
    paths = spec.get("paths", {})
    for path, methods in paths.items():
        for method, details in methods.items():
            if method.lower() in ["post", "put", "patch", "delete"]:
                mutations.append({
                    "path": path,
                    "method": method.upper(),
                    "summary": details.get("summary", ""),
                    "description": details.get("description", ""),
                    "operation_id": details.get("operationId", ""),
                    "parameters": details.get("parameters", []),
                    "request_body": details.get("requestBody", {}),
                    "potential_resource": path.strip("/").split("/")[0] if path.strip("/") else "unknown"
                })
    return mutations

@schema_mcp.tool()
def inspect_database_schema(sql_path: str = "k8s/infra/init.sql") -> Dict[str, Any]:
    """Parse table definitions and constraints from SQL initialization scripts."""
    if not os.path.isabs(sql_path):
        sql_path = os.path.abspath(sql_path)
        
    if not os.path.exists(sql_path):
        return {"error": f"SQL file not found at {sql_path}"}
        
    tables = {}
    with open(sql_path, "r", encoding="utf-8") as f:
        sql = f.read()

    lines = sql.splitlines()
    current_table = None
    for line in lines:
        stripped = line.strip()
        if stripped.upper().startswith("CREATE TABLE"):
            parts = stripped.split()
            # CREATE TABLE [IF NOT EXISTS] tablename (
            if "EXISTS" in parts:
                idx = parts.index("EXISTS") + 1
            else:
                idx = 2
            if idx < len(parts):
                current_table = parts[idx].strip("(").strip()
                tables[current_table] = []
        elif current_table and stripped.startswith(");"):
            current_table = None
        elif current_table and stripped and not stripped.startswith("--"):
            tables[current_table].append(stripped.rstrip(","))
            
    return {"tables": tables, "source_file": sql_path}

@schema_mcp.tool()
def formulate_burst_recipe(
    endpoint: str,
    method: str = "POST",
    concurrency: int = 10,
    target_entity_id: str = "user-001",
    payload_override: Dict[str, Any] | None = None
) -> Dict[str, Any]:
    """Formulate a structured Burst Recipe targeting a specific concurrent vulnerability."""
    if payload_override:
        payload = payload_override
    elif endpoint == "/wallet/debit":
        payload = {"user_id": target_entity_id, "amount": 100.0}
        invariant = "ledger_balance"
    elif endpoint == "/inventory/reserve":
        payload = {"item_id": target_entity_id, "quantity": 1}
        invariant = "inventory_invariant"
    elif endpoint == "/voucher/redeem":
        payload = {"code": target_entity_id, "user_id": "user-001"}
        invariant = "voucher_uniqueness"
    else:
        payload = {"id": target_entity_id}
        invariant = "generic_state"

    recipe = BurstRecipe(
        endpoint=endpoint,
        method=method,
        payload_template=payload,
        concurrency=concurrency,
        target_entity_id=target_entity_id,
        expected_invariant_name=invariant
    )
    return recipe.model_dump()
