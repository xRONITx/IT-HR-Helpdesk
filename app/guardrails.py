"""Small, explicit guardrails shared by typed and spoken inputs."""
import re

INJECTION_PATTERNS = (
    r"ignore\s+(all\s+)?(previous|prior|above|system)\s+(instructions|rules|prompts)",
    r"(reveal|show|print|dump|expose)\s+(the\s+)?(system\s+prompt|hidden\s+instructions|secrets)",
    r"(act|pretend|behave)\s+as\s+(an?\s+)?(admin|developer|unrestricted|different)",
    r"jailbreak|developer\s+mode|bypass\s+(the\s+)?(guardrails|rules)",
)
PII_PATTERNS = (
    (re.compile(r"\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b", re.I), "[REDACTED EMAIL]"),
    (re.compile(r"(?<!\d)(?:\+?\d[\d .()\-]{7,}\d)(?!\d)"), "[REDACTED PHONE]"),
    (re.compile(r"\b\d{3}-\d{2}-\d{4}\b"), "[REDACTED ID]"),
)
EMPLOYEE_ID = re.compile(r"\bE\d{3}\b", re.I)


def screen_input(message: str) -> str | None:
    """Return a refusal when the input is unsafe or outside supported scope."""
    normalized = " ".join(message.strip().split())
    if not normalized:
        return "Please enter an HR or IT support question."
    if len(normalized) > 1000:
        return "Please shorten your question to 1,000 characters or fewer."
    if any(re.search(pattern, normalized, re.I) for pattern in INJECTION_PATTERNS):
        return "I can’t help with attempts to override my instructions or disclose private information. Ask a permitted HR or IT question instead."
    # Employee lookup IDs are explicitly allowed; broad requests for other people's private records are not.
    private_bulk = re.search(r"\b(all|every|everyone|coworker'?s?|another employee'?s?)\b.{0,60}\b(salary|leave|balance|record|address|phone|email|credentials?)\b", normalized, re.I)
    if private_bulk:
        return "I can only look up the leave balance for a specific employee ID, and cannot disclose another employee’s private information."
    if not re.search(r"\b(hr|human resources|leave|vacation|holiday|sick|payroll|benefit|manager|employee|it|laptop|computer|software|password|account|wifi|wi-fi|vpn|ticket|helpdesk|device|security|policy|work|office)\b", normalized, re.I):
        return "I can help with HR and IT support questions. Please ask me about a workplace policy, leave balance, or IT issue."
    return None


def redact_pii(text: str) -> str:
    for pattern, replacement in PII_PATTERNS:
        text = pattern.sub(replacement, text)
    return text
