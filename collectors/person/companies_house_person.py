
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

        try:
            response = requests.get(
                url,
                auth=(api_key, ""),
                params={"items_per_page": 100},
                timeout=20
            )
            response.raise_for_status()
            data = response.json()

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

        officers = data.get("items", [])

        for officer in officers:
            name = officer.get("name")

            if not name:
                continue

            role = officer.get("officer_role", "unknown")

            # Corporate officers are not people.
            officer_type = officer.get("officer_type", "individual")

            normalized_name = " ".join(name.casefold().split())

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
                entity_id = f"person:gb:{entity_hash}"

            attributes = {
                "country": "GB",
                "roles": [role],
                "appointed_on": officer.get("appointed_on"),
                "resigned_on": officer.get("resigned_on"),
                "officer_status": (
                    "former"
                    if officer.get("resigned_on")
                    else "current"
                ),
                "source_registry": "Companies House"
            }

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

            relationship = Relationship(
                id=f"has_role:{entity.id}:{entity_id}:{role}",
                source=entity.id,
                target=entity_id,
                type="HAS_OFFICER",
                evidence=[evidence]
            )

            result.relationships.append(relationship)

        print(
            f"[+] Companies House: "
            f"{len(result.entities)} officers found"
        )

        return result
