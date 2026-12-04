"""Exceptions and validation findings."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class StandardsGraphError(Exception):
    """Base class for all library errors."""


class RegisterLoadError(StandardsGraphError):
    """Raised when a register file cannot be parsed into the model."""


class UnknownEditionError(StandardsGraphError, KeyError):
    """Raised when a query names an edition that is not in the registry."""


class Severity(str, Enum):
    ERROR = "error"
    WARNING = "warning"


@dataclass(frozen=True)
class Finding:
    """A single validation finding."""

    severity: Severity
    code: str
    message: str
    subject: str = ""

    def __str__(self) -> str:  # pragma: no cover - trivial
        where = f" [{self.subject}]" if self.subject else ""
        return f"{self.severity.value.upper()} {self.code}{where}: {self.message}"
