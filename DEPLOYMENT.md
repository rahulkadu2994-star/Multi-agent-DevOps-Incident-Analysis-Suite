# Deployment Guide — Multi-agent DevOps Incident Analysis Suite

This document covers **local Docker deployment** and **GCP Cloud Run production deployment** for the Incident Analysis Suite.

---

## Table of Contents

1. [Deployment Overview](#1-deployment-overview)
2. [Prerequisites](#2-prerequisites)
3. [Local Deployment (Docker)](#3-local-deployment-docker)
4. [GCP One-Time Setup](#4-gcp-one-time-setup)
5. [Configure Secrets](#5-configure-secrets)
6. [Deploy to Cloud Run](#6-deploy-to-cloud-run)
7. [Post-Deploy Verification](#7-post-deploy-verification)
8. [Re-Deploy / Updates](#8-re-deploy--updates)
9. [Environment Variables Reference](#9-environment-variables-reference)
10. [Troubleshooting](#10-troubleshooting)

---

## 1. Deployment Overview

```
┌─────────────┐     docker build/push      ┌──────────────────────────────┐
│  Developer  │ ─────────────────────────▶ │ Artifact Registry (GCP)      │
│  Machine    │                            │ us-central1-docker.pkg.dev   │
└─────────────┘                            └──────────────┬───────────────┘
                                                          │
                                                          ▼
                                               ┌──────────────────────┐
                                               │ Cloud Run            │
                                               │ incident-analysis    │
                                               └──────────┬───────────┘
                                                          │
                    ┌─────────────────────────────────────┼─────────────────────────┐
                    ▼                                     ▼                         ▼
            Secret Manager                          GCS Bucket                  OpenRouter
         (API keys, tokens)                   (incident-logs-quarkassist)        (LLM)
                    │                                     │
                    └────────────── Slack / JIRA ─────────┘
```

| Environment | URL / Access | Storage |
|-------------|--------------|---------|
| **Local** | http://localhost:8088 | `uploads/` folder in container |
| **GCP (quarkassist)** | https://incident-analysis-995858349076.us-central1.run.app | GCS bucket `incident-logs-quarkassist` |

**Deployment method:** Build Docker image **locally** → push to **Artifact Registry** → `gcloud run deploy`  
(Cloud Build is optional; `deploy.bat` does not use it.)

---

## 2. Prerequisites

### Tools

| Tool | Purpose |
|------|---------|
| [Docker Desktop](https://www.docker.com/products/docker-desktop/) | Build and run containers |
| [Google Cloud SDK (`gcloud`)](https://cloud.google.com/sdk/docs/install) | Deploy to Cloud Run |
| PowerShell or CMD | Run batch scripts on Windows |

### GCP access

```powershell
gcloud auth login
gcloud auth application-default login
gcloud config set project quarkassist
```

### Required APIs (one-time per project)

```powershell
gcloud services enable `
  run.googleapis.com `
  artifactregistry.googleapis.com `
  storage.googleapis.com `
  secretmanager.googleapis.com `
  --project=quarkassist
```

---

## 3. Local Deployment (Docker)

### Step 1 — Configure `.env`

Copy and edit environment variables (never commit `.env` to git):

```powershell
cd "D:\VSTS\Multi-agent DevOps Incident Analysis Suite"
copy .env.example .env   # if .env does not exist
```

Minimum for full demo (Slack + JIRA + AI):

```env
LLM_PROVIDER=openai
OPENAI_API_KEY=sk-or-v1-...
OPENAI_API_BASE=https://openrouter.ai/api/v1
OPENAI_MODEL=openai/gpt-4o-mini

SLACK_ENABLED=true
SLACK_WEBHOOK_URL=https://hooks.slack.com/services/...

JIRA_ENABLED=true
JIRA_BASE_URL=https://your-domain.atlassian.net
JIRA_EMAIL=you@company.com
JIRA_API_TOKEN=your-atlassian-api-token
JIRA_PROJECT_KEY=KAN
JIRA_VERIFY_SSL=false
```

### Step 2 — Build and run

```powershell
docker build -t incident-analysis:mvp .

docker stop incident-test 2>$null
docker rm incident-test 2>$null

docker run -d --name incident-test -p 8088:8080 --env-file .env incident-analysis:mvp
```

### Step 3 — Verify

| Check | Command / Action |
|-------|------------------|
| Health | http://localhost:8088/health |
| Dashboard | http://localhost:8088 |
| Sample log | Upload `sample_logs/sample_app.log` or `sample_logs/sample_infra.log` |

### Useful Docker commands

```powershell
docker logs incident-test -f          # View logs
docker restart incident-test          # Restart container
docker exec -it incident-test bash    # Shell inside container
```

---

## 4. GCP One-Time Setup

These steps were completed for project **`quarkassist`**. Run once for a new GCP project.

### 4.1 Artifact Registry

```powershell
gcloud artifacts repositories create incident-suite `
  --repository-format=docker `
  --location=us-central1 `
  --project=quarkassist
```

**Image path:**

```
us-central1-docker.pkg.dev/quarkassist/incident-suite/incident-analysis:<TAG>
```

### 4.2 GCS bucket (log storage)

```powershell
gsutil mb -l us-central1 gs://incident-logs-quarkassist
```

### 4.3 Secret Manager — create secrets (first time only)

```powershell
# Create empty secrets first, then add values via fix-secrets.bat (recommended on Windows)
gcloud secrets create openai-api-key --replication-policy=automatic --project=quarkassist
gcloud secrets create slack-webhook-url --replication-policy=automatic --project=quarkassist
gcloud secrets create jira-api-token --replication-policy=automatic --project=quarkassist
```

### 4.4 IAM — Cloud Run service account

```powershell
$PROJECT = "quarkassist"
$NUM = gcloud projects describe $PROJECT --format="value(projectNumber)"
$SA = "$NUM-compute@developer.gserviceaccount.com"

# Secret access
foreach ($secret in @("openai-api-key","slack-webhook-url","jira-api-token")) {
  gcloud secrets add-iam-policy-binding $secret `
    --project=$PROJECT `
    --member="serviceAccount:$SA" `
    --role="roles/secretmanager.secretAccessor"
}

# GCS log uploads
gsutil iam ch "serviceAccount:${SA}:objectAdmin" gs://incident-logs-quarkassist
```

### 4.5 Non-secret env vars — `cloudrun-env.yaml`

Non-sensitive settings are in `cloudrun-env.yaml` (committed to repo). Edit this file for JIRA rules, Slack mentions, LLM model, etc., then redeploy.

---

## 5. Configure Secrets

Secrets are **not** stored in `cloudrun-env.yaml`. They live in **GCP Secret Manager** and are mounted at runtime.

| Secret name | Env var in Cloud Run |
|-------------|----------------------|
| `openai-api-key` | `OPENAI_API_KEY` |
| `slack-webhook-url` | `SLACK_WEBHOOK_URL` |
| `jira-api-token` | `JIRA_API_TOKEN` |

### Recommended — use `fix-secrets.bat` (Windows)

Reads values from local `.env` and uploads **without** Windows `\r\n` corruption:

```powershell
.\fix-secrets.bat
```

### Manual upload (Linux / macOS)

```bash
echo -n "YOUR_TOKEN" | gcloud secrets versions add openai-api-key --data-file=- --project=quarkassist
echo -n "YOUR_WEBHOOK" | gcloud secrets versions add slack-webhook-url --data-file=- --project=quarkassist
echo -n "YOUR_JIRA_TOKEN" | gcloud secrets versions add jira-api-token --data-file=- --project=quarkassist
```

> **Important:** On Windows, do **not** pipe secrets with `Get-Content | gcloud` — trailing `\r` breaks Slack URLs and JIRA auth (0 tickets created).

---

## 6. Deploy to Cloud Run

### Option A — `deploy.bat` (recommended)

```powershell
cd "D:\VSTS\Multi-agent DevOps Incident Analysis Suite"

# 1. Update secrets from .env
.\fix-secrets.bat

# 2. Build, push, deploy (default tag: v1)
.\deploy.bat

# Or with custom tag:
.\deploy.bat v6
```

**What `deploy.bat` does:**

1. Sets gcloud project to `quarkassist`
2. Configures Docker auth for Artifact Registry
3. Builds image from `Dockerfile`
4. Pushes to `us-central1-docker.pkg.dev/quarkassist/incident-suite/incident-analysis:<TAG>`
5. Deploys to Cloud Run with `cloudrun-env.yaml` + Secret Manager bindings

### Option B — Manual PowerShell (if `deploy.bat` stops early)

Run from **CMD** or use this PowerShell one-liner:

```powershell
cd "D:\VSTS\Multi-agent DevOps Incident Analysis Suite"
$TAG = "v6"
$IMAGE = "us-central1-docker.pkg.dev/quarkassist/incident-suite/incident-analysis:$TAG"

gcloud auth configure-docker us-central1-docker.pkg.dev --quiet
docker build -t $IMAGE .
docker push $IMAGE

gcloud run deploy incident-analysis `
  --image $IMAGE `
  --region us-central1 `
  --platform managed `
  --allow-unauthenticated `
  --memory 2Gi `
  --timeout 300 `
  --env-vars-file cloudrun-env.yaml `
  --set-secrets="OPENAI_API_KEY=openai-api-key:latest,SLACK_WEBHOOK_URL=slack-webhook-url:latest,JIRA_API_TOKEN=jira-api-token:latest" `
  --project quarkassist
```

> **PowerShell note:** Always quote `--set-secrets="..."` — unquoted commas break the deploy command.

### Cloud Run settings

| Setting | Value |
|---------|-------|
| Service name | `incident-analysis` |
| Region | `us-central1` |
| Memory | 2 GiB |
| Timeout | 300 s (5 min — needed for LLM calls) |
| Port | 8080 |

---

## 7. Post-Deploy Verification

### 7.1 Get service URL

```powershell
gcloud run services describe incident-analysis `
  --region us-central1 `
  --project quarkassist `
  --format="value(status.url)"
```

**Current URL:** https://incident-analysis-995858349076.us-central1.run.app

### 7.2 Health check

```powershell
curl https://incident-analysis-995858349076.us-central1.run.app/health
```

Expected: `{"status":"ok","app":"Multi-agent DevOps Incident Analysis Suite"}`

### 7.3 Functional test

1. Open the Cloud Run URL in a browser
2. Upload `sample_logs/sample_app.log`
3. Confirm dashboard shows:
   - 6 issues, 2 critical
   - 5 agents completed (green pipeline)
   - Slack posted, 3 JIRA tickets
4. Click **Pie Chart** and **Download JSON**

### 7.4 Check logs

```powershell
gcloud run services logs read incident-analysis `
  --region=us-central1 `
  --project=quarkassist `
  --limit=50
```

---

## 8. Re-Deploy / Updates

| Change type | Action |
|-------------|--------|
| Code / UI / Dockerfile | `.\deploy.bat v<N>` |
| `.env` secrets only | `.\fix-secrets.bat` then redeploy |
| `cloudrun-env.yaml` only | Redeploy (no rebuild needed if image unchanged) |
| Local test before GCP | Docker commands in [Section 3](#3-local-deployment-docker) |

**Typical release flow:**

```powershell
# Test locally
docker build -t incident-analysis:mvp .
docker stop incident-test; docker rm incident-test
docker run -d --name incident-test -p 8088:8080 --env-file .env incident-analysis:mvp

# Deploy to GCP
.\fix-secrets.bat
.\deploy.bat v7
```

---

## 9. Environment Variables Reference

### Secrets (Secret Manager → Cloud Run)

| Variable | Description |
|----------|-------------|
| `OPENAI_API_KEY` | OpenRouter or OpenAI API key |
| `SLACK_WEBHOOK_URL` | Slack incoming webhook URL |
| `JIRA_API_TOKEN` | Atlassian API token |

### Non-secrets (`cloudrun-env.yaml`)

| Variable | Example | Description |
|----------|---------|-------------|
| `STORAGE_BACKEND` | `gcs` | `local` or `gcs` |
| `GCS_BUCKET` | `incident-logs-quarkassist` | Bucket for uploaded logs |
| `GCP_PROJECT_ID` | `quarkassist` | GCP project |
| `LLM_PROVIDER` | `openai` | `mock`, `openai`, or `vertex` |
| `OPENAI_API_BASE` | `https://openrouter.ai/api/v1` | OpenRouter base URL |
| `OPENAI_MODEL` | `openai/gpt-4o-mini` | LLM model |
| `SLACK_ENABLED` | `true` | Enable Slack agent |
| `JIRA_ENABLED` | `true` | Enable JIRA agent |
| `JIRA_BASE_URL` | `https://....atlassian.net` | JIRA site URL |
| `JIRA_EMAIL` | `you@company.com` | JIRA API user email |
| `JIRA_PROJECT_KEY` | `KAN` | JIRA project key |
| `JIRA_VERIFY_SSL` | `false` | Set `false` if corporate proxy breaks SSL |
| `JIRA_TICKET_CATEGORIES` | `memory,kubernetes,database` | Categories that get JIRA tickets |
| `JIRA_CATEGORY_ASSIGNEES` | `memory:user@...,kubernetes:user@...` | Per-category assignees |
| `SLACK_MENTION_USER_IDS` | `U0AMJK37VHT` | Slack user IDs to @mention |

---

## 10. Troubleshooting

### JIRA shows 0 tickets on Cloud Run (works locally)

**Cause:** Secret uploaded with Windows `\r` line ending, or wrong JIRA URL.  
**Fix:**

```powershell
.\fix-secrets.bat
.\deploy.bat v<N>
```

Verify `JIRA_BASE_URL` in `cloudrun-env.yaml` matches your real Atlassian site (not a placeholder URL).

### Slack error: `Invalid non-printable ASCII character '\r' in URL`

**Cause:** Same CRLF secret issue.  
**Fix:** Run `fix-secrets.bat` and redeploy.

### Cloud Run returns 403 Forbidden

**Cause:** Organization policy blocks `allUsers` public access.  
**Fix:** Grant invoker to your user:

```powershell
gcloud run services add-iam-policy-binding incident-analysis `
  --region=us-central1 `
  --member=user:YOUR_EMAIL@company.com `
  --role=roles/run.invoker `
  --project=quarkassist
```

### Analysis times out

**Cause:** LLM calls take 15–45 seconds; default Cloud Run timeout may be too low.  
**Fix:** Deploy with `--timeout 300` (already set in `deploy.bat`).

### `deploy.bat` stops after step 1

**Cause:** Known issue when run from some PowerShell contexts.  
**Fix:** Run from **CMD**, or use [Option B — Manual PowerShell](#option-b--manual-powershell-if-deploybat-stops-early).

### Container stopped locally — connection refused

```powershell
docker ps -a --filter name=incident-test
docker start incident-test
# Or recreate:
docker run -d --name incident-test -p 8088:8080 --env-file .env incident-analysis:mvp
```

### Pie chart modal opens on page load

**Fixed in v5+.** Rebuild and redeploy if you still see it.

---

## Quick Reference — Files

| File | Purpose |
|------|---------|
| `Dockerfile` | Container image definition |
| `deploy.bat` | Build → push → Cloud Run deploy |
| `fix-secrets.bat` | Upload secrets from `.env` to Secret Manager |
| `cloudrun-env.yaml` | Non-secret env vars for Cloud Run |
| `.env` | Local secrets (never commit) |
| `static/index.html` | Dashboard UI |
| `sample_logs/sample_app.log` | Demo log — e-commerce scenario |
| `sample_logs/sample_infra.log` | Demo log — infra/platform scenario |

---

## Support checklist before demo

- [ ] Local Docker works with `.env`
- [ ] `fix-secrets.bat` run before GCP deploy
- [ ] Cloud Run URL loads dashboard
- [ ] Sample log analysis completes in under 60 s
- [ ] Slack message appears in channel
- [ ] JIRA tickets created in project `KAN`
- [ ] Pie chart and JSON download work

---

*Last updated: July 2026 — Project: `quarkassist`, Service: `incident-analysis`, Region: `us-central1`*
