from __future__ import annotations

from app.config import Settings, get_settings
from app.models.schemas import ClassifiedIssue, Severity

SEVERITY_RANK = {
    Severity.LOW: 0,
    Severity.MEDIUM: 1,
    Severity.HIGH: 2,
    Severity.CRITICAL: 3,
}


def should_create_jira_ticket(issue: ClassifiedIssue, settings: Settings | None = None) -> bool:
    settings = settings or get_settings()

    if settings.jira_ticket_categories.strip():
        allowed = {c.strip().lower() for c in settings.jira_ticket_categories.split(",") if c.strip()}
        return issue.category.lower() in allowed

    min_severity = settings.jira_min_severity.lower()
    if min_severity not in SEVERITY_RANK:
        min_severity = "critical"
    min_rank = {"critical": 3, "high": 2, "medium": 1, "low": 0}[min_severity]
    return SEVERITY_RANK[issue.severity] >= min_rank
