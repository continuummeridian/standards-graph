"""Command-line interface: ``sg``."""

from __future__ import annotations

import argparse
import sys
from datetime import date

from . import __version__
from .errors import RegisterLoadError, Severity, UnknownEditionError
from .export import to_csv, to_json, to_mermaid
from .registry import Registry


def _date(value: str) -> date:
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"invalid date {value!r}, expected YYYY-MM-DD") from exc


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="sg", description="Query a standards register.")
    p.add_argument("--version", action="version", version=f"standards-graph {__version__}")
    sub = p.add_subparsers(dest="cmd", required=True)

    v = sub.add_parser("validate", help="check a register for structural problems")
    v.add_argument("register")
    v.add_argument("--strict", action="store_true", help="treat warnings as errors")

    c = sub.add_parser("current", help="list the current edition of every family")
    c.add_argument("register")
    c.add_argument("--as-of", type=_date, default=None)

    d = sub.add_parser("deadlines", help="transition deadlines in a time window")
    d.add_argument("register")
    d.add_argument("--as-of", type=_date, default=None)
    d.add_argument("--within", type=int, default=365, help="days ahead (default 365)")

    i = sub.add_parser("impact", help="editions affected by a change to EDITION")
    i.add_argument("register")
    i.add_argument("edition")
    i.add_argument("--include-informative", action="store_true")
    i.add_argument("--max-depth", type=int, default=None)

    e = sub.add_parser("export", help="export the register")
    e.add_argument("register")
    e.add_argument("--format", choices=["json", "csv", "mermaid"], default="json")
    e.add_argument("--as-of", type=_date, default=None)
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        reg = Registry.from_yaml(args.register)
    except RegisterLoadError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2

    as_of = getattr(args, "as_of", None) or date.today()

    if args.cmd == "validate":
        findings = reg.validate()
        for f in findings:
            print(f)
        errors = [f for f in findings if f.severity is Severity.ERROR or args.strict]
        print(f"{len(reg)} editions, {len(findings)} finding(s)")
        return 1 if errors else 0

    if args.cmd == "current":
        for fam in reg.families():
            cur = reg.current_edition(fam, as_of)
            print(f"{fam:<16} {cur or '-'}")
        return 0

    if args.cmd == "deadlines":
        rows = reg.upcoming_deadlines(as_of, args.within)
        if not rows:
            print("no transition deadlines in window")
        for t in rows:
            print(f"{t.ends}  {t.from_edition:<16} -> {t.to_edition:<16} ({t.days_remaining(as_of)} days)")
        return 0

    if args.cmd == "impact":
        try:
            hits = reg.impacted_by(
                args.edition, normative_only=not args.include_informative, max_depth=args.max_depth
            )
        except UnknownEditionError:
            print(f"error: unknown edition {args.edition!r}", file=sys.stderr)
            return 2
        if not hits:
            print("no dependent editions")
        for h in hits:
            via = " <- ".join((h.edition,) + tuple(reversed(h.via)))
            print(f"depth {h.depth}: {via}")
        return 0

    if args.cmd == "export":
        out = {"json": to_json, "csv": to_csv, "mermaid": to_mermaid}[args.format](reg, as_of)
        sys.stdout.write(out if out.endswith("\n") else out + "\n")
        return 0

    return 1  # pragma: no cover


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
