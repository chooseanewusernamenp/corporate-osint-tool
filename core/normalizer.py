import ipaddress
from typing import Any


class EntityNormalizer:


    @staticmethod
    def normalize_entity(entity):
        """Normalize common entity names and shared attributes in place."""
        if not isinstance(entity.name, str):
            return entity

        name = " ".join(entity.name.strip().split())

        if entity.type == "Domain":
            name = name.rstrip(".").lower()
            try:
                name = name.encode("idna").decode("ascii")
            except UnicodeError:
                pass
        elif entity.type == "IP":
            try:
                name = ipaddress.ip_address(name).compressed
            except ValueError:
                pass

        entity.name = name

        if entity.attributes.get("country"):
            entity.attributes["country"] = str(
                entity.attributes["country"]
            ).strip().upper()

        if entity.attributes.get("registration_number") is not None:
            entity.attributes["registration_number"] = str(
                entity.attributes["registration_number"]
            ).strip().upper()

        for key, value in list(entity.attributes.items()):
            if "email" not in key.lower():
                continue
            if isinstance(value, str):
                entity.attributes[key] = value.strip().lower()
            elif isinstance(value, list):
                entity.attributes[key] = [
                    item.strip().lower() if isinstance(item, str) else item
                    for item in value
                ]

        return entity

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
