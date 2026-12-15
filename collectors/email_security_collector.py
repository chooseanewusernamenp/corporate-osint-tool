import hashlib

import dns.exception
import dns.resolver

from core.entity import Entity
from core.relationship import Relationship
from core.evidence import Evidence

from collectors.base_collector import BaseCollector, CollectorResult


class EmailSecurityCollector(BaseCollector):
    """Collect SPF, DMARC and a bounded set of common DKIM selectors."""

    DKIM_SELECTORS = (
        "default",
        "selector1",
        "selector2",
        "google",
        "k1",
        "s1",
        "s2",
        "mail",
        "dkim",
        "mandrill",
        "smtp",
        "protonmail",
        "zoho",
        "everlytickey1",
        "everlytickey2",
    )

    def __init__(self):
        self.resolver = dns.resolver.Resolver()
        self.resolver.timeout = 2
        self.resolver.lifetime = 3

    @staticmethod
    def normalize_domain(domain: str) -> str:
        domain = domain.strip().lower()
        domain = domain.replace("https://", "").replace("http://", "")
        domain = domain.split("/")[0].split(":")[0]
        return domain.rstrip(".").encode("idna").decode("ascii")

    @staticmethod
    def _txt_value(answer) -> str:
        # dnspython exposes TXT chunks separately. Joining them avoids
        # treating a single logical TXT record as several fragments.
        chunks = getattr(answer, "strings", None)
        if chunks:
            return b"".join(chunks).decode("utf-8", errors="replace").strip()

        return str(answer).strip().strip('"')

    @staticmethod
    def _parse_tags(value: str) -> dict:
        tags = {}

        for item in value.split(";"):
            item = item.strip()
            if "=" not in item:
                continue

            key, tag_value = item.split("=", 1)
            tags[key.strip().lower()] = tag_value.strip()

        return tags

    def _lookup_txt(self, name: str):
        try:
            answers = self.resolver.resolve(name, "TXT")
            values = [self._txt_value(answer) for answer in answers]
            return values, "found" if values else "not_found", None

        except (dns.resolver.NXDOMAIN, dns.resolver.NoAnswer):
            return [], "not_found", None

        except dns.exception.Timeout as error:
            return [], "lookup_error", f"DNS timeout for {name}: {error}"

        except dns.resolver.NoNameservers as error:
            return [], "lookup_error", f"No nameservers available for {name}: {error}"

        except dns.exception.DNSException as error:
            return [], "lookup_error", f"DNS lookup failed for {name}: {error}"

    def _add_finding(
        self,
        result: CollectorResult,
        source_entity: Entity,
        domain: str,
        purpose: str,
        status: str,
        attributes: dict,
        method: str,
    ):
        finding_id = hashlib.sha256(
            f"{domain}|{purpose}".encode("utf-8")
        ).hexdigest()

        evidence = Evidence.create(
            source="DNS",
            method=method,
            url=None,
            confidence=1.0 if status in ("found", "present") else 0.8,
        )

        finding = Entity(
            id=f"dns_email_security:{finding_id}",
            type="DNSRecord",
            name=f"{purpose.upper()} information for {domain}",
            attributes={
                "record_type": "TXT",
                "purpose": purpose,
                "domain": domain,
                "status": status,
                **attributes,
            },
            evidence=[evidence],
            depth=source_entity.depth + 1,
        )

        relationship = Relationship(
            id=f"{source_entity.id}|HAS_EMAIL_SECURITY_RECORD|{finding.id}",
            source=source_entity.id,
            target=finding.id,
            type="HAS_EMAIL_SECURITY_RECORD",
            evidence=[evidence],
        )

        result.entities.append(finding)
        result.relationships.append(relationship)

    def collect(self, entity: Entity) -> CollectorResult:
        result = CollectorResult()

        if entity.type != "Domain":
            result.errors.append(
                f"EmailSecurityCollector cannot process {entity.type}"
            )
            return result

        # Inspect investigation roots only. Registry-discovered primary
        # websites are created at depth 0; arbitrary discovered subdomains
        # must not trigger additional SPF/DMARC/DKIM probes.
        if entity.depth != 0:
            return result

        try:
            domain = self.normalize_domain(entity.name)
        except (UnicodeError, ValueError):
            result.errors.append("Invalid domain format")
            return result

        # SPF: an SPF policy is published at the domain apex.
        spf_values, spf_lookup, spf_error = self._lookup_txt(domain)
        spf_records = [
            value for value in spf_values
            if value.strip() and value.strip().split(maxsplit=1)[0].lower() == "v=spf1"
        ]

        if spf_error:
            result.warnings.append(spf_error)

        if spf_lookup == "lookup_error":
            spf_status = "lookup_error"
        elif len(spf_records) == 0:
            spf_status = "not_found"
        elif len(spf_records) > 1:
            spf_status = "multiple_records"
            result.warnings.append(
                f"Multiple SPF records found for {domain}; this can cause SPF permerror"
            )
        else:
            spf_status = "present"

        self._add_finding(
            result,
            entity,
            domain,
            "spf",
            spf_status,
            {
                "raw_records": spf_records,
                "mechanisms": spf_records[0].split()[1:] if spf_records else [],
            },
            "SPF TXT record lookup",
        )

        # DMARC: policy is published at _dmarc.<domain>.
        dmarc_name = f"_dmarc.{domain}"
        dmarc_values, dmarc_lookup, dmarc_error = self._lookup_txt(dmarc_name)
        dmarc_records = [
            value for value in dmarc_values
            if value.split(";", 1)[0].strip().lower() == "v=dmarc1"
        ]

        if dmarc_error:
            result.warnings.append(dmarc_error)

        if dmarc_lookup == "lookup_error":
            dmarc_status = "lookup_error"
        elif not dmarc_records:
            dmarc_status = "not_found"
        elif len(dmarc_records) > 1:
            dmarc_status = "multiple_records"
            result.warnings.append(
                f"Multiple DMARC records found for {domain}"
            )
        else:
            dmarc_status = "present"

        self._add_finding(
            result,
            entity,
            domain,
            "dmarc",
            dmarc_status,
            {
                "record_name": dmarc_name,
                "raw_records": dmarc_records,
                "tags": self._parse_tags(dmarc_records[0]) if dmarc_records else {},
            },
            "DMARC TXT record lookup",
        )

        # DKIM selectors cannot generally be enumerated from DNS. Probe a
        # documented, finite list and report exactly what was tested.
        selector_results = {}
        found_selectors = {}
        selector_errors = []

        for selector in self.DKIM_SELECTORS:
            selector_name = f"{selector}._domainkey.{domain}"
            values, lookup_status, lookup_error = self._lookup_txt(selector_name)

            dkim_records = []
            for value in values:
                tags = self._parse_tags(value)
                normalized_value = value.lower().lstrip()

                has_public_key = "p" in tags
                has_dkim_markers = (
                    tags.get("v", "").lower() == "dkim1"
                    or "k" in tags
                    or normalized_value.startswith("p=")
                )

                if has_public_key and has_dkim_markers:
                    dkim_records.append(value)

            selector_results[selector] = (
                "found" if dkim_records else lookup_status
            )

            if dkim_records:
                found_selectors[selector] = dkim_records

            if lookup_error:
                selector_errors.append(lookup_error)

        if found_selectors:
            dkim_status = "found"
        elif selector_errors:
            dkim_status = "incomplete"
        else:
            dkim_status = "none_found_in_tested_selectors"

        if selector_errors:
            result.warnings.append(
                f"DKIM checks were incomplete for {domain}: "
                f"{len(selector_errors)} selector lookup(s) failed"
            )

        self._add_finding(
            result,
            entity,
            domain,
            "dkim",
            dkim_status,
            {
                "selectors_checked": list(self.DKIM_SELECTORS),
                "selector_results": selector_results,
                "found_selectors": found_selectors,
                "lookup_errors": selector_errors,
                "coverage_note": (
                    "Only the listed common selectors were checked. "
                    "No result does not prove that DKIM is absent."
                ),
            },
            "DKIM common-selector TXT lookup",
        )

        return result
