# standards-graph

**A typed, queryable graph of technical standards, their editions, and the transitions between them.**

`standards-graph` is an open-source library from [Continuum Meridian Ventures Limited](https://continuummeridian.com) and its Standards Transition Intelligence (STI) practice. It gives engineering, compliance and asset-management teams a single, machine-readable model of:

- **Standards and editions** – a standard is a family; each published edition is a node with its own status and dates.
- **Supersession** – which edition replaces which, including partial supersession and withdrawn editions.
- **Transition windows** – the period during which both the old and new edition may be used, and the date after which the old edition can no longer be relied on.
- **Clause-level structure** – optional clause trees so that changes can be traced below the document level.
- **References** – normative and informative references between standards, so the impact of one change can be followed through everything that cites it.

It answers questions like:

- *Which editions in our register are superseded today?*
- *Which transition deadlines fall in the next 12 months?*
- *If edition X changes, which other standards that we rely on are affected through references?*
- *What is the current edition of every standard family we use?*

> **Data note.** This repository ships only the data model, tooling and **worked examples modelled on the kinds of projects our team has delivered** (with invented identifiers, dates and figures). It does not reproduce the text of any copyrighted standard. You supply your own register (standard numbers, titles and dates are facts you can record; clause text usually is not).

## Install

```bash
pip install standards-graph            # once published
# or, from source
pip install -e ".[dev]"
```

Python 3.10+. The only runtime dependency is `PyYAML`.

## Quick start

```python
from datetime import date
from standards_graph import Registry

reg = Registry.from_yaml("examples/register.yaml")

# Current edition of a family
print(reg.current_edition("EX-100"))          # EX-100:2024

# Everything superseded as of a date
for ed in reg.superseded(as_of=date(2026, 1, 1)):
    print(ed.id, "->", ed.superseded_by)

# Transition deadlines in the next year
for t in reg.upcoming_deadlines(date(2026, 1, 1), within_days=365):
    print(t.from_edition, "→", t.to_edition, "ends", t.ends)

# Downstream impact of a change, following references
print(reg.impacted_by("EX-100:2024"))
```

## Command line

```bash
sg validate examples/register.yaml
sg current  examples/register.yaml
sg deadlines examples/register.yaml --as-of 2026-01-01 --within 365
sg impact   examples/register.yaml EX-100:2024
sg export   examples/register.yaml --format mermaid > graph.mmd
```

## Register format

A register is a YAML document with three top-level keys. See [`docs/register-format.md`](docs/register-format.md) for the full schema.

```yaml
standards:
  - family: EX-100
    title: Example pipe rehabilitation systems – general requirements
    body: EXAMPLE-SDO
editions:
  - id: EX-100:2018
    family: EX-100
    published: 2018-03-01
    status: superseded
  - id: EX-100:2024
    family: EX-100
    published: 2024-06-15
    supersedes: [EX-100:2018]
    transition:
      ends: 2026-06-15
references:
  - from: EX-210:2022
    to: EX-100:2024
    kind: normative
```

## Design principles

1. **Facts, not text.** The graph records identifiers, dates, statuses and relationships. Clause *text* stays with its owner.
2. **Explicit time.** Every query that depends on time takes an `as_of` date; nothing reads the system clock implicitly.
3. **Validation first.** A register is validated for cycles, dangling references and date inconsistencies before it is queried.
4. **Plain data out.** Everything exports to JSON, CSV and Mermaid so it can feed dashboards and reports.

## Project status

Early but stable core. See [`CHANGELOG.md`](CHANGELOG.md) and the [roadmap](docs/roadmap.md).

## Related projects

- [`transition-planner`](https://github.com/continuummeridian/transition-planner) – turns a standards change into a prioritised migration plan.
- [`compliance-as-code`](https://github.com/continuummeridian/compliance-as-code) – controls, evidence and gap analysis as version-controlled YAML.

## Licence

Apache 2.0. See [`LICENSE`](LICENSE).

© 2026 Continuum Meridian Ventures Limited Registered in England and Wales, company number 17570258.
