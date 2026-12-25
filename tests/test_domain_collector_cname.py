import unittest

import dns.resolver

from collectors.domain_collector import DomainCollector
from core.entity import Entity


class FakeAnswer:
    def __str__(self):
        return "d1w3uy26ize0z8.cloudfront.net."


class FakeResolver:
    def resolve(self, name, record_type):
        if record_type == "CNAME":
            return [FakeAnswer()]
        raise dns.resolver.NoAnswer


class DomainCollectorCnameTests(unittest.TestCase):
    def test_external_cname_is_marked_as_external_infrastructure(self):
        collector = DomainCollector()
        collector.resolver = FakeResolver()

        result = collector.collect(Entity(
            id="domain:www.example.com",
            type="Domain",
            name="www.example.com",
            depth=1,
        ))

        cname_entity = next(
            entity for entity in result.entities
            if entity.name == "d1w3uy26ize0z8.cloudfront.net"
        )
        cname_relationship = next(
            relationship for relationship in result.relationships
            if relationship.type == "ALIAS_OF"
        )

        self.assertEqual(
            cname_entity.attributes["infrastructure_scope"],
            "external_domain",
        )
        self.assertEqual(
            cname_entity.attributes["cname_source"],
            "www.example.com",
        )
        self.assertEqual(
            cname_relationship.attributes["infrastructure_scope"],
            "external_domain",
        )
        self.assertEqual(
            cname_relationship.attributes["relationship_context"],
            "CNAME target outside source domain",
        )


if __name__ == "__main__":
    unittest.main()
