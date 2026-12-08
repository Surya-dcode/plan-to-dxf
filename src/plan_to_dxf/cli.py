"""Command line entry point: plan-to-dxf plan.json out.dxf [--preview out.png]."""

from __future__ import annotations

import argparse
import sys

from .export import export
from .plan import PlanError, load


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="plan-to-dxf", description="Export a floor plan JSON file to DXF (R2010)."
    )
    parser.add_argument("plan", help="input plan JSON")
    parser.add_argument("out", help="output .dxf path")
    parser.add_argument("--preview", metavar="PNG", help="also render the DXF to this PNG")
    parser.add_argument("--no-hatch", action="store_true", help="skip the solid wall fill")
    parser.add_argument("--no-dims", action="store_true", help="skip the overall dimensions")
    parser.add_argument("-q", "--quiet", action="store_true", help="print nothing on success")
    args = parser.parse_args(argv)

    try:
        plan = load(args.plan)
        doc, summary = export(plan, args.out, hatch=not args.no_hatch, dims=not args.no_dims)
    except (PlanError, KeyError, ValueError) as exc:
        print(f"plan-to-dxf: {exc}", file=sys.stderr)
        return 1

    if args.preview:
        from .preview import render_png

        render_png(doc, args.preview)

    if not args.quiet:
        kinds = ", ".join(
            f"{n} {k}{'' if n == 1 else 's'}" for k, n in sorted(summary.openings.items())
        )
        print(f"wrote {args.out}")
        print(f"  walls: {summary.walls} centrelines -> {summary.outlines} outlines")
        print(f"  openings: {kinds or 'none'}")
        unit = "m2" if plan.metric else "sq ft"
        width = max([len(r[0]) for r in summary.rooms] + [4])
        print(f"  {'room':<{width}}  traced  net ({unit})")
        for name, traced, net, _label in summary.rooms:
            print(f"  {name:<{width}}  {traced:6.1f}  {net:6.1f}")
        if args.preview:
            print(f"  preview: {args.preview}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
