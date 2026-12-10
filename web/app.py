import json
import re
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEB_ROOT = PROJECT_ROOT / "web"
STATIC_ROOT = WEB_ROOT / "static"
INVESTIGATIONS_ROOT = PROJECT_ROOT / "data" / "investigations"

app = FastAPI(
    title="Corporate OSINT Tool",
    docs_url="/api/docs",
    redoc_url=None,
)

app.mount("/static", StaticFiles(directory=STATIC_ROOT), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(WEB_ROOT / "templates" / "index.html")


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/investigations")
def list_investigations():
    INVESTIGATIONS_ROOT.mkdir(parents=True, exist_ok=True)
    results = []

    for file_path in sorted(
        INVESTIGATIONS_ROOT.glob("*.json"),
        key=lambda item: item.stat().st_mtime,
        reverse=True,
    ):
        try:
            with file_path.open("r", encoding="utf-8") as file:
                data = json.load(file)

            results.append({
                "id": data.get("id", file_path.stem),
                "target": data.get("target", file_path.stem),
                "created_at": data.get("created_at"),
                "status": data.get("status", "unknown"),
                "entity_count": len(data.get("entities", {})),
                "relationship_count": len(data.get("relationships", {})),
            })
        except (OSError, json.JSONDecodeError, TypeError):
            # A damaged investigation should not prevent other files loading.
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
            return json.load(file)
    except json.JSONDecodeError as error:
        raise HTTPException(
            status_code=500,
            detail="Investigation file contains invalid JSON",
        ) from error


@app.get("/api/theme")
def get_theme_config():
    config_path = STATIC_ROOT / "config" / "theme.json"
    with config_path.open("r", encoding="utf-8") as file:
        return json.load(file)
