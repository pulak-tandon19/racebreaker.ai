from __future__ import annotations
import sys
from fastmcp import FastMCP
from mcp_servers.schema_server import schema_mcp
from mcp_servers.burst_server import burst_mcp
from mcp_servers.chaos_server import chaos_mcp
from mcp_servers.audit_server import audit_mcp
from mcp_servers.patch_server import patch_mcp

root_mcp = FastMCP(
    name="ConcurrencySwarmPlatform",
    instructions="Universal Autonomous SRE Council & Swarm Control Plane for distributed race-condition discovery."
)

# Compose domain sub-servers
root_mcp.mount(schema_mcp, namespace="schema")
root_mcp.mount(burst_mcp, namespace="burst")
root_mcp.mount(chaos_mcp, namespace="chaos")
root_mcp.mount(audit_mcp, namespace="audit")
root_mcp.mount(patch_mcp, namespace="patch")

if __name__ == "__main__":
    # Supports stdio for subprocess calls or http for cluster-wide gateway
    root_mcp.run(transport="stdio")
