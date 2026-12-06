from dataclasses import dataclass, field
from typing import Any


@dataclass
class Entity:
    id: str
    type: str
    name: str
    attributes: dict[str, Any] = field(default_factory=dict)
    extensions: dict[str, Any] = field(default_factory=dict)
    evidence: list = field(default_factory=list)
    depth: int = 0
