
import requests

from collectors.base_collector import BaseCollector, CollectorResult
from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence
from core.normalizer import EntityNormalizer

class OrganizationCollector(BaseCollector):

    API_URL = "https://avoindata.prh.fi/opendata-ytj-api/v3/companies"

    def collect(self, entity: Entity) -> CollectorResult:
        result = CollectorResult()

        country = entity.attributes.get("country", "").upper()
        business_id = (
            entity.attributes.get("registration_number")
            or entity.attributes.get("business_id")
        )

        if country != "FI":
            result.warnings.append(
                "OrganizationCollector supports Finland (FI) only"
            )
            return result

        params = {}

        if business_id:
            params["businessId"] = business_id
        else:
            params["name"] = entity.name

        try:
            response = requests.get(
                self.API_URL,
                params=params,
                timeout=15
            )
            response.raise_for_status()
            data = response.json()

        except requests.RequestException as e:
            result.errors.append(f"YTJ request failed: {e}")
            return result

        companies = data.get("companies", [])

        if not companies:
            result.warnings.append(
                "No organization found in YTJ"
            )
            return result

        # Проверяем, что найден именно нужный бизнес
        if business_id:
            companies = [
                company for company in companies
                if company.get("businessId", {}).get("value") == business_id
            ]
        else:
            search_name = entity.name.casefold()

            companies = [
                company for company in companies
                if any(
                    name.get("name", "").casefold() == search_name
                    for name in company.get("names", [])
                )
            ]

        if len(companies) == 0:
            result.warnings.append(
                "No exact organization match found"
            )
            return result

        if len(companies) > 1:
            result.warnings.append(
                "Multiple organization matches found. "
                "Provide a Business ID."
            )
            return result

        company = companies[0]

        evidence = Evidence.create(
            source="PRH / YTJ Open Data",
            method="Business registry API",
            url=response.url,
            confidence=1.0
        )

        # Извлекаем названия
        names = [
            item.get("name")
            for item in company.get("names", [])
            if item.get("name")
        ]

        # Основное направление деятельности
        business_line = company.get("mainBusinessLine") or {}

        descriptions = business_line.get("descriptions", [])

        business_description = next(
            (
                item.get("description")
                for item in descriptions
                if item.get("languageCode") == "3"
                and item.get("description")
            ),
            descriptions[0].get("description") if descriptions else None
        )

        # Форма собственности
        forms = company.get("companyForms", [])
        company_form = next(
            (item for item in forms if item.get("version") == 1),
            forms[0] if forms else {}
        )

        form_descriptions = company_form.get("descriptions", [])

        form_description = next(
            (
                item.get("description")
                for item in form_descriptions
                if item.get("languageCode") == "3"
            ),
            None
        )

        # Обновляем исходную организацию
                # Normalize organization data
        industry_codes = []

        if business_line.get("type") or business_description:
            industry_codes.append({
                "code": business_line.get("type"),
                "description": business_description
            })

        normalized = EntityNormalizer.normalize_organization({
            "name": names[0] if names else entity.name,
            "country": "FI",
            "registration_number": company.get(
                "businessId", {}
            ).get("value"),
            "legal_form": company_form.get("type"),
            "status": company.get("status"),
            "registration_date": company.get("registrationDate"),
            "dissolution_date": company.get("endDate"),
            "industry_codes": industry_codes,
            "website": (
                company.get("website", {}).get("url")
                if company.get("website")
                else None
            ),
            "extensions": {
                "registered_names": names,
                "company_form_description": form_description,
                "main_business_line_description": business_description,
                "trade_register_status": company.get(
                    "tradeRegisterStatus"
                ),
                "last_modified": company.get("lastModified"),
                "source_registry": "PRH / YTJ"
            }
        })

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
            evidence=[evidence]
        )

        result.entities.append(organization)
        # Извлекаем адрес
        addresses = company.get("addresses", [])

        address = next(
            (item for item in addresses if item.get("type") == 1),
            addresses[0] if addresses else None
        )

        if address:
            cities = address.get("postOffices", [])
            city = cities[0].get("city") if cities else None

            street = address.get("street")
            postal_code = address.get("postCode")
            country_code = address.get("country") or "FI"

            address_parts = [
                street,
                postal_code,
                city,
                country_code
            ]

            full_address = ", ".join(
                str(part) for part in address_parts if part
            )

            location_id = f"location:{entity.id}"

            location = Entity(
                id=location_id,
                type="Location",
                name=full_address,
                depth=entity.depth + 1,
                attributes={
                    "street": street,
                    "postal_code": postal_code,
                    "city": city,
                    "country": country_code,
                    "address_type": address.get("type")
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

        print(
            f"[+] YTJ: organization identified - "
            f"{company.get('businessId', {}).get('value')}"
        )

        return result
