
import os
import hashlib
import requests

from collectors.person.base_person_collector import BasePersonCollector
from collectors.base_collector import CollectorResult

from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence


class CompaniesHousePersonCollector(BasePersonCollector):

    API_URL = "https://api.company-information.service.gov.uk"

    def collect(self, entity):
        result = CollectorResult()

        company_number = (
            entity.attributes.get("company_number")
            or entity.attributes.get("registration_number")
        )

        api_key = os.getenv("COMPANIES_HOUSE_API_KEY")

        if not company_number:
            result.warnings.append(
                "Companies House: company number is missing"
            )
            return result

        if not api_key:
            result.warnings.append(
                "Companies House: API key is not configured"
            )
            return result

        url = f"{self.API_URL}/company/{company_number}/officers"


        officers = []
        items_per_page = 100
        start_index = 0

        try:
            while True:
                response = requests.get(
                    url,
                    auth=(api_key, ""),
                    params={
                        "items_per_page": items_per_page,
                        "start_index": start_index
                    },
                    timeout=20
                )
                response.raise_for_status()
                data = response.json()

                page_items = data.get("items", [])
                officers.extend(page_items)

                total_results = data.get("total_results")

                if not page_items:
                    break

                start_index += len(page_items)

                if total_results is not None:
                    if start_index >= total_results:
                        break
                elif len(page_items) < items_per_page:
                    break

        except requests.RequestException as e:
            result.errors.append(
                f"Companies House request failed: {e}"
            )
            return result

        evidence = Evidence.create(
            source="Companies House",
            method="Company officers API",
            url=response.url,
            confidence=1.0
        )

        for officer in officers:
            name = officer.get("name")

            if not name:
                continue

            role = officer.get("officer_role", "unknown")

            # Corporate officers are not people.
            officer_type = officer.get("officer_type", "individual")

            normalized_name = " ".join(name.casefold().split())

            # links.self identifies this specific company appointment, not the
            # officer. The cross-company appointments URL is under
            # links.officer.appointments: /officers/{officer_id}/appointments.
            links = officer.get("links") or {}
            officer_appointments_url = (
                (links.get("officer") or {}).get("appointments")
            )
            officer_path = (
                officer_appointments_url.strip("/").split("/")
                if officer_appointments_url
                else []
            )
            officer_id = (
                officer_path[officer_path.index("officers") + 1]
                if "officers" in officer_path
                and len(officer_path) > officer_path.index("officers") + 1
                and officer_path[officer_path.index("officers") + 2:][:1]
                    == ["appointments"]
                else None
            )

            # Companies House officer IDs are stable across appointments.
            # Fall back to an organization-scoped ID if the registry omits one;
            # matching people by name alone would merge unrelated individuals.
            entity_hash = hashlib.sha256(
                f"{company_number}:{officer_type}:{normalized_name}".encode(
                    "utf-8"
                )
            ).hexdigest()[:16]

            if officer_type == "corporate":
                entity_type = "Organization"
                entity_id = f"org:gb:{entity_hash}"
            else:
                entity_type = "Person"
                entity_id = (
                    f"person:gb:{officer_id}"
                    if officer_id
                    else f"person:gb:{entity_hash}"
                )


            role_status = (
                "former"
                if officer.get("resigned_on")
                else "current"
            )

            appointed_on = officer.get("appointed_on")
            resigned_on = officer.get("resigned_on")

            attributes = {
                "country": "GB",
                "roles": [role],
                "role_status": {
                    role: role_status
                },
                "appointed_on": appointed_on,
                "resigned_on": resigned_on,
                "appointments": [{
                    "role": role,
                    "role_status": role_status,
                    "appointed_on": appointed_on,
                    "resigned_on": resigned_on,
                    "source_registry": "Companies House"
                }],
                "source_registry": "Companies House"
            }

            if officer_id:
                attributes["officer_id"] = officer_id

            if entity_type == "Person":
                attributes.update({
                    "nationality": officer.get("nationality"),
                    "occupation": officer.get("occupation")
                })

            else:
                attributes["officer_type"] = "corporate"

            discovered_entity = Entity(
                id=entity_id,
                type=entity_type,
                name=name,
                depth=entity.depth + 1,
                attributes=attributes,
                evidence=[evidence]
            )

            result.entities.append(discovered_entity)

            relationship_type = (
                "HAS_CORPORATE_ROLE_HOLDER"
                if entity_type == "Organization"
                else "HAS_ROLE_HOLDER"
            )

            relationship = Relationship(
                id=(
                    f"{relationship_type.lower()}:"
                    f"{entity.id}:{entity_id}:{role}:"
                    f"{appointed_on or ''}:{resigned_on or ''}"
                ),
                source=entity.id,
                target=entity_id,
                type=relationship_type,
                attributes={
                    "role": role,
                    "role_status": role_status,
                    "appointed_on": appointed_on,
                    "resigned_on": resigned_on,
                    "source_registry": "Companies House"
                },
                evidence=[evidence]
            )

            result.relationships.append(relationship)

        print(
            f"[+] Companies House: "
            f"{len(result.entities)} officers found"
        )

        return result
