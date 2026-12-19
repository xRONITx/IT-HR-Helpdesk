"""Call the dedicated PostgreSQL MCP server over Server-Sent Events (SSE)."""
import os

from mcp import ClientSession
from mcp.client.sse import sse_client


async def get_leave_balance(employee_id: str) -> dict:
    url = os.getenv("MCP_SERVER_URL", "http://localhost:8001/sse")
    async with sse_client(url) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            result = await session.call_tool("get_leave_balance", {"employee_id": employee_id})
            if result.isError:
                raise RuntimeError("MCP leave lookup failed")
            import json
            for block in result.content:
                if getattr(block, "text", None):
                    return json.loads(block.text)
    raise RuntimeError("MCP returned no result")
