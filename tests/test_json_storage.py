import json
import os

from core.investigation import Investigation
from storage import json_storage as json_storage_module
from storage.json_storage import JSONStorage


def test_save_and_load_investigation(tmp_path):
    storage = JSONStorage(tmp_path)
    investigation = Investigation(id="investigation_test", target="Example Ltd")
    investigation.collector_runs.append({
        "collector": "CertificateCollector",
        "status": "warning",
        "errors": [],
        "warnings": ["crt.sh returned no certificate records"],
    })

    saved_path = storage.save(investigation)

    assert saved_path.exists()
    with saved_path.open("r", encoding="utf-8") as file:
        data = json.load(file)
    assert data["target"] == "Example Ltd"

    loaded = storage.load("investigation_test")
    assert loaded.id == investigation.id
    assert loaded.target == investigation.target
    assert loaded.collector_runs == investigation.collector_runs


def test_save_retries_temporary_windows_permission_error(tmp_path, monkeypatch):
    storage = JSONStorage(tmp_path)
    investigation = Investigation(id="investigation_retry", target="Example Ltd")
    real_replace = os.replace
    calls = {"count": 0}

    def flaky_replace(source, destination):
        calls["count"] += 1
        if calls["count"] < 3:
            raise PermissionError(5, "Access is denied")
        return real_replace(source, destination)

    monkeypatch.setattr(json_storage_module.os, "replace", flaky_replace)

    saved_path = storage.save(investigation)

    assert calls["count"] == 3
    assert saved_path.exists()
    assert not list(tmp_path.glob("*.tmp"))
    assert not list(tmp_path.glob(".*.tmp"))
