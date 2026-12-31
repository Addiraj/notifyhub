from abc import ABC, abstractmethod
from dataclasses import dataclass

@dataclass(frozen=True)
class ProviderResult:
    message_id: str

class SkipDelivery(Exception):
    pass

class Provider(ABC):
    @abstractmethod
    def send(self, template, user, values) -> ProviderResult:
        """Send once and return an acceptance identifier, never delivery confirmation."""
