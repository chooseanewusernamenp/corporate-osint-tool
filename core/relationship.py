
from dataclasses import dataclass, field
from typing import Any


@dataclass
class Relationship:
    id: str
    source: str
    target: str
    type: str
    attributes: dict = field(default_factory=dict)
    evidence: list = field(default_factory=list)
