from __future__ import annotations

import re
import uuid
from collections import defaultdict
from datetime import datetime

from app.models.schemas import AgentTrace, ClassifiedIssue, LogEvent, Severity

LOG_PATTERNS = [
    re.compile(
        r"^(?P<timestamp>\d{4}-\d{2}-\d{2}[T ]\d{2}:\d{2}:\d{2}(?:\.\d+)?(?:Z|[+-]\d{2}:\d{2})?)"
        r"\s+(?P<level>DEBUG|INFO|WARN|WARNING|ERROR|CRITICAL|FATAL)"
        r"(?:\s+\[(?P<service>[^\]]+)\])?"
        r"\s+(?P<message>.+)$",
        re.IGNORECASE,
    ),
    re.compile(
        r"^(?P<level>ERROR|WARN|WARNING|CRITICAL|FATAL)"
        r"(?:\s+\[(?P<service>[^\]]+)\])?"
        r"\s+(?P<message>.+)$",
        re.IGNORECASE,
    ),
]

CATEGORY_RULES: list[tuple[str, re.Pattern[str], Severity]] = [
    ("database", re.compile(r"connection refused|deadlock|sql|postgres|mysql|timeout waiting for pool", re.I), Severity.HIGH),
    ("authentication", re.compile(r"unauthorized|401|403|auth|token expired|invalid credentials", re.I), Severity.HIGH),
    ("network", re.compile(r"connection reset|dns|timeout|gateway|502|503|504", re.I), Severity.MEDIUM),
    ("memory", re.compile(r"out of memory|oom|heap|memory limit", re.I), Severity.CRITICAL),
    ("disk", re.compile(r"no space left|disk full|io error", re.I), Severity.HIGH),
    ("kubernetes", re.compile(r"pod|kube|crashloop|imagepull|evicted", re.I), Severity.HIGH),
    ("application", re.compile(r"exception|nullpointer|traceback|stack trace", re.I), Severity.MEDIUM),
]


def parse_log_lines(content: str) -> list[LogEvent]:
    events: list[LogEvent] = []
    for i, line in enumerate(content.splitlines(), start=1):
        stripped = line.strip()
        if not stripped:
            continue
        parsed = _parse_line(i, stripped)
        events.append(parsed)
    return events


def _parse_line(line_number: int, line: str) -> LogEvent:
    for pattern in LOG_PATTERNS:
        match = pattern.match(line)
        if match:
            groups = match.groupdict()
            return LogEvent(
                line_number=line_number,
                timestamp=groups.get("timestamp"),
                level=(groups.get("level") or "").upper(),
                service=groups.get("service"),
                message=groups.get("message") or line,
                raw=line,
            )
    return LogEvent(line_number=line_number, message=line, raw=line)


def classify_events(events: list[LogEvent]) -> tuple[list[ClassifiedIssue], list[AgentTrace]]:
    error_events = [
        e
        for e in events
        if (e.level or "").upper() in {"ERROR", "CRITICAL", "FATAL", "WARN", "WARNING"}
        or re.search(r"error|exception|failed|timeout", e.message, re.I)
    ]

    buckets: dict[str, list[LogEvent]] = defaultdict(list)
    for event in error_events:
        category = _detect_category(event.message)
        buckets[category].append(event)

    issues: list[ClassifiedIssue] = []
    for category, grouped in buckets.items():
        severity = _max_severity(category, grouped)
        issue_id = str(uuid.uuid4())[:8]
        issues.append(
            ClassifiedIssue(
                id=issue_id,
                category=category,
                summary=f"{category.replace('_', ' ').title()} issue detected ({len(grouped)} events)",
                severity=severity,
                event_count=len(grouped),
                sample_messages=[e.message for e in grouped[:3]],
                extracted_fields=_extract_fields(grouped),
            )
        )

    trace = AgentTrace(
        agent="log_classifier",
        status="completed",
        summary=f"Parsed {len(events)} lines, found {len(issues)} issue groups",
        details={"total_lines": len(events), "error_events": len(error_events), "issues": len(issues)},
    )
    return issues, [trace]


def _detect_category(message: str) -> str:
    for name, pattern, _ in CATEGORY_RULES:
        if pattern.search(message):
            return name
    return "general"


def _max_severity(category: str, events: list[LogEvent]) -> Severity:
    for name, _, sev in CATEGORY_RULES:
        if name == category:
            base = sev
            break
    else:
        base = Severity.MEDIUM

    if any((e.level or "").upper() in {"CRITICAL", "FATAL"} for e in events):
        return Severity.CRITICAL
    if base == Severity.CRITICAL:
        return Severity.CRITICAL
    if any((e.level or "").upper() == "ERROR" for e in events):
        return Severity.HIGH if base.value in {"low", "medium"} else base
    return base


def _extract_fields(events: list[LogEvent]) -> dict:
    combined = " ".join(e.message for e in events)
    fields: dict = {"services": sorted({e.service for e in events if e.service})}
    for key, pattern in {
        "http_status": re.compile(r"\b(4\d{2}|5\d{2})\b"),
        "host": re.compile(r"host[=:]\s*(\S+)", re.I),
        "pod": re.compile(r"pod[=:]\s*(\S+)", re.I),
    }.items():
        match = pattern.search(combined)
        if match:
            fields[key] = match.group(1) if match.lastindex else match.group(0)
    return fields
