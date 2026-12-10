from collections import defaultdict, deque

from core.investigation import Investigation
from collectors.domain_collector import DomainCollector
from collectors.certificate_collector import CertificateCollector
from collectors.email_security_collector import EmailSecurityCollector
from collectors.ip_enrichment_collector import IPEnrichmentCollector
from collectors.organization.organization_router import OrganizationCollectorRouter
from collectors.person.person_router import PersonCollectorRouter


class PivotingEngine:
    MAX_DEPTH = 2

    def __init__(self):
        self.collectors = {
            "Organization": [OrganizationCollectorRouter(), PersonCollectorRouter()],
            "Person": [PersonCollectorRouter()],
            "Domain": [DomainCollector(), EmailSecurityCollector(), CertificateCollector()],
            "IP": [IPEnrichmentCollector()]
        }

    def run(self, investigation: Investigation, cancel_event=None, progress_callback=None):
        queue = deque()
        queued = set()
        processed = set()
        completed_collectors = 0
        cancelled = False

        def report(phase, current=None):
            if progress_callback:
                progress_callback({
                    "phase": phase,
                    "current": current or "",
                    "completed_collectors": completed_collectors,
                    "entities": len(investigation.entities),
                    "relationships": len(investigation.relationships),
                })

        for entity in investigation.entities.values():
            if entity.depth < self.MAX_DEPTH:
                queue.append(entity.id)
                queued.add(entity.id)

        print("\n========== INVESTIGATION STARTED ==========")
        report("collecting", "Preparing collectors")

        while queue and not cancelled:
            if cancel_event and cancel_event.is_set():
                cancelled = True
                break

            entity_id = queue.popleft()
            entity = investigation.entities[entity_id]
            if entity.depth >= self.MAX_DEPTH:
                continue

            collectors = self.collectors.get(entity.type, [])
            print(f"\n[PROCESS] {entity.type}: {entity.name} | Depth: {entity.depth}")

            if not collectors:
                print(f"[SKIP] No collectors configured for {entity.type}")
                continue

            for collector in collectors:
                if cancel_event and cancel_event.is_set():
                    cancelled = True
                    break

                if isinstance(collector, CertificateCollector) and entity.depth != 0:
                    print("[SKIP] CertificateCollector: restricted to depth 0")
                    continue

                collector_key = (entity.id, collector.__class__.__name__)
                if collector_key in processed:
                    continue
                processed.add(collector_key)

                collector_name = collector.__class__.__name__
                current = f"{entity.type}: {entity.name} · {collector_name}"
                print(f"[COLLECTOR] {collector_name}")
                report("collecting", current)

                try:
                    result = collector.collect(entity)
                except Exception as error:
                    print(f"[ERROR] {collector_name}: {error}")
                    completed_collectors += 1
                    report("collecting", f"Error in {collector_name}; continuing")
                    continue

                for discovered in result.entities:
                    is_new = discovered.id not in investigation.entities
                    existing = investigation.add_entity(discovered)
                    if is_new:
                        print(f"[DISCOVERED] {existing.type}: {existing.name} | Depth: {existing.depth}")
                    if existing.depth < self.MAX_DEPTH and existing.id not in queued:
                        queue.append(existing.id)
                        queued.add(existing.id)

                for relationship in result.relationships:
                    is_new = relationship.id not in investigation.relationships
                    investigation.add_relationship(relationship)
                    if is_new:
                        print(f"[RELATIONSHIP] {relationship.source} --{relationship.type}--> {relationship.target}")

                for error in result.errors:
                    print(f"[ERROR] {collector_name}: {error}")
                for warning in result.warnings:
                    print(f"[WARNING] {collector_name}: {warning}")

                completed_collectors += 1
                report("collecting", f"Finished {collector_name}")

                if cancel_event and cancel_event.is_set():
                    cancelled = True
                    break

        depth_counts = defaultdict(int)
        type_counts = defaultdict(int)
        for entity in investigation.entities.values():
            depth_counts[entity.depth] += 1
            type_counts[entity.type] += 1

        print("\n========== INVESTIGATION SUMMARY ==========")
        print("\nEntities by depth:")
        for depth in sorted(depth_counts):
            print(f"Depth {depth}: {depth_counts[depth]}")
        print("\nEntities by type:")
        for entity_type, count in sorted(type_counts.items()):
            print(f"{entity_type}: {count}")
        print(f"\nTotal entities: {len(investigation.entities)}")
        print(f"Total relationships: {len(investigation.relationships)}")
        print("\n========== INVESTIGATION FINISHED ==========")

        report("cancelled" if cancelled else "finalizing", "Saving partial results" if cancelled else "Finalizing investigation")
        return investigation
