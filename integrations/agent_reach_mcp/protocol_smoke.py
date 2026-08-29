#!/usr/bin/env python3
"""Protocol smoke test for the Omega Agent Reach MCP server."""

from __future__ import annotations

import asyncio
import json
import os
import tempfile
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client


SERVER = Path(__file__).resolve().parents[0] / "server.py"
PYTHON = Path(os.environ.get("AGENT_REACH_PYTHON", "/opt/data/.venvs/agent-reach-1.5.0/bin/python"))
EXPECTED = {"agent_reach_status", "agent_reach_read_url", "agent_reach_search", "omega_federation_status"}


async def main() -> None:
    with tempfile.TemporaryDirectory(prefix="omega-agent-reach-mcp-home-") as home:
        env = {
            "HOME": home,
            "PATH": f"{PYTHON.parent}{os.pathsep}{os.environ.get('PATH', '')}",
            "PYTHONDONTWRITEBYTECODE": "1",
            "PYTHONUTF8": "1",
            "PYTHONIOENCODING": "utf-8",
        }
        params = StdioServerParameters(
            command=str(PYTHON),
            args=[str(SERVER)],
            env=env,
            cwd=str(SERVER.parent),
        )
        async with stdio_client(params) as (read_stream, write_stream):
            async with ClientSession(read_stream, write_stream) as session:
                await session.initialize()
                tools = await session.list_tools()
                names = {tool.name for tool in tools.tools}
                assert names == EXPECTED, names
                result = await session.call_tool(
                    "agent_reach_search",
                    {"channel": "github", "query": "--invalid", "limit": 1},
                )
                invalid_payload = json.loads(result.content[0].text)
                assert invalid_payload["status"] == "BLOCKED_INVALID_INPUT", invalid_payload
                catalog_result = await session.call_tool("omega_federation_status", {})
                catalog_payload = json.loads(catalog_result.content[0].text)
                assert catalog_payload["status"] == "PASS_LOCAL_CATALOG", catalog_payload
                components = catalog_payload["results"]["components"]
                assert len(components) == 9, components
                print(json.dumps({
                    "status": "PASS",
                    "tools": sorted(names),
                    "invalid_call": invalid_payload["status"],
                    "federated_components": len(components),
                }))


if __name__ == "__main__":
    asyncio.run(main())
