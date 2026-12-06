
from collectors.base_collector import BaseCollector, CollectorResult

from collectors.person.companies_house_person import (
    CompaniesHousePersonCollector
)

from collectors.person.brreg_person import (
    BrregPersonCollector
)


class PersonCollectorRouter(BaseCollector):

    def __init__(self):
        self.collectors = {
            "GB": CompaniesHousePersonCollector(),
            "NO": BrregPersonCollector()
        }

    def collect(self, entity):
        country = entity.attributes.get("country", "").upper()

        collector = self.collectors.get(country)

        if collector is None:
            result = CollectorResult()

            result.warnings.append(
                f"No person data source configured for country: {country}"
            )

            return result

        return collector.collect(entity)
