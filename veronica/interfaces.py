"""
Unified contracts and interfaces for the VERONICA subsystem.
Defines typing protocols and abstract base classes for modular components.
"""

from __future__ import annotations
import abc
from typing import Any, Callable, Dict, List, Optional, Protocol, Union


class ILifecycle(abc.ABC):
    """Interface for services that have a boot and shutdown sequence."""

    @abc.abstractmethod
    async def initialize(self) -> None:
        """Boot sequence for the service. Prepare connections, warm caches."""
        pass

    @abc.abstractmethod
    async def shutdown(self) -> None:
        """Graceful shutdown sequence. Flush logs, close sockets."""
        pass


class IDatabase(ILifecycle, abc.ABC):
    """Database interface supporting async, SQL-compatible operations (SQLite and Postgres)."""

    @abc.abstractmethod
    async def execute(self, query: str, params: Optional[Union[dict, tuple]] = None) -> int:
        """Execute a write query (INSERT, UPDATE, DELETE) and return affected row count."""
        pass

    @abc.abstractmethod
    async def fetch_all(self, query: str, params: Optional[Union[dict, tuple]] = None) -> List[Dict[str, Any]]:
        """Fetch all records matching the query."""
        pass

    @abc.abstractmethod
    async def fetch_one(self, query: str, params: Optional[Union[dict, tuple]] = None) -> Optional[Dict[str, Any]]:
        """Fetch a single record matching the query or None."""
        pass

    @abc.abstractmethod
    async def execute_script(self, script: str) -> None:
        """Execute multiple semicolon-separated SQL statements."""
        pass


class IEvent(Protocol):
    """Structural protocol for an event within the ecosystem."""
    event_type: str
    payload: Dict[str, Any]
    event_id: str
    timestamp: float
    source_agent: str
    priority: Any
    correlation_id: Optional[str]
    session_id: Optional[str]
    subsystem: str

    def to_dict(self) -> Dict[str, Any]:
        ...


class IEventBus(abc.ABC):
    """Interface for subscribing, unsubscribing, and publishing to the event bus."""

    @abc.abstractmethod
    def subscribe(self, event_type: str, callback: Callable[..., Any], handler_order: int = 100) -> None:
        """Subscribe to a specific topic or wildcard '*'."""
        pass

    @abc.abstractmethod
    def unsubscribe(self, event_type: str, callback: Callable[..., Any]) -> None:
        """Unsubscribe from a topic."""
        pass

    @abc.abstractmethod
    def publish(
        self,
        event: Union[IEvent, str],
        payload: Optional[Dict[str, Any]] = None,
        priority: Any = None,
        source: str = "veronica",
        correlation_id: Optional[str] = None,
        subsystem: Optional[str] = None,
        session_id: Optional[str] = None,
    ) -> str:
        """Publish an event to subscribers and return event_id."""
        pass


class ICognitiveEngine(ILifecycle, abc.ABC):
    """Cognitive processing layer. Tracks context and formulates thoughts."""

    @abc.abstractmethod
    async def register_observation(self, obs_type: str, payload: Dict[str, Any], importance: float = 0.5) -> str:
        """Log a short-term observation into the cognitive layer."""
        pass

    @abc.abstractmethod
    async def formulate_thought(self, trigger_event: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        """Run cognitive thought cycles to evaluate active observations and formulate steps."""
        pass


class IBehavioralEngine(ILifecycle, abc.ABC):
    """Personality and tone adaptation layer."""

    @abc.abstractmethod
    async def get_personality_profile(self) -> Dict[str, float]:
        """Retrieve current personality values (e.g., warmth, professional, humor, proactivity)."""
        pass

    @abc.abstractmethod
    async def drift_personality(self, trigger: str, magnitude: float) -> Dict[str, float]:
        """Slightly drift personality state based on interaction triggers or context dynamics."""
        pass

    @abc.abstractmethod
    async def generate_prompt_augment(self) -> str:
        """Generate prompt instructions representing VERONICA's current persona to append to LLMs."""
        pass


class IInitiativeEngine(ILifecycle, abc.ABC):
    """Autonomous initiative and proactive suggestion engine."""

    @abc.abstractmethod
    async def evaluate_initiative(self, context: Dict[str, Any]) -> Optional[Dict[str, Any]]:
        """Evaluate if an autonomous initiative should be fired based on the context."""
        pass

    @abc.abstractmethod
    async def record_initiative_feedback(self, initiative_id: str, feedback: str) -> None:
        """Record user response to initiative (e.g. accepted, ignored, rejected) for reinforcement learning."""
        pass


class IMemoryEngine(ILifecycle, abc.ABC):
    """Continuity and background memory consolidation layer."""

    @abc.abstractmethod
    async def add_long_term_memory(self, category: str, summary: str, details: Optional[str] = None, importance: float = 0.5) -> str:
        """Write a consolidated long-term memory node directly."""
        pass

    @abc.abstractmethod
    async def query_relevant_memories(self, context_query: str, limit: int = 5) -> List[Dict[str, Any]]:
        """Query memory database for long-term items relevant to the contextual query."""
        pass

    @abc.abstractmethod
    async def consolidate_observations(self) -> int:
        """Background worker function: consolidate short-term observations into long-term memories."""
        pass
