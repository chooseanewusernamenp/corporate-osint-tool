from typing import Any


class EntityNormalizer:

    @staticmethod
    def normalize_organization(data: dict[str, Any]) -> dict[str, Any]:
        """
        Validates and normalizes a common organization structure.
        Source-specific field mapping must happen before this method.
        """

        registration_number = data.get("registration_number")
        if registration_number is not None:
            registration_number = str(registration_number).strip().upper()

        country = data.get("country")
        if country:
            country = str(country).strip().upper()

        attributes = {
            "registration_number": registration_number,
            "legal_form": data.get("legal_form"),
            "status": data.get("status"),
            "registration_date": data.get("registration_date"),
            "dissolution_date": data.get("dissolution_date"),
            "industry_codes": data.get("industry_codes", []),
            "website": data.get("website"),
            "employee_count": data.get("employee_count"),
            "vat_registered": data.get("vat_registered")
        }

        # Remove unavailable values, but preserve meaningful False and 0.
        attributes = {
            key: value
            for key, value in attributes.items()
            if value is not None
        }

        name = data.get("name")
        if isinstance(name, str):
            name = " ".join(name.strip().split())

        return {
            "name": name,
            "country": country,
            "attributes": attributes,
            "extensions": data.get("extensions", {})
        }
