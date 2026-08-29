from __future__ import annotations

class OmegaError(Exception):
    """Base exception for the isolated HERMES Omega runtime."""

class RuntimeError(OmegaError): pass
class ConfigurationError(OmegaError): pass
class StateTransitionError(OmegaError): pass
class ToolError(OmegaError): pass
class ModelError(OmegaError): pass
class MemoryError(OmegaError): pass
class AgentError(OmegaError): pass
class PermissionError(OmegaError): pass
class TimeoutError(OmegaError): pass
class ValidationError(OmegaError): pass
class DependencyError(OmegaError): pass
