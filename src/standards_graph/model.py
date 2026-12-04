"""Core data model for standards, editions, transitions and references.

The model deliberately records *facts about* standards (identifiers, dates,
statuses, relationships) rather than the text of the standards themselves.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from enum import Enum


class EditionStatus(str, Enum):
    """Lifecycle status of a published edition."""

    DRAFT = "draft"
    CURRENT = "current"
    SUPERSEDED = "superseded"
    WITHDRAWN = "withdrawn"

    @classmethod
    def parse(cls, value: str | None) -> "EditionStatus | None":
        if value is None:
            return None
        try:
            return cls(value.strip().lower())
        except ValueError as exc:  # pragma: no cover - message path tested via loader
            allowed = ", ".join(s.value for s in cls)
            raise ValueError(f"unknown edition status {value!r}; expected one of: {allowed}") from exc


class ReferenceKind(str, Enum):
    """How one edition depends on another."""

    NORMATIVE = "normative"      # the referenced document is indispensable
    INFORMATIVE = "informative"  # cited for information only

    @classmethod
    def parse(cls, value: str | None) -> "ReferenceKind":
        if value is None:
            return cls.NORMATIVE
        return cls(value.strip().lower())


@dataclass(frozen=True)
class Standard:
    """A standard *family*, e.g. every edition of the same document number."""

    family: str
    title: str = ""
    body: str = ""
    tags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Transition:
    """The period during which an old and a new edition may both be used."""

    from_edition: str
    to_edition: str
    starts: date | None = None
    ends: date | None = None
    note: str = ""

    def is_open(self, as_of: date) -> bool:
        """True if *as_of* falls inside the transition window."""
        if self.starts and as_of < self.starts:
            return False
        if self.ends and as_of > self.ends:
            return False
        return True

    def days_remaining(self, as_of: date) -> int | None:
        if self.ends is None:
            return None
        return (self.ends - as_of).days


@dataclass(frozen=True)
class Clause:
    """A node in an edition's clause tree. Only identifiers and short labels."""

    number: str
    label: str = ""
    children: tuple["Clause", ...] = ()

    def walk(self):
        yield self
        for child in self.children:
            yield from child.walk()


@dataclass
class Edition:
    """A single published (or draft) edition of a standard."""

    id: str
    family: str
    published: date | None = None
    withdrawn: date | None = None
    status: EditionStatus | None = None
    supersedes: list[str] = field(default_factory=list)
    superseded_by: list[str] = field(default_factory=list)
    transition_ends: date | None = None
    transition_starts: date | None = None
    clauses: tuple[Clause, ...] = ()
    notes: str = ""

    @property
    def year(self) -> int | None:
        """Edition year parsed from an ``ID:YYYY`` style identifier, if present."""
        if ":" in self.id:
            tail = self.id.rsplit(":", 1)[1]
            digits = "".join(ch for ch in tail if ch.isdigit())[:4]
            if len(digits) == 4:
                return int(digits)
        return self.published.year if self.published else None

    def effective_status(self, as_of: date) -> EditionStatus:
        """Status of the edition on a given date, derived from dates and links.

        An explicit status of ``withdrawn`` or ``draft`` always wins. Otherwise an
        edition is ``superseded`` once any successor has been published on or
        before ``as_of``; before publication it is a ``draft``.
        """
        if self.status in (EditionStatus.WITHDRAWN, EditionStatus.DRAFT):
            return self.status
        if self.withdrawn and as_of >= self.withdrawn:
            return EditionStatus.WITHDRAWN
        if self.published and as_of < self.published:
            return EditionStatus.DRAFT
        if self.status == EditionStatus.SUPERSEDED:
            return EditionStatus.SUPERSEDED
        return EditionStatus.CURRENT

    def clause_numbers(self) -> list[str]:
        return [c.number for root in self.clauses for c in root.walk()]


@dataclass(frozen=True)
class Reference:
    """A citation from one edition to another."""

    source: str
    target: str
    kind: ReferenceKind = ReferenceKind.NORMATIVE
    clause: str = ""  # optional clause in the *source* where the citation appears
