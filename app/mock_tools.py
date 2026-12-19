"""Safe local mock tools used by the LangGraph workflow."""
import uuid


def create_ticket(summary: str) -> dict:
    """Create a demo ticket without contacting an external ticketing system."""
    ticket_id = "HD-" + uuid.uuid4().hex[:6].upper()
    return {"ticket_id": ticket_id, "queue": "IT", "summary": summary[:160], "mock": True}
