"""Exception types raised by AgentOS."""

from __future__ import annotations


class AgentOSError(Exception):
    """Base class for all AgentOS errors."""


class PolicyError(AgentOSError):
    """A policy is invalid, or no policy could be resolved for the task (fail closed)."""


class PolicyViolationError(AgentOSError):
    """Raised if an item that policy denies reached the final selection.

    This is a defense-in-depth check and indicates a bug in AgentOS or in a custom component.
    """


class SourceError(AgentOSError):
    """A context source failed while strict mode is enabled."""
