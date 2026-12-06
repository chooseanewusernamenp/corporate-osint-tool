
from urllib.parse import urlsplit

from core.relationship import Relationship


class DomainOrganizationCorrelator:

    @staticmethod
    def normalize_domain(value):
        if not value or not isinstance(value, str):
            return None

        value = value.strip().lower()

        if not value:
            return None

        if "://" not in value:
            value = "https://" + value

        try:
            parsed = urlsplit(value)
            hostname = parsed.hostname

            if not hostname:
                return None

            hostname = hostname.rstrip(".")

            if hostname.startswith("www."):
                hostname = hostname[4:]

            return hostname

        except ValueError:
            return None

    def run(self, investigation):
        created = []

        domains = [
            entity
            for entity in investigation.entities.values()
            if entity.type == "Domain"
        ]

        organizations = [
            entity
            for entity in investigation.entities.values()
            if entity.type == "Organization"
        ]

        for organization in organizations:

            website = organization.attributes.get("website")

            if isinstance(website, str):
                websites = [website]
            elif isinstance(website, (list, tuple)):
                websites = website
            else:
                continue

            normalized_websites = {
                self.normalize_domain(value)
                for value in websites
            }

            normalized_websites.discard(None)

            if not normalized_websites:
                continue

            for domain in domains:

                normalized_domain = self.normalize_domain(domain.name)

                if normalized_domain not in normalized_websites:
                    continue

                relationship = Relationship(
                    id=(
                        f"rel:has_website:"
                        f"{organization.id}:"
                        f"{domain.id}"
                    ),
                    source=organization.id,
                    target=domain.id,
                    type="HAS_WEBSITE",
                    attributes={
                        "match_type": "normalized_exact_domain",
                        "matched_domain": normalized_domain
                    },
                    evidence=list(organization.evidence)
                )

                investigation.add_relationship(relationship)
                created.append(relationship)

        return created
