import json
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
        temp_path = file_path.with_suffix(".tmp")

        data = asdict(investigation)

        with open(temp_path, "w", encoding="utf-8") as file:
            json.dump(data, file, ensure_ascii=False, indent=4)

        temp_path.replace(file_path)

        return file_path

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
            status=data.get("status", "created"),
            created_at=data["created_at"]
        )

        return investigation