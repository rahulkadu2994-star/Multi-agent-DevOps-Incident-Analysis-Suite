# Multi-agent DevOps Incident Analysis Suite — Documentation

## 1. Use Case Overview

This application automates **DevOps incident analysis** from raw operations logs. An SRE or DevOps engineer uploads a log file; multiple AI agents collaborate to classify problems, recommend fixes, generate runbooks, notify the team on Slack, and create JIRA tickets for critical incidents.

### Business Problem

| Manual process | Automated with this suite |
|----------------|---------------------------|
| Read hundreds of log lines during an outage | Log parsed and grouped in seconds |
| Guess root cause under pressure | Remediation agent maps issue → fix + rationale |
| Write runbooks from scratch | Cookbook agent produces checklists |
| Copy-paste updates to Slack | Notification agent posts structured summary |
| Manually create JIRA for P1/P0 | JIRA agent creates tickets for **critical** issues only |

### Target Users

- DevOps engineers
- SRE / incident response teams
- Platform / infrastructure teams

---

## 2. Exact End-to-End Flow

### High-Level Flow Diagram

```
┌─────────────┐     ┌──────────────┐     ┌─────────────────────┐
│   User      │     │   FastAPI    │     │  LangGraph          │
│   (Browser) │────▶│   Backend    │────▶│  Orchestrator       │
│             │     │  /api/analyze│     │  (5 agents)         │
└─────────────┘     └──────────────┘     └──────────┬──────────┘
                                                    │
                    ┌───────────────────────────────┼───────────────────────────────┐
                    │                               │                               │
                    ▼                               ▼                               ▼
            ┌───────────────┐               ┌───────────────┐               ┌───────────────┐
            │ Log Classifier│──────────────▶│ Remediation   │──────────────▶│ Cookbook      │
            │ Agent         │               │ Agent         │               │ Synthesizer   │
            └───────────────┘               └───────────────┘               └───────┬───────┘
                                                                                    │
                                          ┌─────────────────┬─────────────────────┘
                                          │                 │
                                          ▼                 ▼
                                  ┌───────────────┐ ┌───────────────┐
                                  │ Notification  │ │ JIRA Ticket   │
                                  │ Agent (Slack) │ │ Agent         │
                                  └───────┬───────┘ └───────┬───────┘
                                          │                 │
                                          ▼                 ▼
                                  #first-project      DevOps Incidents
                                  (Slack channel)     (KAN-XX tickets)
```

### Step-by-Step Execution

| Step | Component | Action |
|------|-----------|--------|
| **1** | User / UI | Opens web UI, selects log file (`.log`, `.txt`), clicks **Analyze Log** |
| **2** | `POST /api/analyze` | Validates file (non-empty, max 5 MB), generates `run_id` |
| **3** | Storage Service | Saves file to `uploads/` (local) or GCS bucket (GCP) |
| **4** | LangGraph Orchestrator | Starts pipeline with shared `AnalysisState` |
| **5** | Agent 1 — Log Classifier | Parses lines, detects errors, groups by category, assigns severity |
| **6** | Agent 2 — Remediation | Produces root cause, fix steps, rationale per issue |
| **7** | Agent 3 — Cookbook | Builds runbook checklist per issue (pre-checks, steps, validation, rollback) |
| **8** | Agent 4 — Notification | Posts summary to Slack via incoming webhook |
| **9** | Agent 5 — JIRA Ticket | Creates JIRA issues for **critical** severity only |
| **10** | API Response | Returns JSON + UI displays summary, trace, issue cards |

### Agent Execution Order (LangGraph)

```
log_classifier → remediation → cookbook → notification → jira → END
```

Each agent appends to `traces[]` for auditability. All agents share one `AnalysisState` object passed through the graph.

---

## 3. Agent Details — What Each Agent Does

### Agent 1: Log Reader / Classifier

**File:** `app/agents/log_classifier.py`

**Input:** Raw log text

**Process:**
1. Split log into lines
2. Parse timestamp, level, service, message (regex patterns)
3. Filter error/warn/critical lines
4. Group events by category using keyword rules
5. Assign severity (low / medium / high / critical)
6. Extract fields (HTTP status, host, pod, services)

**Categories detected:**

| Category | Example log patterns |
|----------|----------------------|
| `database` | connection refused, SQL timeout, postgres, deadlock |
| `authentication` | 401, 403, unauthorized, token expired |
| `network` | 502, 503, 504, connection reset, DNS |
| `memory` | out of memory, OOM, heap limit |
| `disk` | no space left, disk full |
| `kubernetes` | pod evicted, CrashLoopBackOff, image pull |
| `application` | exception, NullPointer, stack trace |
| `general` | fallback for unmatched errors |

**Output:** `events[]`, `issues[]` (grouped with severity and sample messages)

---

### Agent 2: Remediation

**File:** `app/agents/remediation.py`

**Input:** Classified issues from Agent 1

**Process:**
1. For each issue, look up category-specific remediation template
2. Optionally enrich with LLM (Vertex AI / OpenAI) when `LLM_PROVIDER=vertex` or `openai`
3. In `mock` mode, uses built-in templates (no API cost)

**Output per issue:**
- `root_cause` — hypothesis of why it happened
- `fix_steps[]` — ordered remediation steps
- `rationale` — why this fix applies
- `confidence` — 0.0 to 1.0
- `critical_issue_ids[]` — list of issue IDs marked critical (for JIRA)

---

### Agent 3: Cookbook Synthesizer

**File:** `app/agents/cookbook.py`

**Input:** Issues + remediations

**Process:** Converts each remediation into an actionable SRE runbook.

**Output per issue:**
- `title` — e.g. "Runbook: Database — Database issue detected"
- `pre_checks[]` — verify incident is active, identify blast radius
- `steps[]` — fix steps from remediation agent
- `validation[]` — how to confirm fix worked
- `rollback[]` — how to undo if fix fails

---

### Agent 4: Notification (Slack)

**File:** `app/agents/notification.py` → `app/integrations/slack.py`

**Input:** Full analysis state (issues, remediations, cookbooks, JIRA results)

**Process:** Formats markdown message and POSTs to Slack incoming webhook.

**Slack message includes:**
- Run ID and filename
- Issue count and critical count
- Top issues with severity, category, first fix step
- Cookbook titles (top 3)
- JIRA ticket links (if created)

**Requires:** `SLACK_ENABLED=true`, `SLACK_WEBHOOK_URL`

---

### Agent 5: JIRA Ticket

**File:** `app/agents/jira_agent.py` → `app/integrations/jira.py`

**Input:** Critical issue IDs + issues + remediations

**Process:**
1. Only processes issues where `severity == critical`
2. Creates JIRA issue via REST API v3
3. Issue type: `Bug` (configurable via `JIRA_ISSUE_TYPE`)
4. Labels: `auto-incident`, `devops-agent`

**JIRA ticket fields:**
- Summary: `[Auto] {category} — {summary}`
- Description: run ID, category, severity, root cause, fix steps, sample log lines

**Requires:** `JIRA_ENABLED=true`, base URL, email, API token, project key

---

## 4. How Issues Are Solved (Remediation Guide)

When `sample_app.log` is analyzed, the system detects and solves issues as follows:

### Example: Database (HIGH)

**Log signals:**
```
ERROR [payment-service] Connection refused to postgres://db:5432/payments
ERROR [payment-service] SQL timeout waiting for pool connection
```

**Root cause:** Database connectivity or query performance degradation.

**How to solve:**
1. Check database health and connection pool metrics
2. Verify credentials and network ACLs between app and DB
3. Inspect slow queries and recent schema migrations
4. Restart connection pool or scale read replicas if needed

---

### Example: Authentication (HIGH)

**Log signals:**
```
WARN  [auth-gateway] Token expired for user session
ERROR [auth-gateway] 401 Unauthorized - invalid credentials
```

**Root cause:** Invalid, expired, or misconfigured authentication tokens.

**How to solve:**
1. Validate identity provider status and token signing keys
2. Check clock skew on application servers
3. Rotate secrets and redeploy affected services
4. Review recent permission or policy changes

---

### Example: Memory (CRITICAL → JIRA ticket)

**Log signals:**
```
CRITICAL [order-worker] Out of memory: Kill process 8842 (java)
```

**Root cause:** Process memory pressure leading to OOM kills.

**How to solve:**
1. Identify memory leak via heap dumps or profiling
2. Increase pod/container memory limits temporarily
3. Roll back recent deployment if regression started after release
4. Add autoscaling or queue backpressure

**Automated action:** JIRA ticket created (e.g. `KAN-XX`)

---

### Example: Kubernetes (CRITICAL → JIRA ticket)

**Log signals:**
```
ERROR [order-worker] Pod evicted: node memory pressure
FATAL [checkout-service] CrashLoopBackOff pod=checkout-7f8c9d
```

**Root cause:** Pod lifecycle or cluster resource constraint.

**How to solve:**
1. Run `kubectl describe pod` and check events
2. Verify image pull secrets and resource requests/limits
3. Clear evicted pods and scale node pool if needed
4. Check liveness/readiness probe configuration

**Automated action:** JIRA ticket created (e.g. `KAN-XX`)

---

### Example: Network (HIGH)

**Log signals:**
```
ERROR [api-gateway] 502 Bad Gateway upstream timeout
ERROR [api-gateway] connection reset by peer
```

**How to solve:**
1. Check load balancer and ingress health
2. Verify DNS resolution and TLS certificates
3. Inspect retry/backoff configuration on clients
4. Fail over to healthy region or endpoint if available

---

### Example: Application (HIGH)

**Log signals:**
```
ERROR [checkout-service] NullPointerException in OrderController.process
```

**How to solve:**
1. Correlate errors with recent deployments
2. Enable debug logging for affected service
3. Reproduce in staging with captured request IDs
4. Apply hotfix or rollback based on root cause

---

## 5. Shared Data Model (AnalysisState)

All agents read and write to one state object:

```json
{
  "run_id": "uuid",
  "filename": "sample_app.log",
  "log_uri": "uploads/uuid_sample_app.log",
  "log_content": "...",
  "events": [ { "line_number", "level", "service", "message" } ],
  "issues": [ { "id", "category", "summary", "severity", "event_count" } ],
  "remediations": [ { "issue_id", "root_cause", "fix_steps", "rationale" } ],
  "cookbook": [ { "title", "pre_checks", "steps", "validation", "rollback" } ],
  "critical_issue_ids": ["..."],
  "jira_tickets": [ { "ticket_key", "ticket_url", "created" } ],
  "slack_posted": true,
  "traces": [ { "agent", "status", "summary" } ],
  "status": "completed"
}
```

---

## 6. Configuration Reference

Copy `.env.example` to `.env`. **Never commit `.env` to git.**

### Minimum (local demo, no external integrations)

```env
LLM_PROVIDER=mock
STORAGE_BACKEND=local
```

### Full use case (your LS Digital setup)

```env
LLM_PROVIDER=mock
STORAGE_BACKEND=local

SLACK_ENABLED=true
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...

JIRA_ENABLED=true
JIRA_BASE_URL=https://lsdigital-team-hy2xhpzs.atlassian.net
JIRA_EMAIL=your-email@lsdigital.com
JIRA_API_TOKEN=your-atlassian-api-token
JIRA_PROJECT_KEY=KAN
JIRA_VERIFY_SSL=false
```

### GCP production

```env
LLM_PROVIDER=vertex
GCP_PROJECT_ID=your-gcp-project-id
VERTEX_MODEL=gemini-2.0-flash-001
STORAGE_BACKEND=gcs
GCS_BUCKET=incident-logs-your-project-id
```

| Variable | Required for | Default |
|----------|--------------|---------|
| `LLM_PROVIDER` | AI enrichment | `mock` |
| `SLACK_ENABLED` + `SLACK_WEBHOOK_URL` | Slack notifications | disabled |
| `JIRA_ENABLED` + credentials | JIRA tickets | disabled |
| `STORAGE_BACKEND=gcs` + `GCS_BUCKET` | Cloud storage | `local` |
| `JIRA_VERIFY_SSL=false` | Corporate SSL/proxy | `true` |
| `JIRA_DEFAULT_ASSIGNEE_EMAIL` | Default JIRA assignee for critical tickets | empty |
| `JIRA_CATEGORY_ASSIGNEES` | Route by category, e.g. `memory:a@co.com,kubernetes:b@co.com` | empty |
| `SLACK_MENTION_USER_IDS` | @mention in Slack, e.g. `U0123,U0456` | empty |
| `SLACK_CATEGORY_MENTIONS` | Per-category mentions, e.g. `memory:U0123,kubernetes:U0456` | empty |

### Team assignment (assign members to resolve)

**JIRA:** Critical tickets can be auto-assigned to a team member.

```env
# Assign all critical tickets to one person
JIRA_DEFAULT_ASSIGNEE_EMAIL=jitendra.rathod@lsdigital.com

# Or route by issue category
JIRA_CATEGORY_ASSIGNEES=memory:rahul.kadu@lsdigital.com,kubernetes:jitendra.rathod@lsdigital.com,database:jitendra.rathod@lsdigital.com
```

**Slack:** @mention team members so they get notified.

1. In Slack → click member profile → **⋮** → **Copy member ID** (starts with `U`)
2. Add to `.env`:

```env
# Mention everyone on every incident
SLACK_MENTION_USER_IDS=U01234567,U76543210

# Or mention different people per category
SLACK_CATEGORY_MENTIONS=memory:U01234567,kubernetes:U76543210,critical:U01234567
```

After updating `.env`, rebuild and restart Docker:

```powershell
docker build -t incident-analysis:mvp .
docker rm -f incident-test
docker run -d --name incident-test -p 8088:8080 --restart unless-stopped --env-file .env incident-analysis:mvp
```


## 7. API Reference

| Method | Endpoint | Description |
|--------|----------|-------------|
| `GET` | `/` | Web UI (upload form) |
| `GET` | `/health` | Health check |
| `POST` | `/api/analyze` | Upload log file (multipart `file`) |
| `GET` | `/api/runs` | List all analysis runs |
| `GET` | `/api/runs/{run_id}` | Get full results for one run |

### Example: Analyze via curl

```powershell
curl -X POST -F "file=@sample_logs/sample_app.log" http://localhost:8088/api/analyze
```

---

## 8. Deployment Architecture

### Local (current)

```
Browser → localhost:8088 → Docker (incident-test) → uploads/ folder
                              ├── Slack webhook
                              └── JIRA REST API
```

### GCP Cloud Run (target)

```
Browser → Cloud Run URL → GCS (logs) + Vertex AI (optional)
                            ├── Slack webhook
                            └── JIRA REST API
```

**Deploy commands:**

```powershell
gcloud config set project YOUR_PROJECT_ID
gsutil mb -l us-central1 gs://incident-logs-YOUR_PROJECT_ID
gcloud artifacts repositories create incident-suite --repository-format=docker --location=us-central1
gcloud builds submit --config cloudbuild.yaml
```

---

## 9. Troubleshooting

| Symptom | Cause | Solution |
|---------|-------|----------|
| Failed to fetch | Docker container stopped | `docker start incident-test` or restart with `--env-file .env` |
| Slack: Skipped | Slack not in `.env` or container not using env file | Set `SLACK_ENABLED=true`, restart with `--env-file .env` |
| JIRA: 0 tickets | JIRA not configured or wrong URL | Use correct `JIRA_BASE_URL`, enable `JIRA_ENABLED=true` |
| JIRA 404 error | Wrong Atlassian site URL | Copy URL from browser (e.g. `lsdigital-team-hy2xhpzs.atlassian.net`) |
| JIRA SSL error | Corporate proxy | Set `JIRA_VERIFY_SSL=false` |
| Credentials in `.env.example` only | App reads `.env`, not `.env.example` | Copy to `.env` |
| No critical tickets | Log has no critical issues | Only `critical` severity creates JIRA tickets |
| LLM not used | `LLM_PROVIDER=mock` | Set `vertex` or `openai` with credentials |

---

## 10. Project Structure

```
app/
├── main.py                 # FastAPI entry point
├── config.py               # Environment settings
├── store.py                # In-memory run history
├── api/routes/analysis.py  # Upload + analyze endpoints
├── agents/
│   ├── log_classifier.py   # Agent 1
│   ├── remediation.py      # Agent 2
│   ├── cookbook.py         # Agent 3
│   ├── notification.py     # Agent 4
│   └── jira_agent.py       # Agent 5
├── graph/workflow.py       # LangGraph orchestrator
├── integrations/
│   ├── slack.py
│   └── jira.py
├── models/schemas.py       # Pydantic data models
└── services/
    ├── llm.py              # Vertex / OpenAI / mock
    └── storage.py          # Local / GCS
static/index.html           # Upload UI
sample_logs/sample_app.log  # Demo log file
Dockerfile                  # Container for Cloud Run
cloudbuild.yaml             # GCP CI/CD
.env                        # Secrets (not in git)
```

---

## 11. Incident Response Workflow (How Teams Use This)

```
1. Outage or alert fires
2. Engineer exports / copies ops logs
3. Uploads log to Incident Analysis Suite
4. Within seconds:
   - Issues classified by severity
   - Fix steps and runbooks generated
   - Team notified on Slack (#first-project)
   - Critical issues tracked in JIRA (KAN project)
5. Engineer follows cookbook steps to resolve
6. Validates using checklist in runbook
7. Closes JIRA ticket when resolved
```

---

## 12. Quick Start Commands

```powershell
# Run locally
cd "D:\VSTS\Multi-agent DevOps Incident Analysis Suite"
docker build -t incident-analysis:mvp .
docker run -d --name incident-test -p 8088:8080 --restart unless-stopped --env-file .env incident-analysis:mvp

# Open UI
start http://localhost:8088

# Health check
curl http://localhost:8088/health
```

---

## 13. Summary

| Question | Answer |
|----------|--------|
| What is the input? | Ops log file (`.log`, `.txt`) |
| What orchestrates agents? | LangGraph sequential pipeline |
| How many agents? | 5 (classifier, remediation, cookbook, Slack, JIRA) |
| When is JIRA used? | Only for **critical** severity issues |
| When is Slack used? | Every successful analysis (if configured) |
| How are fixes determined? | Rule-based templates + optional Vertex AI / OpenAI |
| Where are results shown? | Web UI, Slack channel, JIRA board |

**One-line flow:** Upload log → classify → remediate → runbook → Slack → JIRA (critical) → done.
