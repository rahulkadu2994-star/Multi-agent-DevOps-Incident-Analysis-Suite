from __future__ import annotations

import httpx

from app.config import get_settings
from app.models.schemas import AnalysisState
from app.services.team_assignment import format_slack_mentions, get_slack_mentions, parse_slack_id_list


def post_analysis_to_slack(state: AnalysisState) -> tuple[bool, str | None]:
    settings = get_settings()
    if not settings.slack_enabled or not settings.slack_webhook_url:
        return False, "Slack not configured (set SLACK_ENABLED=true and SLACK_WEBHOOK_URL)"

    default_mentions = parse_slack_id_list(settings.slack_mention_user_ids)
    mention_line = format_slack_mentions(default_mentions)

    lines = [
        f"*Incident Analysis Complete* — `{state.run_id}`",
        f"*File:* {state.filename}",
        f"*Issues found:* {len(state.issues)} | *Critical:* {len(state.critical_issue_ids)}",
    ]
    if mention_line:
        lines.extend(["", f"*Assigned team:* {mention_line}"])

    lines.extend(["", "*Top Issues & Fixes:*"])

    issue_map = {i.id: i for i in state.issues}
    for issue, rem in zip(state.issues, state.remediations):
        category_mentions = format_slack_mentions(get_slack_mentions(issue.category))
        owner = f" → {category_mentions}" if category_mentions else ""
        lines.append(f"• *[{issue.severity.value.upper()}] {issue.category}* — {issue.summary}{owner}")
        lines.append(f"  _Fix:_ {rem.fix_steps[0] if rem.fix_steps else 'See runbook'}")

    if state.cookbook:
        lines.extend(["", "*Cookbook checklists:*"])
        for item in state.cookbook[:3]:
            lines.append(f"• {item.title}")

    if state.jira_tickets:
        lines.extend(["", "*JIRA:*"])
        for ticket in state.jira_tickets:
            if ticket.created and ticket.ticket_url:
                assignee = f" ({ticket.assignee_email})" if ticket.assignee_email else ""
                lines.append(f"• <{ticket.ticket_url}|{ticket.ticket_key}>{assignee}")

    payload = {"text": "\n".join(lines)}

    try:
        response = httpx.post(settings.slack_webhook_url, json=payload, timeout=15.0)
        response.raise_for_status()
        return True, None
    except Exception as exc:
        return False, str(exc)
