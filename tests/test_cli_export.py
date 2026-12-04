import json
from datetime import date
from pathlib import Path

from standards_graph import Registry
from standards_graph.cli import main
from standards_graph.export import to_csv, to_dict, to_mermaid

EXAMPLE = str(Path(__file__).resolve().parents[1] / "examples" / "register.yaml")


def test_validate_ok(capsys):
    assert main(["validate", EXAMPLE]) == 0
    assert "8 editions" in capsys.readouterr().out


def test_current(capsys):
    assert main(["current", EXAMPLE, "--as-of", "2026-01-01"]) == 0
    out = capsys.readouterr().out
    assert "EX-100" in out and "EX-100:2024" in out
    assert "EX-330:2020" in out


def test_deadlines(capsys):
    assert main(["deadlines", EXAMPLE, "--as-of", "2026-01-01", "--within", "200"]) == 0
    assert "2026-06-15" in capsys.readouterr().out


def test_impact(capsys):
    assert main(["impact", EXAMPLE, "EX-100:2024"]) == 0
    out = capsys.readouterr().out
    assert "depth 1: EX-210:2022 <- EX-100:2024" in out


def test_impact_unknown(capsys):
    assert main(["impact", EXAMPLE, "ZZ:1"]) == 2


def test_missing_register(capsys, tmp_path):
    assert main(["current", str(tmp_path / "nope.yaml")]) == 2


def test_export_json(capsys):
    assert main(["export", EXAMPLE, "--format", "json", "--as-of", "2026-01-01"]) == 0
    data = json.loads(capsys.readouterr().out)
    assert data["as_of"] == "2026-01-01"
    assert len(data["editions"]) == 8


def test_to_dict_status():
    reg = Registry.from_yaml(EXAMPLE)
    d = to_dict(reg, date(2026, 1, 1))
    st = {e["id"]: e["status"] for e in d["editions"]}
    assert st["EX-100:2018"] == "superseded"
    assert st["EX-100:2024"] == "current"


def test_csv_has_header_and_rows():
    reg = Registry.from_yaml(EXAMPLE)
    lines = to_csv(reg, date(2026, 1, 1)).strip().splitlines()
    assert lines[0].startswith("edition,family,title")
    assert len(lines) == 9


def test_mermaid_shapes():
    reg = Registry.from_yaml(EXAMPLE)
    m = to_mermaid(reg, date(2026, 1, 1))
    assert m.startswith("flowchart LR")
    assert "superseded by" in m
    assert "-.->" in m  # informative reference
    assert "==>" in m   # normative reference
