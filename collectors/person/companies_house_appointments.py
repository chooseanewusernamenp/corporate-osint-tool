import os
import requests

from collectors.base_collector import BaseCollector, CollectorResult
from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence


class CompaniesHouseAppointmentsCollector(BaseCollector):
    """Expand a GB officer into the companies listed in their appointments."""

    API_URL = "https://api.company-information.service.gov.uk"

    def collect(self, entity):
        result = CollectorResult()
        officer_id = entity.attributes.get("officer_id")
        api_key = os.getenv("COMPANIES_HOUSE_API_KEY")

        if not officer_id:
            result.warnings.append(
                "Companies House appointments: officer ID is missing"
            )
            return result

        if not api_key:
            result.warnings.append(
                "Companies House appointments: API key is not configured"
            )
            return result

        url = f"{self.API_URL}/officers/{officer_id}/appointments"

        appointments = []
        start_index = 0
        items_per_page = 100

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
                appointments.extend(page_items)

                if not page_items:
                    break

                start_index += len(page_items)
                total_results = data.get("total_results")

                if total_results is not None:
                    if start_index >= total_results:
                        break
                elif len(page_items) < items_per_page:
                    break

        except requests.RequestException as exc:
            result.errors.append(
                f"Companies House appointments request failed: {exc}"
            )
            return result

        evidence = Evidence.create(
            source="Companies House",
            method="Officer appointments API",
            url=response.url,
            confidence=1.0
        )

        for appointment in appointments:
            company_number = appointment.get("appointed_to", {}).get(
                "company_number"
            )
            company_name = appointment.get("appointed_to", {}).get(
                "company_name"
            )

            if not company_number or not company_name:
                continue

            organization_id = f"org:gb:{company_number}"
            appointed_on = appointment.get("appointed_on")
            resigned_on = appointment.get("resigned_on")
            role = appointment.get("officer_role", "unknown")
            role_status = "former" if resigned_on else "current"

            organization = Entity(
                id=organization_id,
                type="Organization",
                name=company_name,
                depth=entity.depth + 1,
                attributes={
                    "country": "GB",
                    "registration_number": company_number,
                    "roles": [role],
                    "role_status": {role: role_status},
                    "source_registry": "Companies House"
                },
                evidence=[evidence]
            )
            result.entities.append(organization)

            relationship = Relationship(
                id=(
                    f"appointment:{entity.id}:{organization_id}:"
                    f"{role}:{appointed_on or ''}"
                ),
                source=entity.id,
                target=organization_id,
                type="HAS_APPOINTMENT_AT",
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

        return result
