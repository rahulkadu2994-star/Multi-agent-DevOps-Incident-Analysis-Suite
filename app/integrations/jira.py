from __future__ import annotations

import httpx

from app.config import get_settings
from app.models.schemas import ClassifiedIssue, JiraTicketResult, Remediation
from app.services.jira_rules import should_create_jira_ticket
from app.services.team_assignment import get_jira_assignee_email, resolve_jira_account_id


def create_jira_ticket(
    run_id: str, issue: ClassifiedIssue, remediation: Remediation
) -> JiraTicketResult:
    settings = get_settings()
    if not settings.jira_enabled or not all(
        [settings.jira_base_url, settings.jira_email, settings.jira_api_token]
    ):
        return JiraTicketResult(
            issue_id=issue.id,
            created=False,
            error="JIRA not configured (set JIRA_ENABLED=true and credentials)",
        )

    if not should_create_jira_ticket(issue, settings):
        return JiraTicketResult(
            issue_id=issue.id,
            created=False,
            error=f"Below JIRA threshold ({settings.jira_min_severity})",
        )

    assignee_email = get_jira_assignee_email(issue.category)
    summary = f"[Auto] {issue.category.title()} — {issue.summary[:80]}"
    description = _build_description(run_id, issue, remediation, assignee_email)
    url = f"{settings.jira_base_url.rstrip('/')}/rest/api/3/issue"
    fields: dict = {
        "project": {"key": settings.jira_project_key},
        "summary": summary,
        "description": {
            "type": "doc",
            "version": 1,
            "content": [
                {
                    "type": "paragraph",
                    "content": [{"type": "text", "text": description}],
                }
            ],
        },
        "issuetype": {"name": settings.jira_issue_type},
        "labels": ["auto-incident", "devops-agent"],
    }

    if assignee_email:
        account_id = resolve_jira_account_id(assignee_email)
        if account_id:
            fields["assignee"] = {"accountId": account_id}

    payload = {"fields": fields}

    try:
        response = httpx.post(
            url,
            json=payload,
            auth=(settings.jira_email, settings.jira_api_token),
            headers={"Accept": "application/json", "Content-Type": "application/json"},
            timeout=20.0,
            verify=settings.jira_verify_ssl,
        )
        response.raise_for_status()
        data = response.json()
        key = data.get("key")
        ticket_url = f"{settings.jira_base_url.rstrip('/')}/browse/{key}" if key else None
        return JiraTicketResult(
            issue_id=issue.id,
            ticket_key=key,
            ticket_url=ticket_url,
            assignee_email=assignee_email,
            created=True,
        )
    except Exception as exc:
        return JiraTicketResult(
            issue_id=issue.id,
            assignee_email=assignee_email,
            created=False,
            error=str(exc),
        )


def _build_description(
    run_id: str, issue: ClassifiedIssue, remediation: Remediation, assignee_email: str | None
) -> str:
    steps = "\n".join(f"- {s}" for s in remediation.fix_steps)
    samples = "\n".join(f"- {m}" for m in issue.sample_messages)
    assignee_line = f"Assigned to: {assignee_email}\n\n" if assignee_email else ""
    return (
        f"{assignee_line}"
        f"Run ID: {run_id}\n"
        f"Category: {issue.category}\n"
        f"Severity: {issue.severity.value}\n\n"
        f"Root cause:\n{remediation.root_cause}\n\n"
        f"Recommended fix:\n{steps}\n\n"
        f"Sample log lines:\n{samples}"
    )
