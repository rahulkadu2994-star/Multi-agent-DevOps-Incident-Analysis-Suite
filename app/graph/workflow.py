from __future__ import annotations

from typing import Callable, TypedDict

from app.agents.cookbook import synthesize_cookbook
from app.agents.jira_agent import run_jira_agent
from app.agents.log_classifier import classify_events, parse_log_lines
from app.agents.notification import run_notification_agent
from app.agents.remediation import generate_remediations
from app.models.schemas import AnalysisState


class GraphState(TypedDict):
    analysis: AnalysisState


def _log_classifier_step(analysis: AnalysisState) -> AnalysisState:
    events = parse_log_lines(analysis.log_content)
    issues, traces = classify_events(events)
    analysis.events = events
    analysis.issues = issues
    analysis.traces.extend(traces)
    return analysis


def _remediation_step(analysis: AnalysisState) -> AnalysisState:
    remediations, traces, critical_ids = generate_remediations(analysis.issues)
    analysis.remediations = remediations
    analysis.critical_issue_ids = critical_ids
    analysis.traces.extend(traces)
    return analysis


def _cookbook_step(analysis: AnalysisState) -> AnalysisState:
    cookbook, traces = synthesize_cookbook(analysis.issues, analysis.remediations)
    analysis.cookbook = cookbook
    analysis.traces.extend(traces)
    return analysis


def _notification_step(analysis: AnalysisState) -> AnalysisState:
    analysis, _ = run_notification_agent(analysis)
    return analysis


def _jira_step(analysis: AnalysisState) -> AnalysisState:
    analysis, _ = run_jira_agent(analysis)
    return analysis


SEQUENTIAL_STEPS: list[tuple[str, Callable[[AnalysisState], AnalysisState]]] = [
    ("log_classifier", _log_classifier_step),
    ("remediation", _remediation_step),
    ("cookbook", _cookbook_step),
    ("jira", _jira_step),
    ("notification", _notification_step),
]


def run_sequential_pipeline(analysis: AnalysisState) -> AnalysisState:
    for _, step in SEQUENTIAL_STEPS:
        analysis = step(analysis)
    analysis.status = "completed"
    return analysis


def _build_langgraph_workflow():
    from langgraph.graph import END, StateGraph

    def wrap(step_fn: Callable[[AnalysisState], AnalysisState]):
        def node(state: GraphState) -> GraphState:
            analysis = step_fn(state["analysis"])
            return {"analysis": analysis}

        return node

    graph = StateGraph(GraphState)
    for name, step_fn in SEQUENTIAL_STEPS:
        graph.add_node(name, wrap(step_fn))

    graph.set_entry_point(SEQUENTIAL_STEPS[0][0])
    for i in range(len(SEQUENTIAL_STEPS) - 1):
        graph.add_edge(SEQUENTIAL_STEPS[i][0], SEQUENTIAL_STEPS[i + 1][0])
    graph.add_edge(SEQUENTIAL_STEPS[-1][0], END)
    return graph.compile()


def run_analysis_pipeline(analysis: AnalysisState) -> AnalysisState:
    try:
        workflow = _build_langgraph_workflow()
        result = workflow.invoke({"analysis": analysis})
        final: AnalysisState = result["analysis"]
        final.status = "completed"
        return final
    except ImportError:
        return run_sequential_pipeline(analysis)
