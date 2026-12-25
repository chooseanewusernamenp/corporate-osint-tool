from core.entity import Entity
from core.investigation import Investigation
from core.normalizer import EntityNormalizer
from engine.pivoting import PivotingEngine
from engine.domain_organization_correlator import DomainOrganizationCorrelator
from storage.json_storage import JSONStorage
from reports.pdf_report import save_investigation_report


def extract_registration_number(candidate):
    """Read a registry number from a selected candidate without assuming its format.

    UK company numbers and Norwegian organization numbers have different
    formats and lengths. Keep the original value as text; do not cast it to
    int, strip leading zeroes, or apply a shared length check.
    """
    if not isinstance(candidate, dict):
        return None

    country = str(candidate.get("country") or "").strip().upper()
    organization = candidate.get("organization")
    entity = candidate.get("entity")
    nested_objects = [
        candidate,
        organization,
        organization.get("attributes") if isinstance(organization, dict) else None,
        entity,
        entity.get("attributes") if isinstance(entity, dict) else None,
        candidate.get("attributes"),
    ]

    country_keys = {
        "GB": ("company_number", "registration_number"),
        "NO": ("organisasjonsnummer", "organization_number", "registration_number"),
    }
    keys = country_keys.get(
        country,
        ("registration_number", "company_number", "organization_number", "organisasjonsnummer"),
    )

    for source in nested_objects:
        if not isinstance(source, dict):
            continue
        for key in keys:
            value = source.get(key)
            if value is not None and str(value).strip():
                return str(value).strip()

    return None


def run_investigation(investigation_id, target_name, domain_name, selected_candidates,
                      cancel_event=None, progress_callback=None):
    target = selected_candidates[0].get("name") if selected_candidates else target_name or domain_name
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
            country = str(candidate.get("country") or "").strip().upper()
            registration_number = extract_registration_number(candidate)
            organization_name = candidate.get("name") or target_name or "Unknown organization"

            if not country or not registration_number:
                missing = []
                if not country:
                    missing.append("country")
                if not registration_number:
                    missing.append("registration number")
                investigation.conflicts.append({
                    "kind": "investigation_warning",
                    "message": (
                        f"Selected organization '{organization_name}' was not added: "
                        f"missing {', '.join(missing)}."
                    )
                })
                continue

            investigation.add_entity(Entity(
                id=f"org:{country.lower()}:{registration_number}",
                type="Organization", name=organization_name,
                attributes={
                    "country": country,
                    "registration_number": registration_number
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
        if investigation.status != "running":
            try:
                save_investigation_report(investigation)
            except Exception as report_error:
                investigation.conflicts.append({
                    "kind": "report_generation_warning",
                    "message": f"PDF report could not be generated: {report_error}"
                })
                storage.save(investigation)
