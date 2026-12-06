
from collectors.base_collector import BaseCollector, CollectorResult

from collectors.organization.companies_house_organization import (
    CompaniesHouseOrganizationCollector
)
from collectors.organization.brreg_organization import (
    BrregOrganizationCollector
)
from collectors.organization_collector import OrganizationCollector


class OrganizationCollectorRouter(BaseCollector):

    def __init__(self):
        self.collectors = {
            "FI": OrganizationCollector(),
            "GB": CompaniesHouseOrganizationCollector(),
            "NO": BrregOrganizationCollector()
        }

    def collect(self, entity):
        country = entity.attributes.get("country", "").upper()

        collector = self.collectors.get(country)

        if collector is None:
            result = CollectorResult()

            result.warnings.append(
                f"No organization data source configured for country: {country}"
            )

            return result

        return collector.collect(entity)
