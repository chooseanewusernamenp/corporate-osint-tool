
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

        # Merge attributes
        existing.name = entity.name
        existing.attributes.update(entity.attributes)
        existing.extensions.update(entity.extensions)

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
