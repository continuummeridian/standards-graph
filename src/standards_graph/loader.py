"""Load a register from YAML (or an equivalent Python mapping)."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import date, datetime
from pathlib import Path
from typing import Any

import yaml

from .errors import RegisterLoadError
from .model import Clause, Edition, EditionStatus, Reference, ReferenceKind, Standard, Transition


def _as_date(value: Any, where: str) -> date | None:
    if value is None or value == "":
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if isinstance(value, str):
        try:
            return date.fromisoformat(value.strip())
        except ValueError as exc:
            raise RegisterLoadError(f"{where}: invalid date {value!r} (expected YYYY-MM-DD)") from exc
    raise RegisterLoadError(f"{where}: invalid date {value!r}")


def _as_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, str):
        return [value]
    return [str(v) for v in value]


def _clause(raw: Mapping[str, Any], where: str) -> Clause:
    if "number" not in raw:
        raise RegisterLoadError(f"{where}: clause without 'number'")
    children = tuple(_clause(c, f"{where}/{raw['number']}") for c in raw.get("children", []) or [])
    return Clause(number=str(raw["number"]), label=str(raw.get("label", "")), children=children)


def parse_register(data: Mapping[str, Any]):
    """Turn a parsed mapping into model objects.

    Returns a tuple ``(standards, editions, transitions, references)``.
    """
    if not isinstance(data, Mapping):
        raise RegisterLoadError("register root must be a mapping")

    standards: dict[str, Standard] = {}
    for i, raw in enumerate(data.get("standards", []) or []):
        where = f"standards[{i}]"
        if "family" not in raw:
            raise RegisterLoadError(f"{where}: missing 'family'")
        fam = str(raw["family"])
        if fam in standards:
            raise RegisterLoadError(f"{where}: duplicate family {fam!r}")
        standards[fam] = Standard(
            family=fam,
            title=str(raw.get("title", "")),
            body=str(raw.get("body", "")),
            tags=tuple(_as_list(raw.get("tags"))),
        )

    editions: dict[str, Edition] = {}
    transitions: list[Transition] = []
    for i, raw in enumerate(data.get("editions", []) or []):
        where = f"editions[{i}]"
        if "id" not in raw:
            raise RegisterLoadError(f"{where}: missing 'id'")
        eid = str(raw["id"])
        if eid in editions:
            raise RegisterLoadError(f"{where}: duplicate edition id {eid!r}")
        family = str(raw.get("family") or eid.split(":", 1)[0])
        if family not in standards:
            standards[family] = Standard(family=family)
        trans = raw.get("transition") or {}
        try:
            status = EditionStatus.parse(raw.get("status"))
        except ValueError as exc:
            raise RegisterLoadError(f"{where}: {exc}") from exc
        ed = Edition(
            id=eid,
            family=family,
            published=_as_date(raw.get("published"), f"{where}.published"),
            withdrawn=_as_date(raw.get("withdrawn"), f"{where}.withdrawn"),
            status=status,
            supersedes=_as_list(raw.get("supersedes")),
            transition_starts=_as_date(trans.get("starts"), f"{where}.transition.starts"),
            transition_ends=_as_date(trans.get("ends"), f"{where}.transition.ends"),
            clauses=tuple(_clause(c, f"{where}.clauses") for c in raw.get("clauses", []) or []),
            notes=str(raw.get("notes", "")),
        )
        editions[eid] = ed

    # Back-fill superseded_by and build Transition records.
    for ed in editions.values():
        for old in ed.supersedes:
            if old in editions:
                editions[old].superseded_by.append(ed.id)
            transitions.append(
                Transition(
                    from_edition=old,
                    to_edition=ed.id,
                    starts=ed.transition_starts or ed.published,
                    ends=ed.transition_ends,
                )
            )

    references: list[Reference] = []
    for i, raw in enumerate(data.get("references", []) or []):
        where = f"references[{i}]"
        if "from" not in raw or "to" not in raw:
            raise RegisterLoadError(f"{where}: references need 'from' and 'to'")
        try:
            kind = ReferenceKind.parse(raw.get("kind"))
        except ValueError as exc:
            raise RegisterLoadError(f"{where}: unknown reference kind {raw.get('kind')!r}") from exc
        references.append(
            Reference(
                source=str(raw["from"]), target=str(raw["to"]), kind=kind, clause=str(raw.get("clause", ""))
            )
        )

    return standards, editions, transitions, references


def load_yaml(path: str | Path):
    """Read and parse a register file."""
    p = Path(path)
    try:
        data = yaml.safe_load(p.read_text(encoding="utf-8"))
    except FileNotFoundError as exc:
        raise RegisterLoadError(f"register not found: {p}") from exc
    except yaml.YAMLError as exc:
        raise RegisterLoadError(f"{p}: YAML error: {exc}") from exc
    return parse_register(data or {})
