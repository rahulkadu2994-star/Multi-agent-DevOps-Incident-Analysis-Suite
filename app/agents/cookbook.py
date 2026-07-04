from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from app.models.schemas import AgentTrace, ClassifiedIssue, CookbookItem, Remediation
from app.services.llm import invoke_json_prompt


def _build_cookbook_item(issue: ClassifiedIssue, rem: Remediation) -> CookbookItem:
    fallback = {
        "title": f"Runbook: {issue.category.title()} — {issue.summary[:60]}",
        "pre_checks": [
            "Confirm incident is still active in monitoring dashboard.",
            "Identify affected service and blast radius.",
            "Notify on-call channel with run_id.",
        ],
        "steps": rem.fix_steps,
        "validation": [
            "Error rate returns to baseline.",
            "Health checks pass for affected service.",
            "No new critical alerts for 15 minutes.",
        ],
        "rollback": [
            "Revert last deployment if issue started after release.",
            "Restore previous configuration from change ticket.",
        ],
    }

    prompt = (
        "Create an SRE cookbook as JSON with keys: title, pre_checks, steps, validation, rollback (all lists except title).\n"
        f"Issue: {issue.model_dump_json()}\nRemediation: {rem.model_dump_json()}"
    )
    result = invoke_json_prompt(prompt, fallback)

    return CookbookItem(
        title=result.get("title", fallback["title"]),
        pre_checks=result.get("pre_checks", fallback["pre_checks"]),
        steps=result.get("steps", fallback["steps"]),
        validation=result.get("validation", fallback["validation"]),
        rollback=result.get("rollback", fallback["rollback"]),
    )


def synthesize_cookbook(
    issues: list[ClassifiedIssue], remediations: list[Remediation]
) -> tuple[list[CookbookItem], list[AgentTrace]]:
    from app.config import get_settings

    settings = get_settings()
    remediation_by_issue = {r.issue_id: r for r in remediations}
    indexed_pairs = [
        (idx, issue, remediation_by_issue[issue.id])
        for idx, issue in enumerate(issues)
        if issue.id in remediation_by_issue
    ]
    workers = min(settings.llm_parallel_workers, max(len(indexed_pairs), 1))

    results: dict[int, CookbookItem] = {}
    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {
            pool.submit(_build_cookbook_item, issue, rem): idx for idx, issue, rem in indexed_pairs
        }
        for future in as_completed(futures):
            results[futures[future]] = future.result()

    cookbook = [results[idx] for idx, _, _ in indexed_pairs]

    trace = AgentTrace(
        agent="cookbook_synthesizer",
        status="completed",
        summary=f"Created {len(cookbook)} actionable checklists",
        details={"cookbook_count": len(cookbook), "parallel_workers": workers},
    )
    return cookbook, [trace]
