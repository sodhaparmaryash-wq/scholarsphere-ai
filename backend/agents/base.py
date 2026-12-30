"""Shared base types for the agentic research workflow."""
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any


@dataclass
class AgentResult:
    agent: str
    summary: str
    data: dict[str, Any] = field(default_factory=dict)
    duration_ms: int = 0


class BaseAgent(ABC):
    """Each agent has one defined responsibility and its own service module."""

    name: str = "BaseAgent"
    description: str = ""

    @abstractmethod
    def run(self, context: dict) -> AgentResult:
        raise NotImplementedError
