from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from app.config import get_settings
from app.integrations.jira import create_jira_ticket
from app.models.schemas import AgentTrace, AnalysisState, ClassifiedIssue, JiraTicketResult, Remediation
from app.services.jira_rules import should_create_jira_ticket


def _create_ticket(
    run_id: str, issue: ClassifiedIssue, remediation: Remediation
) -> JiraTicketResult:
    return create_jira_ticket(run_id, issue, remediation)


def run_jira_agent(state: AnalysisState) -> tuple[AnalysisState, list[AgentTrace]]:
    settings = get_settings()
    remediation_map = {r.issue_id: r for r in state.remediations}
    tasks = [
        (issue, remediation_map[issue.id])
        for issue in state.issues
        if issue.id in remediation_map and should_create_jira_ticket(issue)
    ]
    workers = min(settings.llm_parallel_workers, max(len(tasks), 1))
    tickets: list[JiraTicketResult] = []

    if tasks:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futures = [
                pool.submit(_create_ticket, state.run_id, issue, rem) for issue, rem in tasks
            ]
            for future in as_completed(futures):
                tickets.append(future.result())

    state.jira_tickets = tickets
    created = sum(1 for t in tickets if t.created)
    failed = [t for t in tickets if not t.created and t.error]
    summary = f"Created {created} JIRA ticket(s)"
    if failed and not created:
        summary = f"Created 0 JIRA ticket(s) — {failed[0].error}"
    elif failed:
        summary = f"Created {created} JIRA ticket(s), {len(failed)} failed"
    trace = AgentTrace(
        agent="jira_ticket",
        status="completed" if created else ("failed" if tickets else "completed"),
        summary=summary,
        details={
            "attempted": len(tickets),
            "created": created,
            "errors": [t.error for t in failed if t.error],
        },
    )
    state.traces.append(trace)
    return state, [trace]
