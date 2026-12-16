import unittest

from collectors.base_collector import BaseCollector, CollectorResult
from core.entity import Entity
from core.investigation import Investigation
from engine.pivoting import PivotingEngine


class FailingCollector(BaseCollector):
    def collect(self, entity):
        result = CollectorResult()
        result.errors.append("simulated collector failure")
        return result


class CollectorDiagnosticsTests(unittest.TestCase):
    def test_collector_errors_are_saved_in_investigation(self):
        investigation = Investigation(id="diagnostics-test", target="example.com")
        investigation.add_entity(Entity(
            id="domain:example.com",
            type="Domain",
            name="example.com",
            depth=0,
        ))

        engine = PivotingEngine()
        engine.collectors = {"Domain": [FailingCollector()]}

        engine.run(investigation)

        self.assertEqual(len(investigation.collector_runs), 1)
        run = investigation.collector_runs[0]
        self.assertEqual(run["collector"], "FailingCollector")
        self.assertEqual(run["status"], "failed")
        self.assertEqual(run["errors"], ["simulated collector failure"])
        self.assertEqual(run["entities_discovered"], 0)


if __name__ == "__main__":
    unittest.main()
