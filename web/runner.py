from core.entity import Entity
from core.investigation import Investigation
from engine.pivoting import PivotingEngine
from engine.domain_organization_correlator import DomainOrganizationCorrelator
from storage.json_storage import JSONStorage


def run_investigation(investigation_id, target_name, domain_name, selected_candidates):
    target = selected_candidates[0]["name"] if selected_candidates else target_name or domain_name
    investigation = Investigation(id=investigation_id, target=target)
    investigation.status = "running"
    storage = JSONStorage()
    storage.save(investigation)
    try:
        for candidate in selected_candidates:
            investigation.add_entity(Entity(
                id=f"org:{candidate['country'].lower()}:{candidate['registration_number']}",
                type="Organization", name=candidate["name"],
                attributes={"country": candidate["country"], "registration_number": candidate["registration_number"]},
                depth=0
            ))
        if domain_name:
            investigation.add_entity(Entity(id=f"domain:{domain_name}", type="Domain", name=domain_name, depth=0))
        investigation = PivotingEngine().run(investigation)
        DomainOrganizationCorrelator().run(investigation)
        investigation.validate_relationships()
        investigation.status = "completed"
    except Exception as error:
        investigation.status = "failed"
        investigation.conflicts.append({"kind": "investigation_error", "message": str(error)})
    finally:
        storage.save(investigation)
