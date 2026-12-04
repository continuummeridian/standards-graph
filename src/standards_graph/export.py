"""Exporters: JSON, CSV and Mermaid."""

from __future__ import annotations

import csv
import io
import json
from datetime import date
from typing import Any

from .model import EditionStatus, ReferenceKind
from .registry import Registry


def _iso(d: date | None) -> str | None:
    return d.isoformat() if d else None


def to_dict(reg: Registry, as_of: date | None = None) -> dict[str, Any]:
    """A plain, JSON-serialisable representation of the registry."""
    as_of = as_of or date.today()
    return {
        "as_of": as_of.isoformat(),
        "standards": [
            {"family": s.family, "title": s.title, "body": s.body, "tags": list(s.tags)}
            for s in sorted(reg.standards.values(), key=lambda s: s.family)
        ],
        "editions": [
            {
                "id": e.id,
                "family": e.family,
                "published": _iso(e.published),
                "withdrawn": _iso(e.withdrawn),
                "status": reg.status(e.id, as_of).value,
                "supersedes": e.supersedes,
                "superseded_by": e.superseded_by,
                "transition_ends": _iso(e.transition_ends),
                "clauses": e.clause_numbers(),
            }
            for e in sorted(reg.editions.values(), key=lambda e: e.id)
        ],
        "references": [
            {"from": r.source, "to": r.target, "kind": r.kind.value, "clause": r.clause}
            for r in reg.references
        ],
    }


def to_json(reg: Registry, as_of: date | None = None, indent: int = 2) -> str:
    return json.dumps(to_dict(reg, as_of), indent=indent)


def to_csv(reg: Registry, as_of: date | None = None) -> str:
    """One row per edition – convenient for spreadsheets and BI tools."""
    as_of = as_of or date.today()
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(["edition", "family", "title", "published", "status", "superseded_by", "transition_ends"])
    for e in sorted(reg.editions.values(), key=lambda e: e.id):
        std = reg.standards.get(e.family)
        w.writerow(
            [
                e.id,
                e.family,
                std.title if std else "",
                _iso(e.published) or "",
                reg.status(e.id, as_of).value,
                ";".join(e.superseded_by),
                _iso(e.transition_ends) or "",
            ]
        )
    return buf.getvalue()


def _node(eid: str) -> str:
    return "n_" + "".join(ch if ch.isalnum() else "_" for ch in eid)


_STATUS_CLASS = {
    EditionStatus.CURRENT: "current",
    EditionStatus.SUPERSEDED: "superseded",
    EditionStatus.WITHDRAWN: "withdrawn",
    EditionStatus.DRAFT: "draft",
}


def to_mermaid(reg: Registry, as_of: date | None = None) -> str:
    """A Mermaid flowchart: supersession as solid arrows, references dashed."""
    as_of = as_of or date.today()
    lines = ["flowchart LR"]
    for fam in reg.families():
        eds = reg.family_editions(fam)
        if not eds:
            continue
        lines.append(f"  subgraph {_node(fam)}[{fam}]")
        for e in eds:
            lines.append(f'    {_node(e.id)}["{e.id}"]:::{_STATUS_CLASS[reg.status(e.id, as_of)]}')
        lines.append("  end")
    for e in reg.editions.values():
        for old in e.supersedes:
            if old in reg.editions:
                lines.append(f"  {_node(old)} -->|superseded by| {_node(e.id)}")
    for r in reg.references:
        arrow = "-.->" if r.kind is ReferenceKind.INFORMATIVE else "==>"
        lines.append(f"  {_node(r.source)} {arrow} {_node(r.target)}")
    lines += [
        "  classDef current fill:#e8f3ec,stroke:#14211B;",
        "  classDef superseded fill:#f4efe9,stroke:#A8653A,stroke-dasharray:3 3;",
        "  classDef withdrawn fill:#eee,stroke:#999,color:#777;",
        "  classDef draft fill:#fff,stroke:#4F5D55,stroke-dasharray:6 3;",
    ]
    return "\n".join(lines) + "\n"
