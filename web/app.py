import json
import re
from pathlib import Path
from threading import Event
from uuid import uuid4

from fastapi import BackgroundTasks, FastAPI, HTTPException
from fastapi.responses import FileResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, model_validator

from engine.target_resolver import TargetResolver
from core.normalizer import EntityNormalizer
from web.runner import run_investigation
from reports.pdf_report import build_investigation_report, save_investigation_report

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = PROJECT_ROOT / "web"
STATIC_ROOT = WEB_ROOT / "static"
INVESTIGATIONS_ROOT = PROJECT_ROOT / "data" / "investigations"

app = FastAPI(title="Corporate OSINT Tool", docs_url="/api/docs", redoc_url=None)
app.mount("/static", StaticFiles(directory=STATIC_ROOT), name="static")

CANCEL_EVENTS = {}
PROGRESS = {}


class InvestigationRequest(BaseModel):
    organization_name: str | None = None
    registration_number: str | None = None
    domain: str | None = None
    country: str | None = None
    selected_candidates: list[dict] | None = None

    @model_validator(mode="after")
    def validate_input(self):
        if not any((self.organization_name, self.registration_number, self.domain)):
            raise ValueError("Provide at least one identifier.")
        if self.country and self.country.upper() not in ("GB", "NO"):
            raise ValueError("Supported countries are GB and NO.")
        return self


def normalize_domain(value):
    return EntityNormalizer.normalize_primary_domain(value)


def save_progress(investigation_id, progress):
    PROGRESS[investigation_id] = dict(progress)


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB_ROOT / "templates" / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.post("/api/investigations")
def create_investigation(payload: InvestigationRequest, background_tasks: BackgroundTasks):
    domain = normalize_domain(payload.domain)
    candidates = payload.selected_candidates
    warnings = []

    if candidates is None and (payload.organization_name or payload.registration_number):
        candidates, warnings = TargetResolver().resolve(
            name=payload.organization_name or None,
            registration_number=payload.registration_number or None,
            country=payload.country.upper() if payload.country else None
        )
        if len(candidates) > 1:
            return {"status": "selection_required", "candidates": candidates, "warnings": warnings}
        if not candidates and not domain:
            raise HTTPException(status_code=404, detail="No matching organization found. Add a domain or change the search input.")

    candidates = candidates or []
    investigation_id = f"investigation_{uuid4().hex[:12]}"
    target_name = payload.organization_name or payload.registration_number or domain
    cancel_event = Event()
    CANCEL_EVENTS[investigation_id] = cancel_event
    PROGRESS[investigation_id] = {
        "phase": "queued", "current": "Queued for collection",
        "completed_collectors": 0, "entities": 0, "relationships": 0
    }
    background_tasks.add_task(
        run_investigation, investigation_id, target_name, domain, candidates,
        cancel_event, lambda progress: save_progress(investigation_id, progress)
    )
    return {"status": "running", "investigation_id": investigation_id, "warnings": warnings}


@app.post("/api/investigations/{investigation_id}/cancel")
def cancel_investigation(investigation_id: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", investigation_id):
        raise HTTPException(status_code=400, detail="Invalid investigation ID")
    cancel_event = CANCEL_EVENTS.get(investigation_id)
    if cancel_event is None:
        raise HTTPException(status_code=404, detail="No active investigation with this ID.")
    if PROGRESS.get(investigation_id, {}).get("phase") in ("completed", "cancelled", "failed"):
        raise HTTPException(status_code=409, detail="Investigation is no longer running.")
    cancel_event.set()
    return {"status": "cancellation_requested", "investigation_id": investigation_id}


@app.get("/api/investigations")
def list_investigations():
    INVESTIGATIONS_ROOT.mkdir(parents=True, exist_ok=True)
    results = []
    for file_path in sorted(INVESTIGATIONS_ROOT.glob("*.json"), key=lambda item: item.stat().st_mtime, reverse=True):
        try:
            with file_path.open("r", encoding="utf-8") as file:
                data = json.load(file)
            results.append({
                "id": data.get("id", file_path.stem), "target": data.get("target", file_path.stem),
                "created_at": data.get("created_at"), "status": data.get("status", "unknown"),
                "entity_count": len(data.get("entities", {})),
                "relationship_count": len(data.get("relationships", {}))
            })
        except (OSError, json.JSONDecodeError, TypeError):
            continue
    return results


@app.get("/api/investigations/{investigation_id}")
def get_investigation(investigation_id: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", investigation_id):
        raise HTTPException(status_code=400, detail="Invalid investigation ID")
    file_path = (INVESTIGATIONS_ROOT / f"{investigation_id}.json").resolve()
    if file_path.parent != INVESTIGATIONS_ROOT.resolve():
        raise HTTPException(status_code=400, detail="Invalid investigation path")
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Investigation not found")
    try:
        with file_path.open("r", encoding="utf-8") as file:
            data = json.load(file)
            data["progress"] = PROGRESS.get(investigation_id, {})
            return data
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=500, detail="Investigation file contains invalid JSON") from error


@app.get("/api/investigations/{investigation_id}/report")
def download_investigation_report(investigation_id: str):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,128}", investigation_id):
        raise HTTPException(status_code=400, detail="Invalid investigation ID")
    file_path = (INVESTIGATIONS_ROOT / f"{investigation_id}.json").resolve()
    if file_path.parent != INVESTIGATIONS_ROOT.resolve():
        raise HTTPException(status_code=400, detail="Invalid investigation path")
    if not file_path.is_file():
        raise HTTPException(status_code=404, detail="Investigation not found")
    try:
        with file_path.open("r", encoding="utf-8") as file:
            investigation = json.load(file)
    except json.JSONDecodeError as error:
        raise HTTPException(status_code=500, detail="Investigation file contains invalid JSON") from error

    if investigation.get("status") == "running":
        raise HTTPException(status_code=409, detail="Wait until collection has finished before generating the report.")

    report_path = PROJECT_ROOT / "data" / "reports" / f"{investigation_id}.pdf"
    if report_path.is_file():
        pdf = report_path.read_bytes()
    else:
        pdf = build_investigation_report(investigation)
        report_path.parent.mkdir(parents=True, exist_ok=True)
        report_path.write_bytes(pdf)
    safe_target = re.sub(r"[^A-Za-z0-9._-]+", "_", str(investigation.get("target") or "investigation")).strip("._")
    filename = f"corporate_osint_report_{safe_target or 'investigation'}.pdf"
    return Response(
        content=pdf,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'}
    )


@app.get("/api/theme")
def get_theme_config():
    with (STATIC_ROOT / "config" / "theme.json").open("r", encoding="utf-8") as file:
        return json.load(file)
