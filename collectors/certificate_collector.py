import requests
import hashlib
import time

from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence

from collectors.base_collector import BaseCollector, CollectorResult


class CertificateCollector(BaseCollector):

    API_URL = "https://crt.sh/"

    def collect(self, entity: Entity) -> CollectorResult:

        result = CollectorResult()

        if entity.type != "Domain":
            result.errors.append(
                "CertificateCollector can only process Domain entities"
            )
            return result

        # CT expansion is intentionally limited to investigation roots.
        # Subdomains discovered by CT or DNS must never trigger more CT queries.
        if entity.depth != 0:
            return result

        domain = entity.name.lower().strip()

        try:
            response = None

            for attempt in range(3):
                try:
                    response = requests.get(
                        self.API_URL,
                        params={
                            "q": f"%.{domain}",
                            "output": "json"
                        },
                        timeout=20,
                        headers={
                            "User-Agent": "CorporateOSINT/1.0"
                        }
                    )

                    response.raise_for_status()
                    break

                except requests.RequestException as e:
                    if attempt == 2:
                        result.errors.append(
                            f"crt.sh request failed after 3 attempts: {e}"
                        )
                        return result

                    time.sleep(2 * (attempt + 1))

            data = response.json()
            certificates = data

        except requests.RequestException as error:
            result.errors.append(f"crt.sh request failed: {error}")
            return result

        except ValueError:
            result.errors.append("Invalid JSON response from crt.sh")
            return result

        discovered_domains = set()

        for certificate in certificates:

            names = certificate.get("name_value", "")

            for name in names.splitlines():

                name = name.lower().strip().rstrip(".")

                if name.startswith("*."):
                    name = name[2:]

                if not name or name == domain:
                    continue

                # Оставляем только поддомены исходного домена
                if not name.endswith("." + domain):
                    continue

                discovered_domains.add(name)

        for discovered_domain in discovered_domains:

            domain_id = f"domain:{discovered_domain}"

            evidence = Evidence.create(
                source="crt.sh",
                method="Certificate Transparency search",
                url=f"https://crt.sh/?q=%25.{domain}&output=json"
            )

            discovered_entity = Entity(
                id=domain_id,
                type="Domain",
                name=discovered_domain,
                attributes={
                    "discovery_method": "certificate_transparency"
                },
                evidence=[evidence],
                depth=entity.depth + 1
            )

            relationship = Relationship(
                id=f"{entity.id}|CERTIFICATE_REVEALS|{domain_id}",
                source=entity.id,
                target=domain_id,
                type="CERTIFICATE_REVEALS",
                evidence=[evidence]
            )

            result.entities.append(discovered_entity)
            result.relationships.append(relationship)

        return result
