from __future__ import annotations

from app.integrations.slack import post_analysis_to_slack
from app.models.schemas import AgentTrace, AnalysisState


def run_notification_agent(state: AnalysisState) -> tuple[AnalysisState, list[AgentTrace]]:
    posted, error = post_analysis_to_slack(state)
    state.slack_posted = posted
    state.slack_error = error

    trace = AgentTrace(
        agent="notification",
        status="completed" if posted else ("skipped" if not error else "failed"),
        summary="Posted analysis summary to Slack" if posted else (error or "Slack disabled"),
        details={"posted": posted, "error": error},
    )
    state.traces.append(trace)
    return state, [trace]
