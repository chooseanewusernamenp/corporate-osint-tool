
from collections import defaultdict, deque

from core.investigation import Investigation

from collectors.domain_collector import DomainCollector
from collectors.certificate_collector import CertificateCollector
from collectors.email_security_collector import EmailSecurityCollector
from collectors.ip_enrichment_collector import IPEnrichmentCollector

from collectors.organization.organization_router import (
    OrganizationCollectorRouter
)

from collectors.person.person_router import PersonCollectorRouter


class PivotingEngine:

    MAX_DEPTH = 2

    def __init__(self):
        self.collectors = {
            "Organization": [
                OrganizationCollectorRouter(),
                PersonCollectorRouter()
            ],
            "Person": [
                PersonCollectorRouter()
            ],
            "Domain": [
                DomainCollector(),
                EmailSecurityCollector(),
                CertificateCollector()
            ],
            "IP": [
                IPEnrichmentCollector()
            ]
        }

    def run(self, investigation: Investigation):

        queue = deque()
        queued = set()
        processed = set()

        # Add all existing entities eligible for expansion.
        for entity in investigation.entities.values():
            if entity.depth < self.MAX_DEPTH:
                queue.append(entity.id)
                queued.add(entity.id)

        print("\n========== INVESTIGATION STARTED ==========")

        while queue:

            entity_id = queue.popleft()
            entity = investigation.entities[entity_id]

            if entity.depth >= self.MAX_DEPTH:
                continue

            collectors = self.collectors.get(entity.type, [])

            print(
                f"\n[PROCESS] {entity.type}: {entity.name} "
                f"| Depth: {entity.depth}"
            )

            if not collectors:
                print(
                    f"[SKIP] No collectors configured for {entity.type}"
                )
                continue

            for collector in collectors:

                # Certificate transparency is only queried
                # for the original target domain.
                if (
                    isinstance(collector, CertificateCollector)
                    and entity.depth != 0
                ):
                    print(
                        "[SKIP] CertificateCollector: "
                        "restricted to depth 0"
                    )
                    continue

                collector_key = (
                    entity.id,
                    collector.__class__.__name__
                )

                if collector_key in processed:
                    continue

                processed.add(collector_key)

                print(
                    f"[COLLECTOR] {collector.__class__.__name__}"
                )

                try:
                    result = collector.collect(entity)

                except Exception as e:
                    print(
                        f"[ERROR] {collector.__class__.__name__}: {e}"
                    )
                    continue

                # Process discovered entities.
                for discovered in result.entities:

                    is_new = discovered.id not in investigation.entities

                    existing = investigation.add_entity(discovered)

                    if is_new:
                        print(
                            f"[DISCOVERED] {existing.type}: "
                            f"{existing.name} "
                            f"| Depth: {existing.depth}"
                        )

                    # Queue entities only once.
                    if (
                        existing.depth < self.MAX_DEPTH
                        and existing.id not in queued
                    ):
                        queue.append(existing.id)
                        queued.add(existing.id)

                # Process relationships.
                for relationship in result.relationships:

                    is_new = relationship.id not in investigation.relationships
                    investigation.add_relationship(relationship)

                    if is_new:
                        print(
                            f"[RELATIONSHIP] "
                            f"{relationship.source} "
                            f"--{relationship.type}--> "
                            f"{relationship.target}"
                        )

                for error in result.errors:
                    print(
                        f"[ERROR] {collector.__class__.__name__}: {error}"
                    )

                for warning in result.warnings:
                    print(
                        f"[WARNING] {collector.__class__.__name__}: "
                        f"{warning}"
                    )

        # Final investigation summary.
        print("\n========== INVESTIGATION SUMMARY ==========")

        depth_counts = defaultdict(int)
        type_counts = defaultdict(int)

        for entity in investigation.entities.values():
            depth_counts[entity.depth] += 1
            type_counts[entity.type] += 1

        print("\nEntities by depth:")

        for depth in sorted(depth_counts):
            print(f"Depth {depth}: {depth_counts[depth]}")

        print("\nEntities by type:")

        for entity_type, count in sorted(type_counts.items()):
            print(f"{entity_type}: {count}")

        print(f"\nTotal entities: {len(investigation.entities)}")
        print(f"Total relationships: {len(investigation.relationships)}")

        print("\n========== INVESTIGATION FINISHED ==========")

        return investigation
