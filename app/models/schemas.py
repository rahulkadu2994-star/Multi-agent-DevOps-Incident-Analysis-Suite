from datetime import datetime
from enum import Enum
from typing import Any

from pydantic import BaseModel, Field


class Severity(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class LogEvent(BaseModel):
    line_number: int
    timestamp: str | None = None
    level: str | None = None
    service: str | None = None
    message: str
    raw: str


class ClassifiedIssue(BaseModel):
    id: str
    category: str
    summary: str
    severity: Severity
    event_count: int
    sample_messages: list[str] = Field(default_factory=list)
    extracted_fields: dict[str, Any] = Field(default_factory=dict)


class Remediation(BaseModel):
    issue_id: str
    root_cause: str
    fix_steps: list[str]
    rationale: str
    severity: Severity
    confidence: float = Field(ge=0.0, le=1.0)


class CookbookItem(BaseModel):
    title: str
    pre_checks: list[str]
    steps: list[str]
    validation: list[str]
    rollback: list[str]


class AgentTrace(BaseModel):
    agent: str
    status: str
    summary: str
    timestamp: datetime = Field(default_factory=datetime.utcnow)
    details: dict[str, Any] = Field(default_factory=dict)


class JiraTicketResult(BaseModel):
    issue_id: str
    ticket_key: str | None = None
    ticket_url: str | None = None
    assignee_email: str | None = None
    created: bool = False
    error: str | None = None


class AnalysisState(BaseModel):
    run_id: str
    filename: str
    log_uri: str = ""
    log_content: str = ""
    events: list[LogEvent] = Field(default_factory=list)
    issues: list[ClassifiedIssue] = Field(default_factory=list)
    remediations: list[Remediation] = Field(default_factory=list)
    cookbook: list[CookbookItem] = Field(default_factory=list)
    critical_issue_ids: list[str] = Field(default_factory=list)
    jira_tickets: list[JiraTicketResult] = Field(default_factory=list)
    slack_posted: bool = False
    slack_error: str | None = None
    traces: list[AgentTrace] = Field(default_factory=list)
    status: str = "pending"
    error: str | None = None


class AnalysisResponse(BaseModel):
    run_id: str
    status: str
    filename: str
    issue_count: int
    critical_count: int
    slack_posted: bool
    jira_tickets_created: int
    traces: list[AgentTrace]
    issues: list[ClassifiedIssue]
    remediations: list[Remediation]
    cookbook: list[CookbookItem]
    jira_tickets: list[JiraTicketResult]
