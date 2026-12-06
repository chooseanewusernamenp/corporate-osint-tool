
from abc import ABC, abstractmethod

from collectors.base_collector import BaseCollector, CollectorResult


class BasePersonCollector(BaseCollector, ABC):

    @abstractmethod
    def collect(self, entity):
        pass
