
import requests

from collectors.base_collector import BaseCollector, CollectorResult

from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence
from core.normalizer import EntityNormalizer


class BrregOrganizationCollector(BaseCollector):

    API_URL = "https://data.brreg.no/enhetsregisteret/api"

    def collect(self, entity):
        result = CollectorResult()

        organization_number = (
            entity.attributes.get("organization_number")
            or entity.attributes.get("registration_number")
        )

        if not organization_number:
            result.warnings.append(
                "Brreg: organization number is missing"
            )
            return result

        url = f"{self.API_URL}/enheter/{organization_number}"

        try:
            response = requests.get(
                url,
                headers={"Accept": "application/json"},
                timeout=20
            )
            response.raise_for_status()
            data = response.json()

        except requests.RequestException as e:
            result.errors.append(
                f"Brreg organization request failed: {e}"
            )
            return result

        evidence = Evidence.create(
            source="Brønnøysundregistrene",
            method="Enhetsregisteret organization API",
            url=response.url,
            confidence=1.0
        )

        organization_form = data.get("organisasjonsform") or {}

        historical_names = [
            {
                "name": item.get("navn"),
                "effective_from": item.get("fraDato"),
                "ceased_on": item.get("tilDato")
            }
            for item in data.get("historiskeNavn", [])
            if item.get("navn")
        ]

        industry_codes = []

        for key in ("naeringskode1", "naeringskode2", "naeringskode3"):
            industry = data.get(key)

            if industry:
                industry_codes.append({
                    "code": industry.get("kode"),
                    "description": industry.get("beskrivelse")
                })

        # Determine the registry status.
        if data.get("slettedato"):
            status = "deleted"
        elif data.get("konkurs"):
            status = "bankrupt"
        elif data.get("underTvangsavviklingEllerTvangsopplosning"):
            status = "forced_dissolution"
        elif data.get("underAvvikling"):
            status = "winding_up"
        else:
            status = "active"
        
        normalized = EntityNormalizer.normalize_organization({
            "name": data.get("navn") or entity.name,
            "country": "NO",
            "registration_number": data.get("organisasjonsnummer"),
            "legal_form": {
                "system": "Norwegian organization forms",
                "code": organization_form.get("kode"),
                "description": organization_form.get("beskrivelse")
            },
            "status": status,
            "registration_date": data.get(
                "registreringsdatoEnhetsregisteret"
            ),
            "dissolution_date": data.get("slettedato"),
            "industry_codes": [
                {
                    "system": "NACE",
                    "code": item["code"],
                    "description": item["description"]
                }
                for item in industry_codes
            ],
            "website": data.get("hjemmeside"),
            "employee_count": data.get("antallAnsatte"),
            "vat_registered": data.get("registrertIMvaregisteret"),
            "extensions": {
                "incorporation_date": data.get("stiftelsesdato"),
                "historical_names": historical_names,
                "registered_in_foretaksregisteret": data.get(
                    "registrertIForetaksregisteret"
                ),
                "registration_date_foretaksregisteret": data.get(
                    "registreringsdatoForetaksregisteret"
                ),
                "registered_in_stiftelsesregisteret": data.get(
                    "registrertIStiftelsesregisteret"
                ),
                "registered_in_frivillighetsregisteret": data.get(
                    "registrertIFrivillighetsregisteret"
                ),
                "institutional_sector_code": data.get(
                    "institusjonellSektorkode"
                ),
                "parent_organization_number": data.get("overordnetEnhet"),
                "business_purpose": data.get("vedtektsfestetFormaal"),
                "activity_description": data.get("aktivitet"),
                "phone": data.get("telefon"),
                "mobile": data.get("mobil"),
                "email": data.get("epostadresse"),
                "source_registry": "Brønnøysundregistrene"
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

        # Prefer the business address over the postal address.
        address = data.get("forretningsadresse") or {}
        address_type = "business_address"

        if not address.get("adresse"):
            address = data.get("postadresse") or {}
            address_type = "postal_address"

        address_fields = [
            *(address.get("adresse") or []),
            address.get("postnummer"),
            address.get("poststed"),
            address.get("kommune"),
            address.get("landkode")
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
                    "country": address.get("landkode", "NO"),
                    "postal_code": address.get("postnummer"),
                    "locality": address.get("poststed"),
                    "municipality": address.get("kommune"),
                    "address_lines": address.get("adresse", []),
                    "address_type": address_type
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
                "Brreg: organization address unavailable"
            )

        print(
            f"[+] Brreg: organization profile retrieved - "
            f"{data.get('organisasjonsnummer')}"
        )

        return result

