from collections import defaultdict, deque
import ipaddress
from urllib.parse import urlsplit

from core.investigation import Investigation
from core.entity import Entity
from core.relationship import Relationship
from core.normalizer import EntityNormalizer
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


    @staticmethod
    def _website_domain(organization):
        """Create a primary Domain pivot from a registry-provided website."""
        website = organization.attributes.get("website")
        if not isinstance(website, str) or not website.strip():
            return None

        value = website.strip()
        if "://" not in value:
            value = f"//{value}"

        try:
            hostname = urlsplit(value).hostname
            if not hostname:
                return None
            hostname = EntityNormalizer.normalize_primary_domain(hostname)
            if not hostname:
                return None
            # Do not turn IP literals, localhost, or single-label intranet
            # names into public Domain entities.
            try:
                ipaddress.ip_address(hostname)
                return None
            except ValueError:
                pass
            if "." not in hostname or hostname == "localhost":
                return None
            labels = hostname.split(".")
            if any(
                not label or len(label) > 63
                or label.startswith("-") or label.endswith("-")
                or not all(char.isalnum() or char == "-" for char in label)
                for label in labels
            ):
                return None
        except (ValueError, UnicodeError):
            return None

        domain_id = f"domain:{hostname}"
        domain = Entity(
            id=domain_id,
            type="Domain",
            name=hostname,
            attributes={
                "discovery_method": "organization_registry_website",
                "primary_website": True
            },
            evidence=list(organization.evidence),
            # A registry-verified primary website is a co-root of the
            # investigation, like a domain supplied directly by the user.
            # This gives both entry paths the same collection depth budget.
            depth=organization.depth
        )
        relationship = Relationship(
            id=f"website:{organization.id}:{domain_id}",
            source=organization.id,
            target=domain_id,
            type="HAS_WEBSITE",
            evidence=list(organization.evidence)
        )
        return domain, relationship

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
                    print("[SKIP] CertificateCollector: only root domains are eligible")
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
                    error_message = str(error)
                    print(f"[ERROR] {collector_name}: {error_message}")
                    investigation.collector_runs.append({
                        "entity_id": entity.id,
                        "entity_name": entity.name,
                        "entity_type": entity.type,
                        "collector": collector_name,
                        "status": "failed",
                        "entities_discovered": 0,
                        "relationships_discovered": 0,
                        "errors": [error_message],
                        "warnings": [],
                    })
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

                # Registry collectors enrich the existing Organization entity.
                # Turn its official website into a first-class Domain pivot so
                # DNS, email-security and certificate collectors can process it.
                if entity.type == "Organization":
                    organization = investigation.entities.get(entity.id)
                    if organization:
                        website_pivot = self._website_domain(organization)
                        if website_pivot:
                            website_domain, website_relationship = website_pivot
                            is_new = website_domain.id not in investigation.entities
                            existing = investigation.add_entity(website_domain)
                            if is_new:
                                print(
                                    f"[DISCOVERED] Domain: {existing.name} "
                                    f"| Depth: {existing.depth} "
                                    f"| Source: organization website"
                                )
                            if existing.depth < self.MAX_DEPTH and existing.id not in queued:
                                queue.append(existing.id)
                                queued.add(existing.id)

                            is_new_relationship = (
                                website_relationship.id not in investigation.relationships
                            )
                            investigation.add_relationship(website_relationship)
                            if is_new_relationship:
                                print(
                                    f"[RELATIONSHIP] {website_relationship.source} "
                                    f"--HAS_WEBSITE--> {website_relationship.target}"
                                )

                for relationship in result.relationships:
                    is_new = relationship.id not in investigation.relationships
                    investigation.add_relationship(relationship)
                    if is_new:
                        print(f"[RELATIONSHIP] {relationship.source} --{relationship.type}--> {relationship.target}")

                for error in result.errors:
                    print(f"[ERROR] {collector_name}: {error}")
                for warning in result.warnings:
                    print(f"[WARNING] {collector_name}: {warning}")

                run_status = (
                    "failed" if result.errors
                    else "warning" if result.warnings
                    else "success"
                )
                investigation.collector_runs.append({
                    "entity_id": entity.id,
                    "entity_name": entity.name,
                    "entity_type": entity.type,
                    "collector": collector_name,
                    "status": run_status,
                    "entities_discovered": len(result.entities),
                    "relationships_discovered": len(result.relationships),
                    "errors": list(result.errors),
                    "warnings": list(result.warnings),
                })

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
