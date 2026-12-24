import unittest

from core.entity import Entity
from engine.pivoting import PivotingEngine


class InferredWebsitePivotTests(unittest.TestCase):
    def test_search_discovered_website_is_marked_as_possible(self):
        organization = Entity(
            id="org:gb:01234567",
            type="Organization",
            name="Example Widgets Limited",
            attributes={
                "website": "https://example.co.uk/",
                "website_source": "search",
                "website_confidence": 0.9,
            },
            depth=0,
        )

        domain, relationship = PivotingEngine._website_domain(organization)

        self.assertEqual(domain.id, "domain:example.co.uk")
        self.assertEqual(
            domain.attributes["discovery_method"],
            "organization_search_website",
        )
        self.assertEqual(relationship.type, "POSSIBLE_WEBSITE")


if __name__ == "__main__":
    unittest.main()
