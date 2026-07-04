from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed

from app.models.schemas import AgentTrace, ClassifiedIssue, Remediation, Severity
from app.services.llm import invoke_json_prompt

REMEDIATION_TEMPLATES: dict[str, dict] = {
    "database": {
        "root_cause": "Database connectivity or query performance degradation.",
        "fix_steps": [
            "Check database health and connection pool metrics.",
            "Verify credentials and network ACLs between app and DB.",
            "Inspect slow queries and recent schema migrations.",
            "Restart connection pool or scale read replicas if needed.",
        ],
        "rationale": "DB errors often stem from pool exhaustion, network blips, or slow queries.",
    },
    "authentication": {
        "root_cause": "Invalid, expired, or misconfigured authentication tokens.",
        "fix_steps": [
            "Validate identity provider status and token signing keys.",
            "Check clock skew on application servers.",
            "Rotate secrets and redeploy affected services.",
            "Review recent permission or policy changes.",
        ],
        "rationale": "Auth failures spike after secret rotation or IdP outages.",
    },
    "network": {
        "root_cause": "Upstream or downstream network instability.",
        "fix_steps": [
            "Check load balancer and ingress health.",
            "Verify DNS resolution and TLS certificates.",
            "Inspect retry/backoff configuration on clients.",
            "Fail over to healthy region or endpoint if available.",
        ],
        "rationale": "502/503/504 and timeout patterns indicate network or upstream saturation.",
    },
    "memory": {
        "root_cause": "Process memory pressure leading to OOM kills.",
        "fix_steps": [
            "Identify memory leak via heap dumps or profiling.",
            "Increase pod/container memory limits temporarily.",
            "Roll back recent deployment if memory regression started after release.",
            "Add autoscaling or queue backpressure.",
        ],
        "rationale": "OOM events require immediate mitigation to restore availability.",
    },
    "kubernetes": {
        "root_cause": "Pod lifecycle or cluster resource constraint.",
        "fix_steps": [
            "Run kubectl describe pod and check events.",
            "Verify image pull secrets and resource requests/limits.",
            "Clear evicted pods and scale node pool if needed.",
            "Check liveness/readiness probe configuration.",
        ],
        "rationale": "CrashLoopBackOff and evictions are common k8s incident signatures.",
    },
    "general": {
        "root_cause": "Application-level failure requiring targeted investigation.",
        "fix_steps": [
            "Correlate errors with recent deployments.",
            "Enable debug logging for affected service.",
            "Reproduce in staging with captured request IDs.",
            "Apply hotfix or rollback based on root cause.",
        ],
        "rationale": "Generic errors need deployment correlation and targeted debugging.",
    },
}


def _build_remediation(issue: ClassifiedIssue) -> tuple[Remediation, bool]:
    template = REMEDIATION_TEMPLATES.get(issue.category, REMEDIATION_TEMPLATES["general"])
    prompt = (
        "You are a senior SRE. Given this incident issue, respond with JSON only:\n"
        '{"root_cause":"...","fix_steps":["..."],"rationale":"...","confidence":0.0}\n'
        f"Issue: {issue.model_dump_json()}"
    )
    fallback = {**template, "confidence": 0.75 if issue.severity != Severity.LOW else 0.6}
    result = invoke_json_prompt(prompt, fallback)

    remediation = Remediation(
        issue_id=issue.id,
        root_cause=result.get("root_cause", template["root_cause"]),
        fix_steps=result.get("fix_steps", template["fix_steps"]),
        rationale=result.get("rationale", template["rationale"]),
        severity=issue.severity,
        confidence=float(result.get("confidence", 0.7)),
    )
    is_critical = issue.severity == Severity.CRITICAL
    return remediation, is_critical


def generate_remediations(issues: list[ClassifiedIssue]) -> tuple[list[Remediation], list[AgentTrace], list[str]]:
    from app.config import get_settings

    settings = get_settings()
    workers = min(settings.llm_parallel_workers, max(len(issues), 1))
    remediations: list[Remediation] = []
    critical_ids: list[str] = []

    with ThreadPoolExecutor(max_workers=workers) as pool:
        futures = {pool.submit(_build_remediation, issue): issue for issue in issues}
        for future in as_completed(futures):
            remediation, is_critical = future.result()
            remediations.append(remediation)
            if is_critical:
                critical_ids.append(remediation.issue_id)

    # Preserve original issue order in output
    order = {issue.id: idx for idx, issue in enumerate(issues)}
    remediations.sort(key=lambda r: order.get(r.issue_id, 0))

    trace = AgentTrace(
        agent="remediation",
        status="completed",
        summary=f"Generated {len(remediations)} remediation plans",
        details={"critical_count": len(critical_ids), "parallel_workers": workers},
    )
    return remediations, [trace], critical_ids
