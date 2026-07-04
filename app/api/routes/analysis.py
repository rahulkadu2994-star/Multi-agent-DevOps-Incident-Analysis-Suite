from __future__ import annotations

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import JSONResponse

from app.graph.workflow import run_analysis_pipeline
from app.models.schemas import AnalysisResponse, AnalysisState
from app.services.storage import StorageService
from app.store import get_run, list_runs, save_run

router = APIRouter(prefix="/api", tags=["analysis"])
storage = StorageService()


@router.post("/analyze", response_model=AnalysisResponse)
async def analyze_log(file: UploadFile = File(...)):
    if not file.filename:
        raise HTTPException(status_code=400, detail="Filename is required")

    content = await file.read()
    if not content:
        raise HTTPException(status_code=400, detail="Empty file")

    if len(content) > 5 * 1024 * 1024:
        raise HTTPException(status_code=400, detail="File too large (max 5MB for MVP)")

    run_id, uri = storage.save(file.filename, content)
    log_text = storage.read_text(uri)

    analysis = AnalysisState(
        run_id=run_id,
        filename=file.filename,
        log_uri=uri,
        log_content=log_text,
        status="running",
    )

    try:
        analysis = run_analysis_pipeline(analysis)
    except Exception as exc:
        analysis.status = "failed"
        analysis.error = str(exc)
        save_run(analysis)
        raise HTTPException(status_code=500, detail=f"Analysis failed: {exc}") from exc

    save_run(analysis)
    return _to_response(analysis)


@router.get("/runs")
def get_runs():
    return list_runs()


@router.get("/runs/{run_id}", response_model=AnalysisResponse)
def get_run_by_id(run_id: str):
    analysis = get_run(run_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Run not found")
    return _to_response(analysis)


@router.get("/runs/{run_id}/download")
def download_run_json(run_id: str):
    analysis = get_run(run_id)
    if not analysis:
        raise HTTPException(status_code=404, detail="Run not found")
    payload = _to_response(analysis).model_dump(mode="json")
    filename = f"incident-analysis-{run_id}.json"
    return JSONResponse(
        content=payload,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


def _to_response(analysis: AnalysisState) -> AnalysisResponse:
    return AnalysisResponse(
        run_id=analysis.run_id,
        status=analysis.status,
        filename=analysis.filename,
        issue_count=len(analysis.issues),
        critical_count=len(analysis.critical_issue_ids),
        slack_posted=analysis.slack_posted,
        jira_tickets_created=sum(1 for t in analysis.jira_tickets if t.created),
        traces=analysis.traces,
        issues=analysis.issues,
        remediations=analysis.remediations,
        cookbook=analysis.cookbook,
        jira_tickets=analysis.jira_tickets,
    )
