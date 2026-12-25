import unittest
from unittest.mock import patch

from collectors.certificate_collector import CertificateCollector
from core.entity import Entity


class FakeResponse:
    def __init__(self, data):
        self.data = data

    def raise_for_status(self):
        return None

    def json(self):
        return self.data


class CertificateCollectorRetryTests(unittest.TestCase):
    def setUp(self):
        self.collector = CertificateCollector()
        self.root = Entity(
            id="domain:kahoot.com",
            type="Domain",
            name="kahoot.com",
            depth=0,
        )

    @patch("collectors.certificate_collector.time.sleep")
    @patch("collectors.certificate_collector.requests.get")
    def test_retries_http_200_empty_result_then_collects_certificates(
        self, mock_get, _mock_sleep
    ):
        mock_get.side_effect = [
            FakeResponse([]),
            FakeResponse([{"name_value": "play.kahoot.com\nwww.kahoot.com"}]),
        ]

        result = self.collector.collect(self.root)

        self.assertEqual(mock_get.call_count, 2)
        self.assertEqual(
            {entity.name for entity in result.entities},
            {"play.kahoot.com", "www.kahoot.com"},
        )
        self.assertEqual(result.warnings, [])
        self.assertEqual(result.errors, [])

    @patch("collectors.certificate_collector.time.sleep")
    @patch("collectors.certificate_collector.requests.get")
    def test_warns_when_all_successful_responses_are_empty(
        self, mock_get, _mock_sleep
    ):
        mock_get.side_effect = [FakeResponse([]), FakeResponse([]), FakeResponse([])]

        result = self.collector.collect(self.root)

        self.assertEqual(mock_get.call_count, 3)
        self.assertEqual(result.entities, [])
        self.assertEqual(result.relationships, [])
        self.assertEqual(result.errors, [])
        self.assertTrue(any("after 3 attempts" in item for item in result.warnings))

    @patch("collectors.certificate_collector.requests.get")
    def test_non_root_domains_are_not_queried(self, mock_get):
        subdomain = Entity(
            id="domain:play.kahoot.com",
            type="Domain",
            name="play.kahoot.com",
            depth=1,
        )

        result = self.collector.collect(subdomain)

        mock_get.assert_not_called()
        self.assertEqual(result.entities, [])
        self.assertEqual(result.warnings, [])


if __name__ == "__main__":
    unittest.main()
