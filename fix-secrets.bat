@echo off
setlocal EnableExtensions

REM Re-upload Secret Manager values from .env without Windows CRLF corruption.

set "PROJECT_ID=quarkassist"
cd /d "%~dp0"

if not exist ".env" (
    echo ERROR: .env not found.
    exit /b 1
)

echo Updating GCP secrets from .env (project: %PROJECT_ID%)...

powershell -NoProfile -Command ^
  "$envFile = Join-Path (Get-Location) '.env';" ^
  "function Get-Val($k) { (Get-Content $envFile | Where-Object { $_ -match ('^' + $k + '=') }) -replace ('^' + $k + '='),'' | Select-Object -First 1 };" ^
  "$map = @{ 'openai-api-key'='OPENAI_API_KEY'; 'slack-webhook-url'='SLACK_WEBHOOK_URL'; 'jira-api-token'='JIRA_API_TOKEN' };" ^
  "foreach ($secret in $map.Keys) {" ^
  "  $val = (Get-Val $map[$secret]).Trim();" ^
  "  if (-not $val) { Write-Host \"SKIP $secret (empty in .env)\"; continue };" ^
  "  $tmp = Join-Path $env:TEMP ($secret + '.txt');" ^
  "  [System.IO.File]::WriteAllText($tmp, $val, (New-Object System.Text.UTF8Encoding $false));" ^
  "  gcloud secrets versions add $secret --project=%PROJECT_ID% --data-file=$tmp | Out-Null;" ^
  "  Remove-Item $tmp -Force;" ^
  "  Write-Host \"Updated $secret (len=$($val.Length))\";" ^
  "}"

echo.
echo Done. Redeploy Cloud Run to pick up new secret versions:
echo   deploy.bat
echo.
exit /b 0
