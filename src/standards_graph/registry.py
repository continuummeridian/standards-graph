"""The Registry: the queryable graph of standards and editions."""

from __future__ import annotations

from collections import defaultdict, deque
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from .errors import Finding, Severity, UnknownEditionError
from .loader import load_yaml, parse_register
from .model import Edition, EditionStatus, Reference, ReferenceKind, Standard, Transition


@dataclass(frozen=True)
class ImpactPath:
    """A route by which a change to one edition reaches another."""

    edition: str
    depth: int
    via: tuple[str, ...]
    normative_only: bool


class Registry:
    """An in-memory graph of standards, editions, transitions and references."""

    def __init__(
        self,
        standards: Mapping[str, Standard],
        editions: Mapping[str, Edition],
        transitions: Iterable[Transition] = (),
        references: Iterable[Reference] = (),
    ) -> None:
        self.standards: dict[str, Standard] = dict(standards)
        self.editions: dict[str, Edition] = dict(editions)
        self.transitions: list[Transition] = list(transitions)
        self.references: list[Reference] = list(references)
        self._cited_by: dict[str, list[Reference]] = defaultdict(list)
        self._cites: dict[str, list[Reference]] = defaultdict(list)
        for ref in self.references:
            self._cited_by[ref.target].append(ref)
            self._cites[ref.source].append(ref)

    # ------------------------------------------------------------------ build
    @classmethod
    def from_yaml(cls, path: str | Path) -> Registry:
        return cls(*load_yaml(path))

    @classmethod
    def from_dict(cls, data: Mapping) -> Registry:
        return cls(*parse_register(data))

    # ---------------------------------------------------------------- lookups
    def __contains__(self, edition_id: str) -> bool:
        return edition_id in self.editions

    def __len__(self) -> int:
        return len(self.editions)

    def edition(self, edition_id: str) -> Edition:
        try:
            return self.editions[edition_id]
        except KeyError as exc:
            raise UnknownEditionError(edition_id) from exc

    def family_editions(self, family: str) -> list[Edition]:
        """All editions of a family, oldest first."""
        eds = [e for e in self.editions.values() if e.family == family]
        return sorted(eds, key=lambda e: (e.published or date.min, e.id))

    def families(self) -> list[str]:
        return sorted({e.family for e in self.editions.values()} | set(self.standards))

    # ---------------------------------------------------------------- status
    def status(self, edition_id: str, as_of: date) -> EditionStatus:
        ed = self.edition(edition_id)
        base = ed.effective_status(as_of)
        if base is EditionStatus.CURRENT:
            for succ in ed.superseded_by:
                s = self.editions.get(succ)
                if s and s.published and s.published <= as_of:
                    return EditionStatus.SUPERSEDED
        return base

    def current_edition(self, family: str, as_of: date | None = None) -> str | None:
        """The newest edition of ``family`` that is current on ``as_of``."""
        as_of = as_of or date.max
        current = [
            e for e in self.family_editions(family) if self.status(e.id, as_of) is EditionStatus.CURRENT
        ]
        return current[-1].id if current else None

    def superseded(self, as_of: date) -> list[Edition]:
        return [e for e in self.editions.values() if self.status(e.id, as_of) is EditionStatus.SUPERSEDED]

    def lineage(self, edition_id: str) -> list[str]:
        """Follow supersession backwards then forwards: the full edition chain."""
        self.edition(edition_id)
        back: list[str] = []
        cur = edition_id
        seen = {cur}
        while True:
            prev = [p for p in self.editions[cur].supersedes if p in self.editions and p not in seen]
            if not prev:
                break
            cur = min(prev)
            seen.add(cur)
            back.append(cur)
        fwd: list[str] = []
        cur = edition_id
        while True:
            nxt = [n for n in self.editions[cur].superseded_by if n not in seen]
            if not nxt:
                break
            cur = min(nxt)
            seen.add(cur)
            fwd.append(cur)
        return list(reversed(back)) + [edition_id] + fwd

    # ------------------------------------------------------------ transitions
    def open_transitions(self, as_of: date) -> list[Transition]:
        """Transitions with a declared end date whose window contains ``as_of``.

        A supersession recorded without an end date has no declared overlap
        period, so it is not reported as an open transition.
        """
        return [t for t in self.transitions if t.ends is not None and t.is_open(as_of)]

    def upcoming_deadlines(self, as_of: date, within_days: int = 365) -> list[Transition]:
        """Transitions whose end date falls between ``as_of`` and ``as_of + within_days``."""
        out = []
        for t in self.transitions:
            rem = t.days_remaining(as_of)
            if rem is not None and 0 <= rem <= within_days:
                out.append(t)
        return sorted(out, key=lambda t: (t.ends, t.from_edition))

    # ----------------------------------------------------------- references
    def cites(self, edition_id: str) -> list[Reference]:
        return list(self._cites.get(edition_id, []))

    def cited_by(self, edition_id: str) -> list[Reference]:
        return list(self._cited_by.get(edition_id, []))

    def impacted_by(
        self, edition_id: str, *, normative_only: bool = True, max_depth: int | None = None
    ) -> list[ImpactPath]:
        """Editions that (transitively) cite ``edition_id``.

        A change to an edition reaches every document that relies on it. With
        ``normative_only`` set, informative citations are not followed because
        they do not create a compliance dependency.
        """
        self.edition(edition_id)
        results: dict[str, ImpactPath] = {}
        queue: deque[tuple[str, tuple[str, ...]]] = deque([(edition_id, ())])
        while queue:
            node, path = queue.popleft()
            depth = len(path)
            if max_depth is not None and depth >= max_depth:
                continue
            for ref in self._cited_by.get(node, []):
                if normative_only and ref.kind is not ReferenceKind.NORMATIVE:
                    continue
                src = ref.source
                if src == edition_id or src in results:
                    continue
                results[src] = ImpactPath(src, depth + 1, path + (node,), normative_only)
                queue.append((src, path + (node,)))
        return sorted(results.values(), key=lambda p: (p.depth, p.edition))

    def stale_references(self, as_of: date) -> list[Reference]:
        """References that point at an edition superseded or withdrawn on ``as_of``."""
        out = []
        for ref in self.references:
            if ref.target in self.editions and self.status(ref.target, as_of) in (
                EditionStatus.SUPERSEDED,
                EditionStatus.WITHDRAWN,
            ):
                out.append(ref)
        return out

    # ------------------------------------------------------------ validation
    def validate(self) -> list[Finding]:
        """Check structural integrity. Errors make query results unreliable."""
        f: list[Finding] = []
        for ed in self.editions.values():
            for old in ed.supersedes:
                if old not in self.editions:
                    f.append(Finding(Severity.WARNING, "SG101", f"supersedes unknown edition {old!r}", ed.id))
                elif self.editions[old].family != ed.family:
                    f.append(
                        Finding(
                            Severity.WARNING,
                            "SG102",
                            f"supersedes {old!r} from a different family ({self.editions[old].family})",
                            ed.id,
                        )
                    )
                else:
                    o = self.editions[old]
                    if o.published and ed.published and o.published > ed.published:
                        f.append(
                            Finding(
                                Severity.ERROR,
                                "SG103",
                                f"published before the edition it supersedes ({old})",
                                ed.id,
                            )
                        )
            if ed.transition_ends and ed.published and ed.transition_ends < ed.published:
                f.append(Finding(Severity.ERROR, "SG104", "transition ends before publication", ed.id))
            if ed.withdrawn and ed.published and ed.withdrawn < ed.published:
                f.append(Finding(Severity.ERROR, "SG105", "withdrawn before publication", ed.id))
            nums = ed.clause_numbers()
            dupes = {n for n in nums if nums.count(n) > 1}
            for n in sorted(dupes):
                f.append(Finding(Severity.WARNING, "SG106", f"duplicate clause number {n!r}", ed.id))
        for ref in self.references:
            for end in (ref.source, ref.target):
                if end not in self.editions:
                    f.append(
                        Finding(
                            Severity.ERROR,
                            "SG201",
                            f"reference to unknown edition {end!r}",
                            f"{ref.source}->{ref.target}",
                        )
                    )
            if ref.source == ref.target:
                f.append(Finding(Severity.ERROR, "SG202", "edition references itself", ref.source))
        for cycle in self._supersession_cycles():
            f.append(Finding(Severity.ERROR, "SG301", "supersession cycle: " + " -> ".join(cycle), cycle[0]))
        return f

    def _supersession_cycles(self) -> Iterator[list[str]]:
        WHITE, GREY, BLACK = 0, 1, 2
        colour = {e: WHITE for e in self.editions}
        stack: list[str] = []
        found: list[list[str]] = []

        def visit(n: str) -> None:
            colour[n] = GREY
            stack.append(n)
            for m in self.editions[n].superseded_by:
                if m not in colour:
                    continue
                if colour[m] == GREY:
                    i = stack.index(m)
                    found.append(stack[i:] + [m])
                elif colour[m] == WHITE:
                    visit(m)
            stack.pop()
            colour[n] = BLACK

        for e in sorted(self.editions):
            if colour[e] == WHITE:
                visit(e)
        yield from found
