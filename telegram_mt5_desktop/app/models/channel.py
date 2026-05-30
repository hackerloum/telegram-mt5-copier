from dataclasses import dataclass
from typing import Optional


@dataclass
class Channel:
    id: Optional[int]
    identifier: str
    enabled: bool = True

