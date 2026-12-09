import tempfile
import unittest

from core.entity import Entity
from core.evidence import Evidence
from core.investigation import Investigation
from core.relationship import Relationship
from storage.json_storage import JSONStorage


class InvestigationTests(unittest.TestCase):

    def test_normalizes_common_entity_values(self):
        investigation = Investigation(id="test-1", target="Example")

        domain = investigation.add_entity(Entity(
            id="domain:example.com",
            type="Domain",
            name="  EXAMPLE.COM.  ",
        ))
        ip = investigation.add_entity(Entity(
            id="ip:2001:4860:4860:0:0:0:0:8888",
            type="IP",
            name="2001:4860:4860:0:0:0:0:8888",
        ))
        organization = investigation.add_entity(Entity(
            id="org:gb:abc123",
            type="Organization",
            name="  Example   Limited ",
            attributes={
                "country": " gb ",
                "registration_number": " abc123 ",
            },
        ))

        self.assertEqual(domain.name, "example.com")
        self.assertEqual(ip.name, "2001:4860:4860::8888")
        self.assertEqual(organization.name, "Example Limited")
        self.assertEqual(organization.attributes["country"], "GB")
        self.assertEqual(
            organization.attributes["registration_number"],
            "ABC123",
        )

    def test_preserves_conflicting_attributes_and_evidence(self):
        investigation = Investigation(id="test-2", target="Example")
        first_evidence = Evidence.create(
            source="Registry A",
            method="Organization profile",
            url="https://registry-a.example/1",
        )
        second_evidence = Evidence.create(
            source="Registry B",
            method="Organization profile",
            url="https://registry-b.example/1",
        )

        investigation.add_entity(Entity(
            id="org:gb:12345678",
            type="Organization",
            name="Example Limited",
            attributes={
                "country": "GB",
                "status": "active",
                "role_status": {"director": "current"},
                "appointments": [{"role": "director", "role_status": "current"}],
                "industry_codes": [{"code": "62020"}],
            },
            evidence=[first_evidence],
        ))
        merged = investigation.add_entity(Entity(
            id="org:gb:12345678",
            type="Organization",
            name="Example Ltd",
            attributes={
                "country": "GB",
                "status": "dissolved",
                "role_status": {"director": "former"},
                "appointments": [{"role": "director", "role_status": "former"}],
                "industry_codes": [{"code": "63110"}],
                "website": "https://example.com",
            },
            evidence=[second_evidence],
        ))

        self.assertEqual(merged.attributes["status"], "active")
        self.assertEqual(merged.attributes["role_status"]["director"], "mixed")
        self.assertEqual(len(merged.attributes["appointments"]), 2)
        self.assertEqual(len(merged.attributes["industry_codes"]), 2)
        self.assertEqual(merged.attributes["website"], "https://example.com")
        self.assertEqual(len(merged.evidence), 2)
        self.assertEqual(merged.name, "Example Ltd")
        self.assertIn("Example Limited", merged.extensions["alternative_names"])
        self.assertTrue(any(
            item["field"] == "attributes.status"
            for item in investigation.conflicts
        ))
        self.assertTrue(any(
            item["field"] == "name"
            for item in investigation.conflicts
        ))

    def test_validates_relationships_and_preserves_id_conflicts(self):
        investigation = Investigation(id="test-3", target="Example")
        for entity_id in ("org:gb:1", "domain:example.com"):
            entity_type = "Organization" if entity_id.startswith("org:") else "Domain"
            investigation.add_entity(Entity(
                id=entity_id,
                type=entity_type,
                name=entity_id,
            ))

        relationship = Relationship(
            id="rel:website:1",
            source="org:gb:1",
            target="domain:example.com",
            type="HAS_WEBSITE",
        )
        investigation.add_relationship(relationship)
        self.assertEqual(investigation.validate_relationships(), [])

        investigation.add_relationship(Relationship(
            id="rel:website:1",
            source="domain:example.com",
            target="org:gb:1",
            type="ALIAS_OF",
        ))
        self.assertTrue(any(
            item["kind"] == "relationship_id_conflict"
            for item in investigation.conflicts
        ))

        investigation.add_relationship(Relationship(
            id="rel:self",
            source="org:gb:1",
            target="org:gb:1",
            type="SELF_REFERENCE",
        ))
        self.assertTrue(any(
            "self-reference" in issue
            for issue in investigation.validate_relationships()
        ))

    def test_conflicts_survive_json_round_trip(self):
        investigation = Investigation(id="test-4", target="Example")
        investigation.add_entity(Entity(
            id="org:gb:1",
            type="Organization",
            name="Example Ltd",
            attributes={"status": "active"},
        ))
        investigation.add_entity(Entity(
            id="org:gb:1",
            type="Organization",
            name="Example Limited",
            attributes={"status": "dissolved"},
        ))

        with tempfile.TemporaryDirectory() as directory:
            storage = JSONStorage(directory=directory)
            storage.save(investigation)
            loaded = storage.load("test-4")

        self.assertEqual(len(loaded.conflicts), len(investigation.conflicts))
        self.assertTrue(any(
            item["field"] == "attributes.status"
            for item in loaded.conflicts
        ))


if __name__ == "__main__":
    unittest.main()
