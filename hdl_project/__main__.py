#!/usr/bin/env python3
"""
hdl_project CLI — compile a YAML design into KiCad + Altium artifacts.

Usage:
    python -m hdl_project <input.yaml> <output_dir>
    python -m hdl_project --no-rules <input.yaml> <output_dir>   # skip auto-derivation
    python -m hdl_project --version
"""
import sys
import argparse
from pathlib import Path

from hdl_project import __version__, parse, build


def main():
    ap = argparse.ArgumentParser(
        prog="hdl_project",
        description="Compile hdl_project YAML to KiCad + Altium artifacts.",
    )
    ap.add_argument("input", nargs="?", help="Input YAML file")
    ap.add_argument("output", nargs="?", help="Output directory")
    ap.add_argument("--version", action="version",
                    version=f"hdl_project {__version__}")
    ap.add_argument("--no-rules", action="store_true",
                    help="Skip Saturn-style auto-derivation of design rules")
    ap.add_argument("--quiet", "-q", action="store_true",
                    help="Suppress detailed output")
    args = ap.parse_args()

    if not args.input or not args.output:
        ap.print_help()
        sys.exit(1)

    input_path = Path(args.input)
    output_dir = Path(args.output)

    if not input_path.exists():
        print(f"ERROR: input file not found: {input_path}", file=sys.stderr)
        sys.exit(1)

    if not args.quiet:
        print("=" * 72)
        print(f"hdl_project v{__version__}")
        print("=" * 72)
        print(f"Input:  {input_path}")
        print(f"Output: {output_dir}/")
        print()

    project = parse(input_path)
    if not args.quiet:
        print(f"Parsed: {len(project.components)} components, "
              f"{len(project.nets)} nets, "
              f"{len(project.requirements)} requirements")

    result = build(project, output_dir, derive_rules=not args.no_rules)

    if not args.quiet:
        print(f"\nERC: {result['errors']} errors, {result['warnings']} warnings")
        if result["rules"]:
            print(f"Rules auto-derived: {result['rules']}")
        print(f"Artifacts generated: {len(result['artifacts'])}")
        print()
        for f in sorted(result["artifacts"], key=lambda p: p.name):
            kb = f.stat().st_size / 1024
            print(f"  {f.name:55s} {kb:6.1f} KB")
        if result["errors"]:
            print(f"\n❌ Build completed with {result['errors']} ERC errors")
        else:
            print(f"\n✅ Build completed successfully")

    sys.exit(1 if result["errors"] else 0)


if __name__ == "__main__":
    main()
