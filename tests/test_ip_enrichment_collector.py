import unittest
from unittest.mock import Mock, patch

import dns.resolver

from collectors.ip_enrichment_collector import IPEnrichmentCollector
from core.entity import Entity


class FakeTXTAnswer:
    def __init__(self, value):
        self.strings = (value.encode("utf-8"),)


class FakePTRAnswer:
    def __init__(self, value):
        self.value = value

    def __str__(self):
        return self.value


class FakeResolver:
    def __init__(self, txt_records=None, ptr_records=None):
        self.txt_records = txt_records or {}
        self.ptr_records = ptr_records or {}
        self.queries = []

    def resolve(self, name, record_type):
        self.queries.append((name, record_type))
        if name not in self.txt_records:
            raise dns.resolver.NoAnswer
        return [FakeTXTAnswer(value) for value in self.txt_records[name]]

    def resolve_address(self, address):
        self.queries.append((address, "PTR"))
        if address not in self.ptr_records:
            raise dns.resolver.NoAnswer
        return [FakePTRAnswer(value) for value in self.ptr_records[address]]


class IPEnrichmentCollectorTests(unittest.TestCase):

    def setUp(self):
        self.collector = IPEnrichmentCollector()

    @patch("collectors.ip_enrichment_collector.requests.get")
    def test_enriches_existing_ipv4_entity(self, mock_get):
        ip = "8.8.8.8"
        mock_response = Mock()
        mock_response.json.return_value = {
            "name": "GOOGLE",
            "handle": "NET-8-8-8-0-1",
            "type": "DIRECT ALLOCATION",
            "country": "US",
            "startAddress": "8.8.8.0",
            "endAddress": "8.8.8.255",
            "cidr0_cidrs": [{"v4prefix": "8.8.8.0", "length": 24}],
            "entities": [{
                "roles": ["registrant"],
                "vcardArray": ["vcard", [
                    ["fn", {}, "text", "Google LLC"],
                ]],
            }],
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response

        query = self.collector._cymru_query(__import__("ipaddress").ip_address(ip))
        self.collector.resolver = FakeResolver(
            txt_records={
                query: ["15169 | 8.8.8.0/24 | US | arin | 2000-03-30"],
            },
            ptr_records={ip: ["dns.google."]},
        )
        original = Entity(
            id=f"ip:{ip}",
            type="IP",
            name=ip,
            attributes={"source_record": "A"},
            depth=1,
        )

        result = self.collector.collect(original)

        self.assertEqual(len(result.entities), 1)
        enriched = result.entities[0]
        self.assertEqual(enriched.id, original.id)
        self.assertEqual(enriched.type, "IP")
        details = enriched.extensions["ip_enrichment"]
        self.assertEqual(details["network_owner"], "Google LLC")
        self.assertEqual(details["asn"], "AS15169")
        self.assertEqual(details["asn_prefix"], "8.8.8.0/24")
        self.assertEqual(details["reverse_dns"], ["dns.google"])
        self.assertEqual(details["hosting_provider"], "Google Cloud")
        self.assertEqual(enriched.attributes, original.attributes)
        self.assertEqual(len(enriched.evidence), 3)
        self.assertFalse(result.errors)


    @patch("collectors.ip_enrichment_collector.requests.get")
    def test_collects_approximate_ip_geolocation(self, mock_get):
        rdap_response = Mock()
        rdap_response.json.return_value = {"name": "EXAMPLE-NET"}
        rdap_response.raise_for_status.return_value = None

        geo_response = Mock()
        geo_response.json.return_value = {
            "success": True,
            "continent": "Europe",
            "country": "Poland",
            "country_code": "PL",
            "region": "Mazovia",
            "city": "Warsaw",
            "latitude": 52.2297,
            "longitude": 21.0122,
            "timezone": {"id": "Europe/Warsaw"},
            "connection": {
                "isp": "Example ISP",
                "org": "Example Network",
            },
        }
        geo_response.raise_for_status.return_value = None
        mock_get.side_effect = [rdap_response, geo_response]

        query = self.collector._cymru_query(
            __import__("ipaddress").ip_address("8.8.4.4")
        )
        self.collector.resolver = FakeResolver(
            txt_records={
                query: ["15169 | 8.8.4.0/24 | US | arin | 2000-03-30"],
            },
        )

        result = self.collector.collect(Entity(
            id="ip:8.8.4.4",
            type="IP",
            name="8.8.4.4",
            depth=1,
        ))

        details = result.entities[0].extensions["ip_enrichment"]
        self.assertEqual(details["geo_country_code"], "PL")
        self.assertEqual(details["geo_city"], "Warsaw")
        self.assertEqual(details["geo_timezone"], "Europe/Warsaw")
        self.assertIn("Approximate IP geolocation", details["geolocation_accuracy_note"])
        self.assertTrue(any(item.source == "ipwho.is" for item in result.entities[0].evidence))
        self.assertFalse(result.errors)


    @patch("collectors.ip_enrichment_collector.requests.get")
    def test_stops_geolocation_lookups_after_rate_limit(self, mock_get):
        import requests

        response = Mock()
        response.status_code = 429
        error = requests.HTTPError("rate limited", response=response)
        mock_get.side_effect = error

        result = type("Result", (), {"warnings": []})()
        self.collector._collect_geolocation("8.8.8.8", {}, [], result)
        self.assertTrue(self.collector.geolocation_rate_limited)

        mock_get.reset_mock()
        self.collector._collect_geolocation("1.1.1.1", {}, [], result)
        self.assertFalse(mock_get.called)

    @patch("collectors.ip_enrichment_collector.requests.get")
    def test_skips_external_enrichment_for_non_global_ip(self, mock_get):
        result = self.collector.collect(Entity(
            id="ip:192.168.1.1",
            type="IP",
            name="192.168.1.1",
        ))
        self.assertEqual(result.entities, [])
        self.assertFalse(mock_get.called)
        self.assertTrue(any("non-global" in item for item in result.warnings))

    def test_rejects_invalid_ip(self):
        result = self.collector.collect(Entity(
            id="ip:not-an-ip",
            type="IP",
            name="not-an-ip",
        ))
        self.assertEqual(result.entities, [])
        self.assertTrue(any("Invalid IP" in error for error in result.errors))

    def test_builds_ipv6_cymru_query(self):
        import ipaddress
        address = ipaddress.ip_address("2001:4860:4860::8888")
        query = self.collector._cymru_query(address)
        self.assertTrue(query.endswith(".origin6.asn.cymru.com"))
        nibble_prefix = query.split(".origin6.asn.cymru.com")[0]
        self.assertEqual(nibble_prefix.count("."), 31)

    def test_handles_rdap_failure_but_keeps_asn_and_ptr(self):
        import ipaddress
        ip = "1.1.1.1"
        query = self.collector._cymru_query(ipaddress.ip_address(ip))
        self.collector.resolver = FakeResolver(
            txt_records={query: ["13335 | 1.1.1.0/24 | AU | apnic | 2011-08-11"]},
            ptr_records={ip: ["one.one.one.one."]},
        )

        with patch(
            "collectors.ip_enrichment_collector.requests.get",
            side_effect=__import__("requests").RequestException("offline"),
        ):
            result = self.collector.collect(Entity(
                id=f"ip:{ip}",
                type="IP",
                name=ip,
                depth=1,
            ))

        self.assertEqual(len(result.entities), 1)
        details = result.entities[0].extensions["ip_enrichment"]
        self.assertEqual(details["asn"], "AS13335")
        self.assertEqual(details["reverse_dns"], ["one.one.one.one"])
        self.assertTrue(any("RDAP lookup failed" in item for item in result.warnings))


if __name__ == "__main__":
    unittest.main()
