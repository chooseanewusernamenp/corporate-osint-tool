import os
import requests

from collectors.base_collector import BaseCollector, CollectorResult
from collectors.organization.uk_website_resolver import UKWebsiteResolver

from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence
from core.normalizer import EntityNormalizer


class CompaniesHouseOrganizationCollector(BaseCollector):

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

        url = f"{self.API_URL}/company/{company_number}"

        try:
            response = requests.get(
                url,
                auth=(api_key, ""),
                timeout=20
            )
            response.raise_for_status()
            data = response.json()

        except requests.RequestException as e:
            result.errors.append(
                f"Companies House organization request failed: {e}"
            )
            return result

        evidence = Evidence.create(
            source="Companies House",
            method="Company profile API",
            url=response.url,
            confidence=1.0
        )

        previous_names = [
            {
                "name": item.get("name"),
                "effective_from": item.get("effective_from"),
                "ceased_on": item.get("ceased_on")
            }
            for item in data.get("previous_company_names", [])
            if item.get("name")
        ]

        sic_codes = [
            {
                "code": code,
                "description": None,
                "system": "UK SIC"
            }
            for code in data.get("sic_codes", [])
        ]

        normalized = EntityNormalizer.normalize_organization({
            "name": data.get("company_name") or entity.name,
            "country": "GB",
            "registration_number": data.get("company_number"),
            "legal_form": data.get("type"),
            "status": data.get("company_status"),
            "registration_date": data.get("date_of_creation"),
            "dissolution_date": data.get("date_of_cessation"),
            "industry_codes": sic_codes,
            "extensions": {
                key: value
                for key, value in {
                    "status_detail": data.get("company_status_detail"),
                    "historical_names": previous_names,
                    "jurisdiction": data.get("jurisdiction"),
                    "has_charges": data.get("has_charges"),
                    "has_insolvency_history": data.get("has_insolvency_history"),
                    "has_been_liquidated": data.get("has_been_liquidated"),
                    "accounts": data.get("accounts"),
                    "confirmation_statement": data.get("confirmation_statement"),
                    "registered_office_address": data.get("registered_office_address"),
                    "source_registry": "Companies House"
                }.items()
                if value is not None
            }
        })

        organization_evidence = [evidence]

        # Companies House does not provide a public website field in the
        # company profile. Search only for the root target and validate the
        # candidate homepage before adding it to the investigation.
        if entity.depth == 0:
            website_resolver = UKWebsiteResolver()
            website = website_resolver.resolve(
                normalized["name"],
                data.get("company_number")
            )

            if website:
                normalized["attributes"]["website"] = website["url"]
                normalized["attributes"]["website_source"] = "search"
                normalized["attributes"]["website_confidence"] = website["confidence"]
                identity_match = website.get("identity_match", "unknown")
                evidence_method = (
                    "Search result and registration-number match"
                    if identity_match == "registration_number"
                    else "Search result and full company-name match"
                    if identity_match == "full_company_name"
                    else "Search result and brand-name match; legal-entity link not independently confirmed"
                )
                organization_evidence.append(Evidence.create(
                    source="DuckDuckGo and company website",
                    method=evidence_method,
                    url=website["url"],
                    confidence=website["confidence"]
                ))
                if identity_match == "brand_name_only":
                    result.warnings.append(
                        "UK website search: brand-name match only; "
                        "domain added as a possible website, not a verified legal-entity website"
                    )
            else:
                result.warnings.append(
                    f"UK website search: {website_resolver.last_diagnostic}"
                )

        organization = Entity(
            id=entity.id,
            type="Organization",
            name=normalized["name"],
            depth=entity.depth,
            attributes={
                "country": normalized["country"],
                **normalized["attributes"]
            },
            extensions=normalized["extensions"],
            evidence=organization_evidence
        )

        result.entities.append(organization)

        address = data.get("registered_office_address") or {}

        address_fields = [
            address.get("care_of"),
            address.get("po_box"),
            address.get("premises"),
            address.get("address_line_1"),
            address.get("address_line_2"),
            address.get("locality"),
            address.get("region"),
            address.get("postal_code"),
            address.get("country")
        ]

        address_parts = [
            str(part).strip()
            for part in address_fields
            if part and str(part).strip()
        ]

        if address_parts:
            full_address = ", ".join(address_parts)
            location_id = f"location:{entity.id}:registered_office"

            location = Entity(
                id=location_id,
                type="Location",
                name=full_address,
                depth=entity.depth + 1,
                attributes={
                    "country": address.get("country"),
                    "postal_code": address.get("postal_code"),
                    "locality": address.get("locality"),
                    "region": address.get("region"),
                    "address_line_1": address.get("address_line_1"),
                    "address_line_2": address.get("address_line_2"),
                    "premises": address.get("premises"),
                    "address_type": "registered_office"
                },
                evidence=[evidence]
            )

            result.entities.append(location)

            relationship = Relationship(
                id=f"registered_at:{entity.id}",
                source=entity.id,
                target=location_id,
                type="REGISTERED_AT",
                evidence=[evidence]
            )

            result.relationships.append(relationship)

        else:
            result.warnings.append(
                "Companies House: registered office address unavailable"
            )

        print(
            f"[+] Companies House: organization profile retrieved - "
            f"{data.get('company_number')}"
        )

        return result
