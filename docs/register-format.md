# Register format

A register is a single YAML (or JSON) document with three optional top-level lists.

## `standards`

| Field    | Type            | Required | Notes                                      |
|----------|-----------------|----------|--------------------------------------------|
| `family` | string          | yes      | Stable identifier shared by every edition  |
| `title`  | string          | no       | Short descriptive title                    |
| `body`   | string          | no       | Publishing body (SDO, regulator, internal) |
| `tags`   | list of strings | no       | Free-form classification                   |

A family that appears only on an edition is created automatically.

## `editions`

| Field        | Type              | Required | Notes |
|--------------|-------------------|----------|-------|
| `id`         | string            | yes      | Conventionally `FAMILY:YEAR`, amendments allowed (`EX-1:2019+A1:2021`) |
| `family`     | string            | no       | Defaults to the part of `id` before the first `:` |
| `published`  | date (YYYY-MM-DD) | no       | Publication date; before it the edition is a *draft* |
| `withdrawn`  | date              | no       | From this date the edition is *withdrawn* |
| `status`     | enum              | no       | `draft`, `current`, `superseded`, `withdrawn`. Explicit `draft`/`withdrawn` always win |
| `supersedes` | list of ids       | no       | Editions this one replaces |
| `transition` | mapping           | no       | `starts` (defaults to `published`) and `ends` |
| `clauses`    | list              | no       | Tree of `{number, label, children}`; numbers and short labels only |
| `notes`      | string            | no       | Free text |

## `references`

| Field    | Type   | Required | Notes |
|----------|--------|----------|-------|
| `from`   | id     | yes      | The citing edition |
| `to`     | id     | yes      | The cited edition |
| `kind`   | enum   | no       | `normative` (default) or `informative` |
| `clause` | string | no       | Clause in `from` that carries the citation |

## Validation codes

| Code  | Severity | Meaning |
|-------|----------|---------|
| SG101 | warning  | `supersedes` names an edition not in the register |
| SG102 | warning  | supersession across families |
| SG103 | error    | edition published before the edition it supersedes |
| SG104 | error    | transition ends before publication |
| SG105 | error    | withdrawn before publication |
| SG106 | warning  | duplicate clause number within an edition |
| SG201 | error    | reference to an unknown edition |
| SG202 | error    | edition references itself |
| SG301 | error    | supersession cycle |
