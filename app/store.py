from __future__ import annotations

from app.models.schemas import AnalysisState

_RUNS: dict[str, AnalysisState] = {}


def save_run(analysis: AnalysisState) -> None:
    _RUNS[analysis.run_id] = analysis


def get_run(run_id: str) -> AnalysisState | None:
    return _RUNS.get(run_id)


def list_runs() -> list[dict]:
    return [
        {
            "run_id": r.run_id,
            "filename": r.filename,
            "status": r.status,
            "issue_count": len(r.issues),
            "critical_count": len(r.critical_issue_ids),
        }
        for r in sorted(_RUNS.values(), key=lambda x: x.run_id, reverse=True)
    ]
