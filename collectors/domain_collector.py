import dns.resolver
import dns.exception
import hashlib

from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence

from collectors.base_collector import BaseCollector, CollectorResult


class DomainCollector(BaseCollector):

    RECORD_TYPES = ["A", "AAAA", "MX", "NS", "CNAME", "TXT"]

    def __init__(self):
        self.resolver = dns.resolver.Resolver()
        self.resolver.timeout = 10
        self.resolver.lifetime = 10

    def normalize_domain(self, domain: str) -> str:
        domain = domain.strip().lower()

        # Убираем протокол
        domain = domain.replace("https://", "")
        domain = domain.replace("http://", "")

        # Убираем путь
        domain = domain.split("/")[0]

        # Убираем порт
        domain = domain.split(":")[0]

        # Приводим домен к ASCII-формату
        domain = domain.rstrip(".").encode("idna").decode("ascii")

        return domain

    def collect(self, entity: Entity) -> CollectorResult:

        result = CollectorResult()

        if entity.type != "Domain":
            result.errors.append(
                f"DomainCollector cannot process {entity.type}"
            )
            return result

        try:
            domain = self.normalize_domain(entity.name)
        except (UnicodeError, ValueError):
            result.errors.append("Invalid domain format")
            return result

        for record_type in self.RECORD_TYPES:

            try:
                answers = self.resolver.resolve(
                    domain,
                    record_type
                )

                for answer in answers:
                    value = str(answer).strip()

                    # Обработка Null MX
                    if record_type == "MX":
                        mx_target = value.split()[-1].rstrip(".")

                        if not mx_target:
                            result.warnings.append(
                                f"{domain} has Null MX: email reception is disabled"
                            )
                            continue

                    discovered_entity = self.create_entity(
                        value,
                        record_type,
                        entity.depth + 1
                    )

                    if discovered_entity is None:
                        continue

                    relationship_attributes = {}
                    if record_type == "CNAME" and discovered_entity.type == "Domain":
                        target_domain = discovered_entity.name.lower().rstrip(".")
                        source_domain = domain.lower().rstrip(".")
                        is_same_scope = (
                            target_domain == source_domain
                            or target_domain.endswith("." + source_domain)
                        )

                        # A CNAME target can be shared by multiple source
                        # domains. Keep source-specific facts on the edge,
                        # not as a scalar attribute of the shared target node.
                        discovered_entity.attributes.update({
                            "discovery_method": "dns_cname",
                        })
                        discovered_entity.attributes.setdefault(
                            "cname_sources", []
                        ).append(source_domain)
                        discovered_entity.attributes.setdefault(
                            "infrastructure_scopes", []
                        ).append(
                            "same_domain" if is_same_scope else "external_domain"
                        )
                        discovered_entity.attributes["cname_sources"] = list(
                            dict.fromkeys(
                                discovered_entity.attributes["cname_sources"]
                            )
                        )
                        discovered_entity.attributes["infrastructure_scopes"] = list(
                            dict.fromkeys(
                                discovered_entity.attributes["infrastructure_scopes"]
                            )
                        )

                        relationship_attributes = {
                            "cname_source": source_domain,
                            "infrastructure_scope": (
                                "same_domain" if is_same_scope else "external_domain"
                            ),
                        }
                        if not is_same_scope:
                            relationship_attributes["relationship_context"] = (
                                "CNAME target outside source domain"
                            )

                    evidence = Evidence.create(
                        source="DNS",
                        method=f"{record_type} record lookup",
                        url=None
                    )

                    discovered_entity.evidence.append(evidence)

                    result.entities.append(discovered_entity)

                    # Создаём связь
                    relationship = Relationship(
                        id=(
                            f"{entity.id}|"
                            f"{record_type}|"
                            f"{discovered_entity.id}"
                        ),
                        source=entity.id,
                        target=discovered_entity.id,
                        type=self.get_relationship_type(record_type),
                        attributes=relationship_attributes,
                        evidence=[evidence]
                    )

                    result.relationships.append(relationship)

            except dns.resolver.NXDOMAIN:
                result.errors.append(
                    f"Domain does not exist: {domain}"
                )
                break

            except dns.resolver.NoAnswer:
                continue

            except dns.resolver.NoNameservers:
                result.warnings.append(
                    f"No nameservers available for {record_type}"
                )

            except dns.exception.Timeout:
                result.warnings.append(
                    f"DNS timeout for {record_type}"
                )

            except dns.exception.DNSException as error:
                result.warnings.append(
                    f"{record_type}: {error}"
                )

        return result

    def create_entity(self, value, record_type, depth):

        if record_type in ["A", "AAAA"]:
            return Entity(
                id=f"ip:{value}",
                type="IP",
                name=value,
                depth=depth
            )

        if record_type in ["MX", "NS", "CNAME"]:
            hostname = value.split()[-1].rstrip(".")

            return Entity(
                id=f"domain:{hostname}",
                type="Domain",
                name=hostname,
                depth=depth
            )

        if record_type == "TXT":
            record_hash = hashlib.sha256(
                value.encode("utf-8")
            ).hexdigest()

            return Entity(
                id=f"dns_txt:{record_hash}",
                type="DNSRecord",
                name=value,
                attributes={
                    "record_type": "TXT"
                },
                depth=depth
            )

        return None

    def get_relationship_type(self, record_type):

        relationships = {
            "A": "RESOLVES_TO",
            "AAAA": "RESOLVES_TO",
            "MX": "HAS_MAIL_SERVER",
            "NS": "HAS_NAMESERVER",
            "CNAME": "ALIAS_OF",
            "TXT": "HAS_DNS_RECORD"
        }

        return relationships.get(record_type, "RELATED_TO")