import unittest
from unittest.mock import patch

from core.entity import Entity
from core.investigation import Investigation
from engine.pivoting import PivotingEngine
from collectors.base_collector import CollectorResult
from collectors.certificate_collector import CertificateCollector
from core.normalizer import EntityNormalizer


class FakeOrganizationCollector:
    def collect(self, entity):
        enriched = Entity(
            id=entity.id,
            type="Organization",
            name=entity.name,
            attributes={
                **entity.attributes,
                "website": "https://www.example.no/about"
            },
            evidence=list(entity.evidence),
            depth=entity.depth
        )
        return CollectorResult(entities=[enriched])


class FakeDomainCollector:
    def __init__(self):
        self.seen = []

    def collect(self, entity):
        self.seen.append(entity.name)
        return CollectorResult()


class WebsitePivotTests(unittest.TestCase):
    def test_registry_website_becomes_domain_and_is_collected(self):
        investigation = Investigation(id="website-test", target="Example AS")
        investigation.add_entity(Entity(
            id="org:no:123456789",
            type="Organization",
            name="Example AS",
            attributes={"country": "NO", "registration_number": "123456789"},
            depth=0
        ))

        domain_collector = FakeDomainCollector()
        engine = PivotingEngine()
        engine.collectors = {
            "Organization": [FakeOrganizationCollector()],
            "Domain": [domain_collector, CertificateCollector()]
        }

        with patch.object(
            CertificateCollector,
            "collect",
            autospec=True,
            return_value=CollectorResult()
        ) as certificate_collect:
            engine.run(investigation)

        certificate_collect.assert_called_once()
        self.assertEqual(
            certificate_collect.call_args.args[1].name,
            "example.no"
        )

        self.assertIn("domain:example.no", investigation.entities)
        domain = investigation.entities["domain:example.no"]
        self.assertEqual(domain.depth, 0)
        self.assertTrue(domain.attributes["primary_website"])
        self.assertEqual(domain_collector.seen, ["example.no"])

        website_links = [
            relationship for relationship in investigation.relationships.values()
            if relationship.type == "HAS_WEBSITE"
        ]
        self.assertEqual(len(website_links), 1)
        self.assertEqual(website_links[0].source, "org:no:123456789")
        self.assertEqual(website_links[0].target, "domain:example.no")

    def test_www_and_apex_normalize_to_same_primary_domain(self):
        self.assertEqual(
            EntityNormalizer.normalize_primary_domain("https://www.kahoot.com/path"),
            "kahoot.com"
        )
        self.assertEqual(
            EntityNormalizer.normalize_primary_domain("kahoot.com"),
            "kahoot.com"
        )
        self.assertEqual(
            EntityNormalizer.normalize_primary_domain("portal.kahoot.com"),
            "portal.kahoot.com"
        )

    def test_rejects_non_domain_website_values(self):
        for website in ("", "localhost", "127.0.0.1", "not a url"):
            organization = Entity(
                id="org:no:1",
                type="Organization",
                name="Example AS",
                attributes={"website": website}
            )
            self.assertIsNone(PivotingEngine._website_domain(organization))


if __name__ == "__main__":
    unittest.main()
