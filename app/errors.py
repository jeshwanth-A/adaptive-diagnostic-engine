from __future__ import annotations


class DataIntegrityError(Exception):
    """Raised when persisted MongoDB data is malformed."""


class SessionConflictError(Exception):
    """Raised when two requests try to update the same session concurrently."""
