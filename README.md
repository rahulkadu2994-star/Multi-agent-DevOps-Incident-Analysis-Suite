# Multi-agent DevOps Incident Analysis Suite

LangGraph-powered incident analysis: upload ops logs, run 5 collaborating agents, get remediations + cookbooks, notify Slack, create JIRA tickets for critical issues.

## 1-Day MVP — What's included

| Agent | Status |
|-------|--------|
| Log reader / classifier | ✅ Rule-based parser + category detection |
| Remediation | ✅ Template + optional LLM enrichment |
| Cookbook synthesizer | ✅ Checklists per issue |
| Notification (Slack) | ✅ Webhook integration |
| JIRA ticket | ✅ REST API for critical issues |
| LangGraph orchestrator | ✅ Sequential pipeline |

Works **without API keys** in `LLM_PROVIDER=mock` mode for demos.

## Quick start (local — 15 min)

**Recommended on Windows:** use Docker (Python 3.14 local installs may fail).

```powershell
cd "D:\VSTS\Multi-agent DevOps Incident Analysis Suite"
docker build -t incident-analysis:mvp .
docker run -d --name incident-test -p 8088:8080 incident-analysis:mvp
```

Open http://localhost:8088 and upload `sample_logs/sample_app.log`.

**Alternative — Python 3.11 venv:**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --reload --port 8088
```

## API

- `POST /api/analyze` — upload log file (multipart)
- `GET /api/runs` — list runs
- `GET /api/runs/{run_id}` — full results
- `GET /health` — health check

## Enable Slack

```env
SLACK_ENABLED=true
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/XXX/YYY/ZZZ
```

## Enable JIRA (critical issues only)

```env
JIRA_ENABLED=true
JIRA_BASE_URL=https://your-domain.atlassian.net
JIRA_EMAIL=you@company.com
JIRA_API_TOKEN=your-token
JIRA_PROJECT_KEY=OPS
```

## Enable Vertex AI on GCP

```env
LLM_PROVIDER=vertex
GCP_PROJECT_ID=your-project-id
```

## Deploy to GCP Cloud Run

See **[DEPLOYMENT.md](DEPLOYMENT.md)** for the full guide (local Docker, GCP setup, secrets, Cloud Run, troubleshooting).

Quick deploy:

```powershell
.\fix-secrets.bat
.\deploy.bat v6
```

Production URL: https://incident-analysis-995858349076.us-central1.run.app

## 1-Day schedule

| Time | Task |
|------|------|
| **Hour 1** | GCP project, enable APIs, clone/run locally |
| **Hour 2** | Test sample log, verify all 5 agents in UI trace |
| **Hour 3** | Configure Slack webhook, re-test |
| **Hour 4** | Configure JIRA sandbox, test critical ticket creation |
| **Hour 5** | Switch `LLM_PROVIDER=vertex` or `openai`, compare output |
| **Hour 6** | Docker build, deploy to Cloud Run |
| **Hour 7** | GCS bucket + env vars on Cloud Run |
| **Hour 8** | Demo rehearsal with stakeholders |

## Architecture

```
Upload → Log Classifier → Remediation → Cookbook → Slack → JIRA → Results
         (LangGraph orchestrator)
```

## Project structure

```
app/
  agents/          # 5 agent modules
  graph/           # LangGraph workflow
  integrations/    # Slack, JIRA
  api/routes/      # REST endpoints
  services/        # LLM, storage
static/            # Upload UI
sample_logs/       # Demo log file
```
