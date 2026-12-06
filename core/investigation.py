
from dataclasses import dataclass, field
from datetime import datetime, timezone

from core.entity import Entity
from core.relationship import Relationship


@dataclass
class Investigation:

    id: str
    target: str

    entities: dict[str, Entity] = field(default_factory=dict)
    relationships: dict[str, Relationship] = field(default_factory=dict)

    status: str = "created"
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    def add_entity(self, entity: Entity):

        if entity.id not in self.entities:
            self.entities[entity.id] = entity
            return entity

        existing = self.entities[entity.id]

        # Merge attributes without discarding roles discovered through
        # another company or registry response.
        existing.name = entity.name

        incoming_attributes = dict(entity.attributes)
        existing_roles = existing.attributes.get("roles", [])
        incoming_roles = incoming_attributes.pop("roles", [])

        if existing_roles or incoming_roles:
            existing.attributes["roles"] = list(dict.fromkeys(
                [*existing_roles, *incoming_roles]
            ))

        existing_role_status = existing.attributes.get("role_status", {})
        incoming_role_status = incoming_attributes.pop("role_status", {})

        if existing_role_status or incoming_role_status:
            existing.attributes["role_status"] = {
                **existing_role_status,
                **incoming_role_status
            }

        existing_appointments = existing.attributes.get("appointments", [])
        incoming_appointments = incoming_attributes.pop("appointments", [])

        if existing_appointments or incoming_appointments:
            existing.attributes["appointments"] = (
                existing_appointments + [
                    item for item in incoming_appointments
                    if item not in existing_appointments
                ]
            )

        existing.attributes.update(incoming_attributes)

        incoming_extensions = dict(entity.extensions)
        existing_historical_names = existing.extensions.get(
            "historical_names", []
        )
        incoming_historical_names = incoming_extensions.pop(
            "historical_names", []
        )

        if existing_historical_names or incoming_historical_names:
            merged_names = existing_historical_names + [
                item for item in incoming_historical_names
                if item not in existing_historical_names
            ]
            existing.extensions["historical_names"] = merged_names

        existing.extensions.update(incoming_extensions)

        # Merge evidence without duplicates
        known_evidence = {
            (item.source, item.method, item.url)
            for item in existing.evidence
        }

        for evidence in entity.evidence:
            key = (evidence.source, evidence.method, evidence.url)

            if key not in known_evidence:
                existing.evidence.append(evidence)
                known_evidence.add(key)

        # Preserve minimum discovery depth
        existing.depth = min(existing.depth, entity.depth)

        return existing

    def add_relationship(self, relationship: Relationship):

        if relationship.source not in self.entities:
            raise ValueError("Source entity does not exist")

        if relationship.target not in self.entities:
            raise ValueError("Target entity does not exist")

        if relationship.id not in self.relationships:
            self.relationships[relationship.id] = relationship

        return self.relationships[relationship.id]
