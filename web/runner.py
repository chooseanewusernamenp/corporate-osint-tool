from core.entity import Entity
from core.investigation import Investigation
from core.normalizer import EntityNormalizer
from engine.pivoting import PivotingEngine
from engine.domain_organization_correlator import DomainOrganizationCorrelator
from storage.json_storage import JSONStorage


def run_investigation(investigation_id, target_name, domain_name, selected_candidates,
                      cancel_event=None, progress_callback=None):
    target = selected_candidates[0]["name"] if selected_candidates else target_name or domain_name
    investigation = Investigation(id=investigation_id, target=target)
    investigation.status = "running"
    storage = JSONStorage()
    storage.save(investigation)

    def report(progress):
        if progress_callback:
            progress_callback(progress)
        storage.save(investigation)

    report({
        "phase": "starting", "current": "Preparing investigation",
        "completed_collectors": 0, "entities": 0, "relationships": 0
    })

    try:
        for candidate in selected_candidates:
            investigation.add_entity(Entity(
                id=f"org:{candidate['country'].lower()}:{candidate['registration_number']}",
                type="Organization", name=candidate["name"],
                attributes={
                    "country": candidate["country"],
                    "registration_number": candidate["registration_number"]
                },
                depth=0
            ))

        if domain_name:
            investigation.add_entity(Entity(
                id=f"domain:{domain_name}", type="Domain", name=domain_name, depth=0
            ))

        report({
            "phase": "collecting", "current": "Starting collection pipeline",
            "completed_collectors": 0, "entities": len(investigation.entities),
            "relationships": len(investigation.relationships)
        })

        investigation = PivotingEngine().run(
            investigation,
            cancel_event=cancel_event,
            progress_callback=report
        )

        report({
            "phase": "correlating", "current": "Correlating domains and organizations",
            "completed_collectors": 0, "entities": len(investigation.entities),
            "relationships": len(investigation.relationships)
        })
        DomainOrganizationCorrelator().run(investigation)
        investigation.validate_relationships()

        if cancel_event and cancel_event.is_set():
            investigation.status = "cancelled"
            phase = "cancelled"
            message = "Stopped by user. Partial results were saved."
        else:
            investigation.status = "completed"
            phase = "completed"
            message = "Investigation completed."

        report({
            "phase": phase, "current": message,
            "completed_collectors": 0, "entities": len(investigation.entities),
            "relationships": len(investigation.relationships)
        })
    except Exception as error:
        investigation.status = "failed"
        investigation.conflicts.append({
            "kind": "investigation_error", "message": str(error)
        })
        report({
            "phase": "failed", "current": str(error),
            "completed_collectors": 0, "entities": len(investigation.entities),
            "relationships": len(investigation.relationships)
        })
    finally:
        storage.save(investigation)
