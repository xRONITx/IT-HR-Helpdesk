"""Minimal MCP server that exposes a single, constrained leave lookup."""
import json
import os
import re

import psycopg
from mcp.server.fastmcp import FastMCP

mcp = FastMCP("PeopleDesk employee data", host=os.getenv("MCP_HOST", "0.0.0.0"), port=int(os.getenv("MCP_PORT", "8001")))
EMPLOYEE_ID = re.compile(r"^E\d{3}$")


@mcp.tool()
def get_leave_balance(employee_id: str) -> str:
    """Get the annual and sick leave days remaining for one demo employee ID (for example E102)."""
    employee_id = employee_id.strip().upper()
    if not EMPLOYEE_ID.fullmatch(employee_id):
        return json.dumps({"error": "Invalid employee ID. Use the format E followed by three digits."})
    db_url = os.getenv("DATABASE_URL", "postgresql://helpdesk:helpdesk-demo-password@localhost:5432/helpdesk")
    with psycopg.connect(db_url, connect_timeout=5) as connection:
        with connection.cursor() as cursor:
            cursor.execute("SELECT annual_leave_days, sick_leave_days FROM employee_leave WHERE employee_id = %s", (employee_id,))
            row = cursor.fetchone()
    if row is None:
        return json.dumps({"found": False, "employee_id": employee_id})
    return json.dumps({"found": True, "employee_id": employee_id, "annual_leave_days": row[0], "sick_leave_days": row[1]})


if __name__ == "__main__":
    mcp.run(transport="sse")
