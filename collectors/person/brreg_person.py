
import hashlib
import requests

from collectors.person.base_person_collector import BasePersonCollector
from collectors.base_collector import CollectorResult

from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence


class BrregPersonCollector(BasePersonCollector):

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

        url = (
            f"{self.API_URL}/enheter/"
            f"{organization_number}/roller"
        )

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
                f"Brreg request failed: {e}"
            )
            return result

        evidence = Evidence.create(
            source="Brønnøysundregistrene",
            method="Organization roles API",
            url=response.url,
            confidence=1.0
        )

        entities_by_id = {}

        role_groups = data.get("rollegrupper", [])

        for group in role_groups:

            roles = group.get("roller", [])

            for item in roles:

                role_data = item.get("type") or {}

                role = (
                    role_data.get("beskrivelse")
                    or role_data.get("kode")
                    or "unknown"
                )

                # A missing status must not be interpreted as a current role.
                avregistrert = item.get("avregistrert")
                # Determine whether the role holder is a person
                # or another registered organization.
                person_data = item.get("person")
                organization_data = item.get("enhet")

                if person_data:
                    name_data = person_data.get("navn") or {}

                    name_parts = [
                        name_data.get("fornavn"),
                        name_data.get("mellomnavn"),
                        name_data.get("etternavn")
                    ]

                    name = " ".join(
                        part for part in name_parts if part
                    )

                    entity_type = "Person"
                    prefix = "person:no"

                elif organization_data:
                    name = " ".join(
                        organization_data.get("navn", [])
                    )

                    entity_type = "Organization"
                    prefix = "org:no"

                else:
                    continue

                if not name:
                    continue

                normalized_name = " ".join(
                    name.casefold().split()
                )

                unique_value = (
                    organization_number
                    + ":"
                    + entity_type
                    + ":"
                    + normalized_name
                )

                entity_hash = hashlib.sha256(
                    unique_value.encode("utf-8")
                ).hexdigest()[:16]

                if entity_type == "Organization":
                    registered_number = organization_data.get(
                        "organisasjonsnummer"
                    )
                    entity_id = (
                        f"org:no:{registered_number}"
                        if registered_number
                        else f"{prefix}:{entity_hash}"
                    )
                else:
                    # Brreg's public role response does not expose a stable
                    # person identifier, so avoid cross-company name matching.
                    entity_id = f"{prefix}:{entity_hash}"
 

                if entity_id not in entities_by_id:

                    attributes = {
                        "country": "NO",
                        "roles": [],
                        "role_status": {},
                        "appointments": [],
                        "source_registry": "Brønnøysundregistrene",
                        "appointed_on": None,
                        "resigned_on": None
                    }

                    if entity_type == "Organization":
                        attributes["organization_number"] = (
                            organization_data.get(
                                "organisasjonsnummer"
                            )
                        )

                    discovered = Entity(
                        id=entity_id,
                        type=entity_type,
                        name=name,
                        depth=entity.depth + 1,
                        attributes=attributes,
                        evidence=[evidence]
                    )

                    entities_by_id[entity_id] = discovered

                discovered = entities_by_id[entity_id]

                if role not in discovered.attributes["roles"]:
                    discovered.attributes["roles"].append(role)

                if avregistrert is True:
                    role_status = "former"
                elif avregistrert is False:
                    role_status = "current"
                else:
                    role_status = "unknown"

                # Keep the per-appointment status in the appointments list.
                # If the same holder has multiple appointments of the same
                # role with different statuses, expose that in the summary.
                previous_status = discovered.attributes["role_status"].get(role)
                if previous_status is None or previous_status == role_status:
                    discovered.attributes["role_status"][role] = role_status
                else:
                    discovered.attributes["role_status"][role] = "mixed"

                appointment_record = {
                    "role": role,
                    "role_status": role_status,
                    "appointed_on": None,
                    "resigned_on": None,
                    "source_registry": "Brønnøysundregistrene"
                }
                if appointment_record not in discovered.attributes["appointments"]:
                    discovered.attributes["appointments"].append(
                        appointment_record
                    )

                relationship_type = (
                    "HAS_ROLE_HOLDER"
                    if entity_type == "Person"
                    else "HAS_CORPORATE_ROLE_HOLDER"
                )

                relationship = Relationship(
                    id=(
                        f"{relationship_type.lower()}:"
                        f"{entity.id}:{entity_id}:{role}:"
                    f"{role_status}"
                    ),
                    source=entity.id,
                    target=entity_id,
                    type=relationship_type,
                    attributes={
                        "role": role,
                        "role_status": role_status,
                        "appointed_on": None,
                        "resigned_on": None,
                        "source_registry": "Brønnøysundregistrene"
                    },
                    evidence=[evidence]
                )

                result.relationships.append(relationship)

        result.entities.extend(entities_by_id.values())

        print(
            f"[+] Brreg: "
            f"{len(result.entities)} role holders found"
        )

        return result
