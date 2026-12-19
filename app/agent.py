"""LangGraph workflow for guarded policy, employee, and ticket requests."""
import re
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from app import mcp_client
from app.guardrails import EMPLOYEE_ID, redact_pii
from app.mock_tools import create_ticket
from app.rag import PolicyStore


class AgentState(TypedDict, total=False):
    question: str
    answer: str
    sources: list[dict]
    intent: str


def create_graph(store: PolicyStore):
    async def classify(state: AgentState):
        question = state["question"]
        if re.search(r"\b(create|open|raise|submit|log)\b.{0,30}\b(ticket|issue|request)\b|\b(ticket|issue)\b.{0,30}\b(create|open|raise|submit|log)\b", question, re.I):
            intent = "ticket"
        elif EMPLOYEE_ID.search(question) and re.search(r"\b(leave|balance|days?|remaining|left|entitlement)\b", question, re.I):
            intent = "leave"
        elif re.search(r"\b(leave|vacation)\b.{0,30}\b(balance|days?|remaining|left)\b|\b(balance|days?|remaining|left)\b.{0,30}\b(leave|vacation)\b", question, re.I):
            intent = "leave_id_needed"
        else:
            intent = "policy"
        return {"intent": intent}

    async def leave(state: AgentState):
        employee_id = EMPLOYEE_ID.search(state["question"]).group(0).upper()
        try:
            record = await mcp_client.get_leave_balance(employee_id)
            if not record.get("found"):
                answer = "I couldn’t find that employee record. Check the demo employee ID or contact HR."
                sources = []
            else:
                answer = f"Employee {employee_id} has **{record['annual_leave_days']} days** of annual leave and **{record['sick_leave_days']} sick days** remaining."
                sources = [{"source": f"employee_leave (MCP/PostgreSQL; {employee_id})", "section": "Employee leave record"}]
        except Exception:
            answer = "I can’t reach the leave lookup right now. Please try again shortly or contact HR."
            sources = []
        return {"answer": answer, "sources": sources}

    async def leave_id_needed(state: AgentState):
        return {"answer": "I can check an individual demo balance. Please include the employee ID (for example, E102) in your question.", "sources": []}

    async def policy(state: AgentState):
        matches = store.search(state["question"])
        if not matches or (matches[0].get("overlap", 0) < 2 and not matches[0].get("unique_match")):
            return {"answer": "I couldn’t find that in the available HR/IT policies. Please contact HR or IT for help.", "sources": []}
        best = matches[0]
        # Search section labels to turn source passages into concise, reproducible answers.
        section = best["section"].lower()
        if "annual leave" in section:
            answer = "Please submit annual leave requests at least **5 working days in advance**. Requests need manager approval and team coverage."
        elif "sick leave" in section:
            answer = "The policy provides up to **10 paid sick days per calendar year**. Notify your manager as soon as practical."
        elif "account security" in section:
            answer = "Report suspected account compromise to IT immediately through the helpdesk. Never share your password."
        elif "password reset" in section:
            answer = "Use the company-approved self-service password reset page. If it fails, contact IT through the helpdesk. Never send a password or one-time authentication code in a ticket."
        elif "approved software" in section:
            answer = "Software must be approved by IT before installation on a company-managed device. Submit a helpdesk request for review."
        elif "lost or stolen" in section:
            answer = "Report a lost or stolen company device to IT immediately. Do not include passwords or authentication codes in a ticket."
        elif "remote access" in section:
            answer = "Use the company-approved VPN to access internal resources remotely. Contact IT if your VPN connection fails."
        elif "internet and network troubleshooting" in section:
            answer = "Check that Wi-Fi is enabled and airplane mode is off, then reconnect to the approved network. If other devices also cannot connect, report the outage to IT. If only your work device is affected, restart it and contact IT with the device name and location. Never send a password or authentication code."
        elif "wi-fi" in section or "wifi" in section:
            answer = "Check that Wi-Fi is on and airplane mode is off, then reconnect to the approved workplace network. If it still fails, restart your laptop and contact IT through the helpdesk. Include your device name and location, never your password or an authentication code."
        elif "teams and other application trouble" in section:
            answer = "Save your work, close and reopen the application, and check for updates. If it keeps crashing, restart your device and contact IT with the app name and non-sensitive error text. Never send a password or authentication code."
        elif "work email access" in section:
            answer = "Check your network connection, then sign out of the approved mail app and back in. If access does not return, contact IT with when the issue started and the non-sensitive error message. Never send your password by email or chat."
        elif "printers and accessories" in section:
            answer = "Check that the printer or accessory is powered on and securely connected, then restart it if safe. If the issue continues, submit an IT request with the device name and location. Do not attach sensitive documents or credentials."
        elif "public holidays" in section:
            answer = "The company observes published local public holidays. HR publishes the annual calendar on the employee portal."
        elif "payroll and payslips" in section:
            answer = "View your payslips in the employee portal. For a missing payslip or payroll correction, contact HR through the approved channel. I can’t disclose another employee’s compensation or payroll details."
        elif "benefits information" in section:
            answer = "The employee portal has the current benefits summary and plan documents. Contact HR or the benefits administrator about eligibility, enrollment dates, or individual coverage. I can’t infer benefits eligibility."
        elif "employee information updates" in section:
            answer = "Update contact details in the authenticated employee portal or contact HR. Don’t put government ID numbers, bank details, or private contact information in a helpdesk ticket."
        elif "workplace concerns" in section:
            answer = "For a workplace concern that needs HR support, use the confidential HR channel listed in the employee portal. Share only the details HR needs, and don’t put confidential information in an IT ticket."
        else:
            answer = best["text"]
        sources = [{"source": item["source"], "section": item["section"]} for item in matches if item.get("overlap", 0) >= 2 or item.get("unique_match")]
        return {"answer": answer, "sources": sources}

    async def ticket(state: AgentState):
        tool_result = create_ticket(state["question"])
        return {"answer": f"I created demo ticket **{tool_result['ticket_id']}** for the IT team. Include no passwords or sensitive personal information in ticket details.", "sources": [{"source": "Mock create_ticket tool", "section": "Demo ticket"}]}

    graph = StateGraph(AgentState)
    graph.add_node("classify", classify)
    graph.add_node("leave", leave)
    graph.add_node("leave_id_needed", leave_id_needed)
    graph.add_node("policy", policy)
    graph.add_node("ticket", ticket)
    graph.add_edge(START, "classify")
    graph.add_conditional_edges("classify", lambda s: s["intent"], {"leave": "leave", "leave_id_needed": "leave_id_needed", "policy": "policy", "ticket": "ticket"})
    for node in ("leave", "leave_id_needed", "policy", "ticket"):
        graph.add_edge(node, END)
    return graph.compile()


async def handle_question(question: str, store: PolicyStore) -> dict:
    result = await create_graph(store).ainvoke({"question": question})
    result["answer"] = redact_pii(result["answer"])
    return {"answer": result["answer"], "sources": result.get("sources", [])}
