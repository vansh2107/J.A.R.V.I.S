"""
Thread-safe Dependency Injection (DI) container for the VERONICA subsystem.
Decouples creation from consumption and prevents circular references.
"""

from __future__ import annotations
import inspect
import threading
from typing import Any, Callable, Dict, Optional, Type, TypeVar, Union

T = TypeVar("T")


class DependencyContainerError(Exception):
    """Exception raised for errors in the Dependency Container."""
    pass


class VeronicaDI:
    """Thread-safe DI Container registry for singletons and transients."""

    _instance: Optional[VeronicaDI] = None
    _lock = threading.RLock()

    def __new__(cls) -> VeronicaDI:
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._registry = {}
                cls._instance._singletons = {}
                cls._instance._resolving = threading.local()
                cls._instance._instantiation_locks = {}
            return cls._instance

    def __init__(self) -> None:
        # Initialized once in __new__, safe to keep empty here
        pass

    @classmethod
    def reset(cls) -> None:
        """Reset the container registry. Primarily used for unit testing."""
        container = cls()
        with cls._lock:
            container._registry.clear()
            container._singletons.clear()
            container._instantiation_locks.clear()
            if hasattr(container, "_resolving"):
                if hasattr(container._resolving, "active"):
                    container._resolving.active = []

    def register_singleton(
        self,
        interface_type: Type[T],
        implementation: Union[T, Callable[..., T]],
    ) -> None:
        """Register a singleton dependency.

        Can be registered either as a pre-constructed object or a lazy callable.
        """
        with self._lock:
            self._registry[interface_type] = (implementation, True)
            # If it's already an instance, store it in singletons
            if not callable(implementation) or inspect.isclass(implementation):
                if not isinstance(implementation, type):
                    self._singletons[interface_type] = implementation

    def register_transient(
        self,
        interface_type: Type[T],
        factory: Callable[..., T],
    ) -> None:
        """Register a transient dependency. A new instance is returned on each resolution."""
        if not callable(factory):
            raise DependencyContainerError(
                f"Transient factory for {interface_type.__name__} must be a callable (e.g. function or class construct)."
            )
        with self._lock:
            self._registry[interface_type] = (factory, False)

    def resolve(self, interface_type: Type[T]) -> T:
        """Resolve and return an instance of the requested interface type with circular dependency checks."""
        # Setup thread-local resolution trace stack
        if not hasattr(self, "_resolving"):
            self._resolving = threading.local()
        if not hasattr(self._resolving, "active"):
            self._resolving.active = []

        # Circular dependency validation
        if interface_type in self._resolving.active:
            chain = " -> ".join(t.__name__ for t in self._resolving.active) + f" -> {interface_type.__name__}"
            raise DependencyContainerError(
                f"Circular dependency detected during DI resolution: {chain}"
            )

        self._resolving.active.append(interface_type)

        try:
            # 1. Quick read under global container lock
            with self._lock:
                if interface_type not in self._registry:
                    raise DependencyContainerError(
                        f"Dependency {interface_type.__name__} has not been registered in the DI Container."
                    )

                value, is_singleton = self._registry[interface_type]

                if not is_singleton:
                    # Transients don't require locks
                    pass
                else:
                    if interface_type in self._singletons:
                        return self._singletons[interface_type]

                    # Retrieve or initialize class-specific lock
                    if interface_type not in self._instantiation_locks:
                        self._instantiation_locks[interface_type] = threading.Lock()
                    type_lock = self._instantiation_locks[interface_type]

            # 2. Instantiate transients outside lock completely
            if not is_singleton:
                try:
                    return value()
                except Exception as e:
                    raise DependencyContainerError(
                        f"Failed to instantiate transient {interface_type.__name__}: {e}"
                    ) from e

            # 3. Double-checked locking under type-specific lock to prevent deadlocks
            with type_lock:
                # Re-verify under global lock
                with self._lock:
                    if interface_type in self._singletons:
                        return self._singletons[interface_type]

                # Run constructor safely outside global container lock
                if callable(value):
                    try:
                        instance = value()
                        with self._lock:
                            self._singletons[interface_type] = instance
                        return instance
                    except Exception as e:
                        raise DependencyContainerError(
                            f"Failed to instantiate lazy singleton {interface_type.__name__}: {e}"
                        ) from e
                else:
                    with self._lock:
                        self._singletons[interface_type] = value
                    return value
        finally:
            self._resolving.active.pop()


# Global accessor shortcut
container = VeronicaDI()
