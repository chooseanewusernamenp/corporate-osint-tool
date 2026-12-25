import json
import os
import tempfile
import time
from pathlib import Path
from dataclasses import asdict

from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence
from core.investigation import Investigation


class JSONStorage:

    def __init__(self, directory="data/investigations"):
        self.directory = Path(directory)
        self.directory.mkdir(parents=True, exist_ok=True)

    def save(self, investigation: Investigation):
        file_path = self.directory / f"{investigation.id}.json"
        data = asdict(investigation)
        temp_path = None

        try:
            # A unique temporary file prevents overlapping saves from sharing
            # the same .tmp path. Keeping it in the destination directory
            # also ensures os.replace stays on the same filesystem.
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.directory,
                prefix=f".{investigation.id}.",
                suffix=".tmp",
                delete=False
            ) as file:
                temp_path = Path(file.name)
                json.dump(data, file, ensure_ascii=False, indent=4)
                file.flush()
                os.fsync(file.fileno())

            # Windows may briefly deny replacement while another process
            # (for example, the API reader or antivirus) has the JSON open.
            # Retry transient sharing/permission errors instead of failing
            # the entire investigation immediately.
            delay = 0.1
            for attempt in range(8):
                try:
                    os.replace(temp_path, file_path)
                    temp_path = None
                    break
                except PermissionError:
                    if attempt == 7:
                        raise
                    time.sleep(delay)
                    delay = min(delay * 2, 1.0)

            return file_path
        finally:
            if temp_path is not None:
                try:
                    temp_path.unlink(missing_ok=True)
                except OSError:
                    pass

    def load(self, investigation_id: str) -> Investigation:
        file_path = self.directory / f"{investigation_id}.json"

        if not file_path.exists():
            raise FileNotFoundError(
                f"Investigation {investigation_id} not found"
            )

        with open(file_path, "r", encoding="utf-8") as file:
            data = json.load(file)

        entities = {}

        for entity_id, entity_data in data["entities"].items():
            evidence = [
                Evidence(**item)
                for item in entity_data.get("evidence", [])
            ]

            entity = Entity(
                id=entity_data["id"],
                type=entity_data["type"],
                name=entity_data["name"],
                attributes=entity_data.get("attributes", {}),
                extensions=entity_data.get("extensions", {}),
                evidence=evidence,
                depth=entity_data.get("depth", 0)
            )
            entities[entity_id] = entity

        relationships = {}

        for relation_id, relation_data in data["relationships"].items():
            evidence = [
                Evidence(**item)
                for item in relation_data.get("evidence", [])
            ]

            relationship = Relationship(
                id=relation_data["id"],
                source=relation_data["source"],
                target=relation_data["target"],
                type=relation_data["type"],
                attributes=relation_data.get("attributes", {}),
                evidence=evidence
            )

            relationships[relation_id] = relationship

        investigation = Investigation(
            id=data["id"],
            target=data["target"],
            entities=entities,
            relationships=relationships,
            conflicts=data.get("conflicts", []),
            collector_runs=data.get("collector_runs", []),
            status=data.get("status", "created"),
            created_at=data["created_at"]
        )

        return investigation