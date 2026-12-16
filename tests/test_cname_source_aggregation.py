import unittest
from unittest.mock import patch

import dns.resolver

from collectors.domain_collector import DomainCollector
from core.entity import Entity
from core.investigation import Investigation


class CnameSourceAggregationTests(unittest.TestCase):
    def test_shared_cname_target_keeps_sources_on_relationships(self):
        collector = DomainCollector()

        def resolve(domain, record_type):
            if record_type == "CNAME":
                return ["shared.cdn.example.net."]
            raise dns.resolver.NoAnswer()

        investigation = Investigation(id="cname-test", target="example")
        sources = [
            Entity(id="domain:results.example.com", type="Domain",
                   name="results.example.com", depth=0),
            Entity(id="domain:access.example.com", type="Domain",
                   name="access.example.com", depth=0),
        ]
        for source in sources:
            investigation.add_entity(source)

        with patch.object(collector.resolver, "resolve", side_effect=resolve):
            for source in sources:
                result = collector.collect(source)
                for discovered in result.entities:
                    investigation.add_entity(discovered)
                for relationship in result.relationships:
                    investigation.add_relationship(relationship)

        target = investigation.entities["domain:shared.cdn.example.net"]
        self.assertEqual(
            target.attributes["cname_sources"],
            ["results.example.com", "access.example.com"],
        )
        self.assertEqual(
            target.attributes["infrastructure_scopes"],
            ["external_domain"],
        )
        self.assertNotIn("cname_source", target.attributes)

        cname_relationships = [
            relationship
            for relationship in investigation.relationships.values()
            if relationship.type == "ALIAS_OF"
        ]
        self.assertEqual(len(cname_relationships), 2)
        self.assertEqual(
            {
                relationship.attributes["cname_source"]
                for relationship in cname_relationships
            },
            {"results.example.com", "access.example.com"},
        )
        self.assertTrue(all(
            relationship.attributes["infrastructure_scope"] == "external_domain"
            for relationship in cname_relationships
        ))
        self.assertEqual(investigation.conflicts, [])


if __name__ == "__main__":
    unittest.main()
