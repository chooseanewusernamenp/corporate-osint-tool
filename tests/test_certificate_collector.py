import unittest
from unittest.mock import Mock, patch

from collectors.certificate_collector import CertificateCollector
from core.entity import Entity


class CertificateCollectorTests(unittest.TestCase):
    @patch("collectors.certificate_collector.requests.get")
    def test_queries_root_once_and_records_actual_query_as_evidence(self, mock_get):
        response = Mock()
        response.raise_for_status.return_value = None
        response.json.return_value = [{
            "name_value": "www.example.com\napi.example.com\nexternal.example.net"
        }]
        mock_get.return_value = response

        result = CertificateCollector().collect(Entity(
            id="domain:example.com",
            type="Domain",
            name="example.com",
            depth=0,
        ))

        mock_get.assert_called_once()
        self.assertEqual(mock_get.call_args.kwargs["params"]["q"], "%.example.com")
        self.assertEqual(
            {entity.name for entity in result.entities},
            {"www.example.com", "api.example.com"},
        )
        self.assertTrue(result.relationships)
        for entity in result.entities:
            self.assertEqual(
                entity.evidence[0].url,
                "https://crt.sh/?q=%25.example.com&output=json",
            )

    @patch("collectors.certificate_collector.requests.get")
    def test_does_not_query_discovered_subdomains(self, mock_get):
        result = CertificateCollector().collect(Entity(
            id="domain:api.example.com",
            type="Domain",
            name="api.example.com",
            depth=1,
            attributes={"primary_website": True},
        ))

        mock_get.assert_not_called()
        self.assertEqual(result.entities, [])
        self.assertEqual(result.relationships, [])


if __name__ == "__main__":
    unittest.main()
