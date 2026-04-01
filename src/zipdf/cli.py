"""CLI entry point for ZiPDF.

Usage::

    zipdf ./src main.py -o context.pdf
    zipdf ./project --exclude "*.log" "tmp/"
"""

from __future__ import annotations

import argparse
import sys

from .core import ZiPDF


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="zipdf",
        description="Bundle files into a single, LLM-optimised PDF archive.",
    )
    parser.add_argument(
        "paths",
        nargs="+",
        help="Files or directories to include.",
    )
    parser.add_argument(
        "-o", "--output",
        default="context.pdf",
        help="Output PDF path (default: context.pdf).",
    )
    parser.add_argument(
        "--exclude",
        nargs="*",
        default=None,
        help="Glob patterns to exclude (replaces defaults).",
    )

    args = parser.parse_args(argv)

    archive = ZiPDF(output=args.output, exclude=args.exclude)

    for path in args.paths:
        archive.add(path)

    if not archive.files:
        print("No files matched. Nothing to do.", file=sys.stderr)
        sys.exit(1)

    out = archive.build()
    print(f"Created {out} with {len(archive.files)} file(s).")


if __name__ == "__main__":
    main()
