from dataclasses import dataclass, field
from datetime import datetime, timezone

from core.entity import Entity
from core.relationship import Relationship
from core.normalizer import EntityNormalizer


@dataclass
class Investigation:

    id: str
    target: str

    entities: dict[str, Entity] = field(default_factory=dict)
    relationships: dict[str, Relationship] = field(default_factory=dict)
    conflicts: list[dict] = field(default_factory=list)
    collector_runs: list[dict] = field(default_factory=list)

    status: str = "created"
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat()
    )

    @staticmethod
    def _is_empty(value):
        return value is None or value == "" or value == [] or value == {}

    @staticmethod
    def _evidence_summary(evidence):
        return [
            {
                "source": item.source,
                "method": item.method,
                "url": item.url,
            }
            for item in evidence
        ]

    def _record_conflict(
        self,
        entity_id,
        field_name,
        existing_value,
        incoming_value,
        evidence=None,
        kind="attribute_conflict",
    ):
        conflict = {
            "kind": kind,
            "entity_id": entity_id,
            "field": field_name,
            "existing_value": existing_value,
            "incoming_value": incoming_value,
            "incoming_evidence": self._evidence_summary(evidence or []),
        }

        if conflict not in self.conflicts:
            self.conflicts.append(conflict)

    def _merge_mapping(
        self,
        entity_id,
        field_prefix,
        existing_mapping,
        incoming_mapping,
        evidence,
    ):
        for key, incoming_value in incoming_mapping.items():
            field_name = f"{field_prefix}.{key}" if field_prefix else key

            if key not in existing_mapping or self._is_empty(existing_mapping[key]):
                if not self._is_empty(incoming_value):
                    existing_mapping[key] = incoming_value
                elif key not in existing_mapping:
                    existing_mapping[key] = incoming_value
                continue

            existing_value = existing_mapping[key]

            if self._is_empty(incoming_value) or existing_value == incoming_value:
                continue

            if isinstance(existing_value, dict) and isinstance(incoming_value, dict):
                self._merge_mapping(
                    entity_id,
                    field_name,
                    existing_value,
                    incoming_value,
                    evidence,
                )
                continue

            if isinstance(existing_value, list) and isinstance(incoming_value, list):
                existing_mapping[key] = existing_value + [
                    item for item in incoming_value
                    if item not in existing_value
                ]
                continue

            self._record_conflict(
                entity_id,
                field_name,
                existing_value,
                incoming_value,
                evidence,
            )

    def add_entity(self, entity: Entity):
        EntityNormalizer.normalize_entity(entity)

        if entity.id not in self.entities:
            self.entities[entity.id] = entity
            return entity

        existing = self.entities[entity.id]
        incoming_evidence = entity.evidence

        if existing.name != entity.name and entity.name:
            self._record_conflict(
                entity.id,
                "name",
                existing.name,
                entity.name,
                incoming_evidence,
            )
            # Keep the latest source-provided name while preserving the old one.
            alternative_names = existing.extensions.setdefault(
                "alternative_names", []
            )
            if existing.name and existing.name not in alternative_names:
                alternative_names.append(existing.name)
            if entity.name not in alternative_names:
                alternative_names.append(entity.name)
            existing.name = entity.name

        incoming_attributes = dict(entity.attributes)

        # Roles and appointments are accumulated rather than overwritten.
        existing_roles = existing.attributes.get("roles", [])
        incoming_roles = incoming_attributes.pop("roles", [])
        if existing_roles or incoming_roles:
            existing.attributes["roles"] = list(dict.fromkeys(
                [*existing_roles, *incoming_roles]
            ))

        existing_appointments = existing.attributes.get("appointments", [])
        incoming_appointments = incoming_attributes.pop("appointments", [])
        if existing_appointments or incoming_appointments:
            existing.attributes["appointments"] = existing_appointments + [
                item for item in incoming_appointments
                if item not in existing_appointments
            ]

        incoming_role_status = incoming_attributes.pop("role_status", {})
        if incoming_role_status:
            current_role_status = existing.attributes.setdefault(
                "role_status", {}
            )
            for role, status in incoming_role_status.items():
                previous_status = current_role_status.get(role)
                if previous_status is None:
                    current_role_status[role] = status
                elif previous_status != status:
                    # Different appointments can legitimately have different
                    # statuses; appointment records retain the individual facts.
                    current_role_status[role] = "mixed"

        self._merge_mapping(
            entity.id,
            "attributes",
            existing.attributes,
            incoming_attributes,
            incoming_evidence,
        )

        incoming_extensions = dict(entity.extensions)
        existing_historical_names = existing.extensions.get(
            "historical_names", []
        )
        incoming_historical_names = incoming_extensions.pop(
            "historical_names", []
        )

        if existing_historical_names or incoming_historical_names:
            existing.extensions["historical_names"] = (
                existing_historical_names + [
                    item for item in incoming_historical_names
                    if item not in existing_historical_names
                ]
            )

        self._merge_mapping(
            entity.id,
            "extensions",
            existing.extensions,
            incoming_extensions,
            incoming_evidence,
        )

        known_evidence = {
            (item.source, item.method, item.url)
            for item in existing.evidence
        }

        for item in incoming_evidence:
            key = (item.source, item.method, item.url)
            if key not in known_evidence:
                existing.evidence.append(item)
                known_evidence.add(key)

        existing.depth = min(existing.depth, entity.depth)
        return existing

    def add_relationship(self, relationship: Relationship):
        if relationship.source not in self.entities:
            raise ValueError("Source entity does not exist")

        if relationship.target not in self.entities:
            raise ValueError("Target entity does not exist")

        existing = self.relationships.get(relationship.id)

        if existing is None:
            self.relationships[relationship.id] = relationship
            return relationship

        if (
            existing.source != relationship.source
            or existing.target != relationship.target
            or existing.type != relationship.type
        ):
            self._record_conflict(
                relationship.id,
                "relationship_identity",
                {
                    "source": existing.source,
                    "target": existing.target,
                    "type": existing.type,
                },
                {
                    "source": relationship.source,
                    "target": relationship.target,
                    "type": relationship.type,
                },
                relationship.evidence,
                kind="relationship_id_conflict",
            )
            return existing

        known_evidence = {
            (item.source, item.method, item.url)
            for item in existing.evidence
        }
        for item in relationship.evidence:
            key = (item.source, item.method, item.url)
            if key not in known_evidence:
                existing.evidence.append(item)
                known_evidence.add(key)

        self._merge_mapping(
            relationship.id,
            "relationship.attributes",
            existing.attributes,
            relationship.attributes,
            relationship.evidence,
        )
        return existing

    def validate_relationships(self):
        """Return structural relationship issues without discarding data."""
        issues = []

        for key, relationship in self.relationships.items():
            if key != relationship.id:
                issues.append(
                    f"Relationship dictionary key does not match ID: {key}"
                )

            if not relationship.type or not relationship.type.strip():
                issues.append(f"Relationship {relationship.id} has no type")

            if relationship.source not in self.entities:
                issues.append(
                    f"Relationship {relationship.id} has missing source: "
                    f"{relationship.source}"
                )

            if relationship.target not in self.entities:
                issues.append(
                    f"Relationship {relationship.id} has missing target: "
                    f"{relationship.target}"
                )

            if relationship.source == relationship.target:
                issues.append(
                    f"Relationship {relationship.id} is a self-reference"
                )

        return issues
