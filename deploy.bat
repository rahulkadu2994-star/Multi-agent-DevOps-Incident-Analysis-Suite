@echo off
setlocal EnableExtensions

REM ============================================================================
REM  Deploy Multi-agent DevOps Incident Analysis Suite to GCP Cloud Run
REM  Build locally -> push to Artifact Registry -> gcloud run deploy
REM
REM  Usage:
REM    deploy.bat              (uses tag "v1")
REM    deploy.bat v2           (custom image tag)
REM ============================================================================

set "PROJECT_ID=quarkassist"
set "REGION=us-central1"
set "SERVICE_NAME=incident-analysis"
set "REPO=incident-suite"
set "IMAGE_NAME=incident-analysis"
set "TAG=%~1"
if "%TAG%"=="" set "TAG=v1"

set "REGISTRY=%REGION%-docker.pkg.dev"
set "IMAGE=%REGISTRY%/%PROJECT_ID%/%REPO%/%IMAGE_NAME%:%TAG%"

cd /d "%~dp0"

echo.
echo === GCP Cloud Run Deploy ===
echo Project : %PROJECT_ID%
echo Region  : %REGION%
echo Service : %SERVICE_NAME%
echo Image   : %IMAGE%
echo.

where gcloud >nul 2>&1
if errorlevel 1 (
    echo ERROR: gcloud CLI not found. Install Google Cloud SDK and retry.
    exit /b 1
)

where docker >nul 2>&1
if errorlevel 1 (
    echo ERROR: Docker not found. Start Docker Desktop and retry.
    exit /b 1
)

if not exist "Dockerfile" (
    echo ERROR: Dockerfile not found. Run this script from the project root.
    exit /b 1
)

if not exist "cloudrun-env.yaml" (
    echo ERROR: cloudrun-env.yaml not found.
    exit /b 1
)

echo [1/5] Setting gcloud project...
gcloud config set project %PROJECT_ID%
if errorlevel 1 goto :failed

echo [2/5] Configuring Docker for Artifact Registry...
gcloud auth configure-docker %REGISTRY% --quiet
if errorlevel 1 goto :failed

echo [3/5] Building Docker image...
docker build -t %IMAGE% .
if errorlevel 1 goto :failed

echo [4/5] Pushing image to Artifact Registry...
docker push %IMAGE%
if errorlevel 1 goto :failed

echo [5/5] Deploying to Cloud Run...
gcloud run deploy %SERVICE_NAME% ^
  --image %IMAGE% ^
  --region %REGION% ^
  --platform managed ^
  --allow-unauthenticated ^
  --memory 2Gi ^
  --timeout 300 ^
  --env-vars-file cloudrun-env.yaml ^
  --set-secrets="OPENAI_API_KEY=openai-api-key:latest,SLACK_WEBHOOK_URL=slack-webhook-url:latest,JIRA_API_TOKEN=jira-api-token:latest" ^
  --project %PROJECT_ID%
if errorlevel 1 goto :failed

echo.
echo === Deploy complete ===
gcloud run services describe %SERVICE_NAME% --region %REGION% --project %PROJECT_ID% --format="value(status.url)"
echo.
echo If public access fails (org policy), grant invoker to your user:
echo   gcloud run services add-iam-policy-binding %SERVICE_NAME% --region=%REGION% --member=user:YOUR_EMAIL --role=roles/run.invoker --project=%PROJECT_ID%
echo.
exit /b 0

:failed
echo.
echo ERROR: Deploy failed at step above. Fix the issue and re-run deploy.bat
exit /b 1
