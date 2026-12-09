import unittest

from collectors.email_security_collector import EmailSecurityCollector
from core.entity import Entity


class FakeTXTAnswer:
    def __init__(self, value):
        self.strings = (value.encode("utf-8"),)


class FakeResolver:
    def __init__(self, records):
        self.records = records
        self.queries = []

    def resolve(self, name, record_type):
        self.queries.append((name, record_type))
        return [
            FakeTXTAnswer(value)
            for value in self.records.get(name, [])
        ]


class EmailSecurityCollectorTests(unittest.TestCase):

    def setUp(self):
        self.collector = EmailSecurityCollector()

    def test_collects_spf_dmarc_and_dkim(self):
        domain = "example.test"
        self.collector.resolver = FakeResolver({
            domain: [
                "google-site-verification=example",
                "v=spf1 include:_spf.example.test -all",
            ],
            f"_dmarc.{domain}": [
                "v=DMARC1; p=reject; rua=mailto:dmarc@example.test",
            ],
            f"selector1._domainkey.{domain}": [
                "v=DKIM1; k=rsa; p=PUBLICKEY",
            ],
        })

        result = self.collector.collect(Entity(
            id=f"domain:{domain}",
            type="Domain",
            name=domain,
            depth=0,
        ))

        findings = {
            entity.attributes["purpose"]: entity
            for entity in result.entities
        }

        self.assertEqual(set(findings), {"spf", "dmarc", "dkim"})
        self.assertEqual(findings["spf"].attributes["status"], "present")
        self.assertEqual(
            findings["spf"].attributes["mechanisms"],
            ["include:_spf.example.test", "-all"],
        )
        self.assertEqual(findings["dmarc"].attributes["status"], "present")
        self.assertEqual(
            findings["dmarc"].attributes["tags"]["p"],
            "reject",
        )
        self.assertEqual(findings["dkim"].attributes["status"], "found")
        self.assertIn(
            "selector1",
            findings["dkim"].attributes["found_selectors"],
        )
        self.assertEqual(len(result.relationships), 3)
        self.assertFalse(result.errors)

    def test_ignores_empty_txt_records_when_checking_spf(self):
        domain = "example.test"
        self.collector.resolver = FakeResolver({
            domain: [
                "",
                "google-site-verification=example",
            ],
        })

        result = self.collector.collect(Entity(
            id=f"domain:{domain}",
            type="Domain",
            name=domain,
            depth=0,
        ))

        spf = next(
            entity for entity in result.entities
            if entity.attributes["purpose"] == "spf"
        )

        self.assertEqual(spf.attributes["status"], "not_found")
        self.assertFalse(result.errors)

    def test_reports_multiple_spf_records(self):
        domain = "example.test"
        self.collector.resolver = FakeResolver({
            domain: [
                "v=spf1 -all",
                "v=spf1 ~all",
            ],
        })

        result = self.collector.collect(Entity(
            id=f"domain:{domain}",
            type="Domain",
            name=domain,
            depth=0,
        ))

        spf = next(
            entity for entity in result.entities
            if entity.attributes["purpose"] == "spf"
        )

        self.assertEqual(spf.attributes["status"], "multiple_records")
        self.assertTrue(any("Multiple SPF records" in item for item in result.warnings))

    def test_skips_non_root_domains(self):
        resolver = FakeResolver({})
        self.collector.resolver = resolver

        result = self.collector.collect(Entity(
            id="domain:sub.example.test",
            type="Domain",
            name="sub.example.test",
            depth=1,
        ))

        self.assertEqual(result.entities, [])
        self.assertEqual(result.relationships, [])
        self.assertEqual(resolver.queries, [])


if __name__ == "__main__":
    unittest.main()
