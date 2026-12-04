from datetime import date
from pathlib import Path

import pytest

from standards_graph import (
    EditionStatus,
    RegisterLoadError,
    Registry,
    Severity,
    UnknownEditionError,
)

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "register.yaml"


@pytest.fixture()
def reg() -> Registry:
    return Registry.from_yaml(EXAMPLE)


def test_loads_all_editions(reg):
    assert len(reg) == 8
    assert "EX-100:2024" in reg
    assert reg.families() == ["EX-100", "EX-210", "EX-330", "EX-900"]


def test_supersession_backfilled(reg):
    assert reg.edition("EX-100:2018").superseded_by == ["EX-100:2024"]
    assert reg.edition("EX-100:2024").supersedes == ["EX-100:2018"]


def test_status_depends_on_date(reg):
    assert reg.status("EX-330:2020", date(2025, 12, 31)) is EditionStatus.CURRENT
    assert reg.status("EX-330:2020", date(2026, 3, 1)) is EditionStatus.SUPERSEDED
    assert reg.status("EX-330:2026", date(2025, 1, 1)) is EditionStatus.DRAFT


def test_current_edition(reg):
    assert reg.current_edition("EX-100") == "EX-100:2024"
    assert reg.current_edition("EX-100", as_of=date(2020, 1, 1)) == "EX-100:2018"
    assert reg.current_edition("EX-330", as_of=date(2025, 1, 1)) == "EX-330:2020"


def test_superseded_list(reg):
    ids = {e.id for e in reg.superseded(date(2026, 1, 1))}
    assert ids == {"EX-100:2011", "EX-100:2018", "EX-210:2016"}


def test_deadlines_window_excludes_far_future(reg):
    ts = reg.upcoming_deadlines(date(2026, 1, 1), within_days=365)
    assert [t.to_edition for t in ts] == ["EX-100:2024"]


def test_lineage(reg):
    assert reg.lineage("EX-100:2018") == ["EX-100:2011", "EX-100:2018", "EX-100:2024"]


def test_upcoming_deadlines(reg):
    ts = reg.upcoming_deadlines(date(2026, 1, 1), within_days=450)
    assert [(t.from_edition, t.to_edition) for t in ts] == [
        ("EX-100:2018", "EX-100:2024"),
        ("EX-330:2020", "EX-330:2026"),
    ]


def test_open_transitions(reg):
    open_ = reg.open_transitions(date(2026, 4, 1))
    assert {t.to_edition for t in open_} == {"EX-100:2024", "EX-330:2026"}


def test_impact_normative_only(reg):
    hits = reg.impacted_by("EX-100:2024")
    assert [(h.edition, h.depth) for h in hits] == [("EX-210:2022", 1), ("EX-330:2026", 2)]


def test_impact_including_informative(reg):
    hits = {h.edition for h in reg.impacted_by("EX-100:2024", normative_only=False)}
    assert "EX-900:2025" in hits


def test_impact_max_depth(reg):
    hits = reg.impacted_by("EX-100:2024", max_depth=1)
    assert [h.edition for h in hits] == ["EX-210:2022"]


def test_stale_references(reg):
    stale = reg.stale_references(date(2026, 6, 1))
    assert [(r.source, r.target) for r in stale] == [("EX-210:2022", "EX-330:2020")]


def test_example_register_is_valid(reg):
    errors = [f for f in reg.validate() if f.severity is Severity.ERROR]
    assert errors == []


def test_unknown_edition_raises(reg):
    with pytest.raises(UnknownEditionError):
        reg.edition("NOPE:2000")


def test_clause_numbers(reg):
    assert reg.edition("EX-100:2024").clause_numbers() == ["1", "4", "4.1", "4.2", "5"]


def test_edition_year():
    reg = Registry.from_dict({"editions": [{"id": "A:2019+A1:2021", "published": "2019-01-01"}]})
    assert reg.edition("A:2019+A1:2021").year == 2019


class TestValidation:
    def test_detects_cycle(self):
        reg = Registry.from_dict(
            {
                "editions": [
                    {"id": "A:1", "family": "A", "supersedes": ["A:2"]},
                    {"id": "A:2", "family": "A", "supersedes": ["A:1"]},
                ]
            }
        )
        codes = {f.code for f in reg.validate()}
        assert "SG301" in codes

    def test_detects_dangling_reference(self):
        reg = Registry.from_dict(
            {"editions": [{"id": "A:1"}], "references": [{"from": "A:1", "to": "B:9"}]}
        )
        assert any(f.code == "SG201" for f in reg.validate())

    def test_detects_bad_dates(self):
        reg = Registry.from_dict(
            {
                "editions": [
                    {"id": "A:1", "published": "2020-01-01", "transition": {"ends": "2019-01-01"}},
                ]
            }
        )
        assert any(f.code == "SG104" for f in reg.validate())

    def test_cross_family_supersession_warning(self):
        reg = Registry.from_dict(
            {"editions": [{"id": "A:1", "family": "A"}, {"id": "B:2", "family": "B", "supersedes": ["A:1"]}]}
        )
        assert any(f.code == "SG102" and f.severity is Severity.WARNING for f in reg.validate())


class TestLoaderErrors:
    def test_bad_date(self):
        with pytest.raises(RegisterLoadError, match="invalid date"):
            Registry.from_dict({"editions": [{"id": "A:1", "published": "01/02/2020"}]})

    def test_duplicate_edition(self):
        with pytest.raises(RegisterLoadError, match="duplicate"):
            Registry.from_dict({"editions": [{"id": "A:1"}, {"id": "A:1"}]})

    def test_bad_status(self):
        with pytest.raises(RegisterLoadError, match="unknown edition status"):
            Registry.from_dict({"editions": [{"id": "A:1", "status": "retired"}]})

    def test_missing_file(self, tmp_path):
        with pytest.raises(RegisterLoadError, match="not found"):
            Registry.from_yaml(tmp_path / "missing.yaml")
