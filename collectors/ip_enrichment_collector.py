import ipaddress

import dns.exception
import dns.resolver
import requests

from core.entity import Entity
from core.evidence import Evidence
from collectors.base_collector import BaseCollector, CollectorResult


class IPEnrichmentCollector(BaseCollector):
    """Enrich an existing IP entity using public RDAP, ASN and PTR data."""

    RDAP_URL = "https://rdap.org/ip/{}"
    RDAP_TIMEOUT = 10
    GEO_URL = "https://ipwho.is/{}"
    GEO_TIMEOUT = 10
    USER_AGENT = "CorporateOSINT/1.0"

    # These are labels, not proof that a particular IP is hosting a service.
    HOSTING_PROVIDERS = {
        "amazon": "Amazon Web Services",
        "aws": "Amazon Web Services",
        "google": "Google Cloud",
        "microsoft": "Microsoft Azure",
        "azure": "Microsoft Azure",
        "cloudflare": "Cloudflare",
        "akamai": "Akamai",
        "digitalocean": "DigitalOcean",
        "ovh": "OVHcloud",
        "hetzner": "Hetzner",
        "fastly": "Fastly",
        "oracle": "Oracle Cloud",
        "linode": "Akamai Connected Cloud",
    }

    def __init__(self):
        self.resolver = dns.resolver.Resolver()
        self.resolver.timeout = 3
        self.resolver.lifetime = 5
        self.geolocation_rate_limited = False

    def collect(self, entity: Entity) -> CollectorResult:
        result = CollectorResult()

        if entity.type != "IP":
            result.errors.append(
                f"IPEnrichmentCollector cannot process {entity.type}"
            )
            return result

        try:
            address = ipaddress.ip_address(entity.name.strip())
        except ValueError:
            result.errors.append(f"Invalid IP address: {entity.name}")
            return result

        enrichment = {}
        evidence = []

        if not address.is_global:
            result.warnings.append(
                f"IP geolocation and registration lookups skipped for non-global address {address}"
            )
            return result

        self._collect_rdap(str(address), enrichment, evidence, result)
        self._collect_geolocation(str(address), enrichment, evidence, result)
        self._collect_asn(address, enrichment, evidence, result)
        self._collect_ptr(address, enrichment, evidence, result)

        if not enrichment:
            return result

        extensions = dict(entity.extensions)
        existing_enrichment = dict(extensions.get("ip_enrichment", {}))
        existing_enrichment.update(enrichment)
        extensions["ip_enrichment"] = existing_enrichment

        enriched_entity = Entity(
            id=entity.id,
            type=entity.type,
            name=entity.name,
            attributes=dict(entity.attributes),
            extensions=extensions,
            evidence=list(entity.evidence) + evidence,
            depth=entity.depth,
        )
        result.entities.append(enriched_entity)
        return result

    def _collect_rdap(self, address, enrichment, evidence, result):
        url = self.RDAP_URL.format(address)

        try:
            response = requests.get(
                url,
                timeout=self.RDAP_TIMEOUT,
                headers={"User-Agent": self.USER_AGENT},
            )
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as error:
            result.warnings.append(f"RDAP lookup failed for {address}: {error}")
            return
        except ValueError:
            result.warnings.append(
                f"RDAP returned invalid JSON for {address}"
            )
            return

        fields = {
            "network_name": data.get("name"),
            "network_handle": data.get("handle"),
            "network_type": data.get("type"),
            "network_country": data.get("country"),
            "network_start": data.get("startAddress"),
            "network_end": data.get("endAddress"),
        }

        cidrs = data.get("cidr0_cidrs", [])
        if cidrs:
            prefixes = []
            for item in cidrs:
                prefix = item.get("v4prefix") or item.get("v6prefix")
                length = item.get("length")
                if prefix is not None and length is not None:
                    prefixes.append(f"{prefix}/{length}")
            if prefixes:
                fields["rdap_prefixes"] = prefixes

        owner = self._extract_network_owner(data.get("entities", []))
        if owner:
            fields["network_owner"] = owner

        for key, value in fields.items():
            if value not in (None, "", []):
                enrichment[key] = value

        provider = self._identify_hosting_provider(
            owner or data.get("name") or ""
        )
        if provider:
            enrichment["hosting_provider"] = provider
            enrichment["hosting_provider_basis"] = (
                "Matched against the RDAP network owner or network name"
            )

        if any(value not in (None, "", []) for value in fields.values()) or owner:
            evidence.append(Evidence.create(
                source="RDAP",
                method="IP network registration lookup",
                url=url,
                confidence=0.95,
            ))


    def _collect_geolocation(self, address, enrichment, evidence, result):
        """Collect approximate IP geolocation from ipwho.is."""
        if self.geolocation_rate_limited:
            return

        url = self.GEO_URL.format(address)

        try:
            response = requests.get(
                url,
                timeout=self.GEO_TIMEOUT,
                headers={"User-Agent": self.USER_AGENT},
            )
            response.raise_for_status()
            data = response.json()
        except requests.RequestException as error:
            if getattr(error.response, "status_code", None) == 429:
                self.geolocation_rate_limited = True
                result.warnings.append(
                    "IP geolocation request limit reached; "
                    "remaining geolocation lookups are skipped for this run"
                )
            else:
                result.warnings.append(
                    f"IP geolocation lookup failed for {address}: {error}"
                )
            return
        except ValueError:
            result.warnings.append(
                f"IP geolocation service returned invalid JSON for {address}"
            )
            return

        if not isinstance(data, dict):
            result.warnings.append(
                f"IP geolocation service returned an unexpected response for {address}"
            )
            return

        if data.get("success") is not True:
            result.warnings.append(
                f"IP geolocation unavailable for {address}: "
                f"{data.get('message') or 'unexpected response format'}"
            )
            return

        timezone_data = data.get("timezone") or {}
        connection = data.get("connection") or {}
        if not isinstance(timezone_data, dict):
            timezone_data = {}
        if not isinstance(connection, dict):
            connection = {}
        fields = {
            "geo_continent": data.get("continent"),
            "geo_country": data.get("country"),
            "geo_country_code": data.get("country_code"),
            "geo_region": data.get("region"),
            "geo_city": data.get("city"),
            "geo_latitude": data.get("latitude"),
            "geo_longitude": data.get("longitude"),
            "geo_timezone": timezone_data.get("id"),
            "geo_isp": connection.get("isp"),
            "geo_organization": connection.get("org"),
        }

        for key, value in fields.items():
            if value not in (None, "", []):
                enrichment[key] = value

        if any(value not in (None, "", []) for value in fields.values()):
            enrichment["geolocation_accuracy_note"] = (
                "Approximate IP geolocation; coordinates do not identify a physical address."
            )
            evidence.append(Evidence.create(
                source="ipwho.is",
                method="IP geolocation lookup",
                url=url,
                confidence=0.6,
            ))

    @staticmethod
    def _extract_network_owner(entities):
        for entity in entities or []:
            roles = entity.get("roles", [])
            if not any(role in roles for role in (
                "registrant", "administrative", "technical"
            )):
                continue

            vcard = entity.get("vcardArray", [])
            if len(vcard) < 2 or not isinstance(vcard[1], list):
                continue

            for item in vcard[1]:
                if (
                    isinstance(item, list)
                    and len(item) >= 4
                    and item[0] in ("fn", "org")
                ):
                    value = item[3]
                    if isinstance(value, list):
                        value = " ".join(str(part) for part in value)
                    if value:
                        return str(value).strip()

        return None

    @staticmethod
    def _identify_hosting_provider(owner):
        normalized = str(owner).lower()
        for marker, provider in IPEnrichmentCollector.HOSTING_PROVIDERS.items():
            if marker in normalized:
                return provider
        return None

    def _collect_asn(self, address, enrichment, evidence, result):
        query = self._cymru_query(address)

        try:
            answers = self.resolver.resolve(query, "TXT")
            values = [self._txt_value(answer) for answer in answers]
        except (
            dns.resolver.NXDOMAIN,
            dns.resolver.NoAnswer,
        ):
            result.warnings.append(
                f"No origin ASN record found for {address}"
            )
            return
        except (
            dns.exception.Timeout,
            dns.resolver.NoNameservers,
            dns.exception.DNSException,
        ) as error:
            result.warnings.append(
                f"ASN lookup failed for {address}: {error}"
            )
            return

        if not values:
            result.warnings.append(
                f"No origin ASN record found for {address}"
            )
            return

        # Team Cymru format:
        # ASN | prefix | country | registry | allocation date
        parts = [part.strip() for part in values[0].split("|")]
        if len(parts) < 5:
            result.warnings.append(
                f"Unexpected ASN response format for {address}"
            )
            return

        asn = parts[0].removeprefix("AS")
        if not asn.isdigit():
            result.warnings.append(
                f"Invalid ASN in response for {address}"
            )
            return

        enrichment.update({
            "asn": f"AS{asn}",
            "asn_prefix": parts[1],
            "asn_country": parts[2],
            "asn_registry": parts[3],
            "asn_allocated": parts[4],
        })
        evidence.append(Evidence.create(
            source="Team Cymru",
            method="Origin ASN DNS lookup",
            url="https://www.team-cymru.com/ip-asn-mapping",
            confidence=0.95,
        ))

    @staticmethod
    def _cymru_query(address):
        if address.version == 4:
            reversed_ip = ".".join(reversed(str(address).split(".")))
            return f"{reversed_ip}.origin.asn.cymru.com"

        nibbles = address.exploded.replace(":", "")
        return f"{'.'.join(reversed(nibbles))}.origin6.asn.cymru.com"

    @staticmethod
    def _txt_value(answer):
        strings = getattr(answer, "strings", None)
        if strings is not None:
            return b"".join(strings).decode("utf-8", errors="replace")
        return str(answer).strip('"')

    def _collect_ptr(self, address, enrichment, evidence, result):
        try:
            answers = self.resolver.resolve_address(str(address))
            hostnames = sorted({
                str(answer).rstrip(".")
                for answer in answers
            })
        except (
            dns.resolver.NXDOMAIN,
            dns.resolver.NoAnswer,
        ):
            return
        except (
            dns.exception.Timeout,
            dns.resolver.NoNameservers,
            dns.exception.DNSException,
        ) as error:
            result.warnings.append(
                f"Reverse DNS lookup failed for {address}: {error}"
            )
            return

        if not hostnames:
            return

        enrichment["reverse_dns"] = hostnames
        evidence.append(Evidence.create(
            source="DNS",
            method="Reverse DNS PTR lookup",
            url=None,
            confidence=1.0,
        ))
