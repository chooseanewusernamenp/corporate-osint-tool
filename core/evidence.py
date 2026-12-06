from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Optional


@dataclass
class Evidence:

    source: str
    method: str
    collected_at: str

    url: Optional[str] = None
    confidence: Optional[float] = None

    @classmethod
    def create(cls, source, method, url=None, confidence=None):

        return cls(
            source=source,
            method=method,
            collected_at=datetime.now(timezone.utc).isoformat(),
            url=url,
            confidence=confidence
        )
