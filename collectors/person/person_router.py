from collectors.base_collector import BaseCollector, CollectorResult

from collectors.person.companies_house_person import (
    CompaniesHousePersonCollector
)
from collectors.person.brreg_person import (
    BrregPersonCollector
)
from collectors.person.companies_house_appointments import (
    CompaniesHouseAppointmentsCollector
)


class PersonCollectorRouter(BaseCollector):

    def __init__(self):
        self.organization_collectors = {
            "GB": CompaniesHousePersonCollector(),
            "NO": BrregPersonCollector()
        }
        self.person_collectors = {
            "GB": CompaniesHouseAppointmentsCollector()
        }

    def collect(self, entity):
        country = entity.attributes.get("country", "").upper()

        if entity.type == "Person":
            collector = self.person_collectors.get(country)
        else:
            collector = self.organization_collectors.get(country)

        if collector is None:
            result = CollectorResult()

            if entity.type == "Person" and country == "NO":
                message = (
                    "Brreg: reverse person-to-organization lookup is not "
                    "available through the public unauthenticated API"
                )
            else:
                message = (
                    f"No person data source configured for country: {country}"
                )

            result.warnings.append(message)
            return result

        return collector.collect(entity)
