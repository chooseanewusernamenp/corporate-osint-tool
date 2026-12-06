from abc import ABC, abstractmethod
from dataclasses import dataclass, field

from core.entity import Entity
from core.relationship import Relationship


@dataclass
class CollectorResult:
    entities: list[Entity] = field(default_factory=list)
    relationships: list[Relationship] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


class BaseCollector(ABC):

    @abstractmethod
    def collect(self, entity: Entity) -> CollectorResult:
        pass