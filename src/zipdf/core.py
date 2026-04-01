"""Core ZiPDF class — builds an LLM-optimised PDF archive from files."""

from __future__ import annotations

import fnmatch
import os
import warnings
from typing import Sequence

from fpdf import FPDF

from .constants import DEFAULT_EXCLUDES, SIZE_WARNING_THRESHOLD, SYSTEM_PROMPT
from .reader import read_file

# Common Unicode -> ASCII substitutions for PDF-safe rendering.
_UNICODE_SUBS = str.maketrans({
    "\u2014": "--",   # em dash
    "\u2013": "-",    # en dash
    "\u2018": "'",    # left single quote
    "\u2019": "'",    # right single quote
    "\u201c": '"',    # left double quote
    "\u201d": '"',    # right double quote
    "\u2026": "...",  # ellipsis
    "\u00a0": " ",    # non-breaking space
    "\u2022": "*",    # bullet
})


def _safe_text(text: str) -> str:
    """Make *text* safe for fpdf2's built-in (latin-1) fonts."""
    text = text.translate(_UNICODE_SUBS)
    return text.encode("latin-1", errors="replace").decode("latin-1")


class ZiPDF:
    """Bundle files into a single, LLM-optimised PDF archive.

    Usage::

        pdf = ZiPDF("context.pdf")
        pdf.add("src/")
        pdf.add("notes.md")
        pdf.build()
    """

    def __init__(self, output: str = "context.pdf", exclude: Sequence[str] | None = None):
        self.output = output
        self.files: list[str] = []
        self.exclude = set(DEFAULT_EXCLUDES) if exclude is None else set(exclude)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def add(self, path: str) -> "ZiPDF":
        """Add a file or directory (recursive) to the archive.

        Returns *self* so calls can be chained.
        """
        path = os.path.normpath(path)
        if os.path.isdir(path):
            self._add_directory(path)
        elif os.path.isfile(path):
            self._add_file(path)
        else:
            warnings.warn(f"Path not found, skipping: {path}")
        return self

    def build(self) -> str:
        """Generate the PDF archive and return the output path.

        Uses a two-pass approach:
        1. Dry-run render into a scratch PDF to learn how many pages each
           file occupies (needed to compute TOC page numbers).
        2. Final render in correct order: system prompt -> TOC -> content.
        """
        if not self.files:
            raise ValueError("No files to archive. Use .add() first.")

        # -- Pass 1: dry run to count pages per file --
        scratch = _ScratchPDF()
        scratch.set_auto_page_break(auto=True, margin=20)
        scratch.add_page()  # system prompt page

        file_page_counts: list[int] = []
        for filepath in self.files:
            scratch.add_page()
            start = scratch.page_no()
            self._render_file(scratch, filepath)
            end = scratch.page_no()
            file_page_counts.append(end - start + 1)

        # Calculate how many TOC pages we need.
        lines_per_page = 50
        num_toc_pages = max(1, -(-len(self.files) // lines_per_page))

        # Build TOC lines with correct page numbers.
        # Page layout: 1 (system prompt) + num_toc_pages (TOC) + content pages.
        content_start = 1 + num_toc_pages + 1  # first content page number
        toc_lines: list[str] = []
        page_cursor = content_start
        for filepath, count in zip(self.files, file_page_counts):
            toc_lines.append(f"  p.{page_cursor:<4d}  {filepath}")
            page_cursor += count

        toc_chunks = [
            toc_lines[i : i + lines_per_page]
            for i in range(0, len(toc_lines), lines_per_page)
        ]

        # -- Pass 2: final render in correct order --
        pdf = _ArchivePDF()
        pdf.set_auto_page_break(auto=True, margin=20)

        # Page 1: System prompt.
        pdf.add_page()
        pdf.set_font("Courier", size=10)
        pdf.multi_cell(0, 5, _safe_text(SYSTEM_PROMPT))

        # Pages 2+: Table of Contents.
        for chunk_idx, chunk in enumerate(toc_chunks):
            pdf.add_page()
            pdf.set_font("Courier", "B", 12)
            if chunk_idx == 0:
                pdf.multi_cell(0, 6, "TABLE OF CONTENTS")
                pdf.ln(4)
            pdf.set_font("Courier", size=9)
            pdf.multi_cell(0, 4, _safe_text("\n".join(chunk)))

        # Remaining pages: file content.
        for filepath in self.files:
            pdf.add_page()
            self._render_file(pdf, filepath)

        pdf.output(self.output)
        return self.output

    # ------------------------------------------------------------------
    # Internals
    # ------------------------------------------------------------------

    def _add_directory(self, dirpath: str) -> None:
        for root, dirs, files in os.walk(dirpath):
            # Prune excluded directories in-place.
            dirs[:] = [
                d for d in sorted(dirs)
                if not self._is_excluded(d)
            ]
            for fname in sorted(files):
                if not self._is_excluded(fname):
                    self._add_file(os.path.join(root, fname))

    def _add_file(self, filepath: str) -> None:
        filepath = os.path.normpath(filepath)
        if filepath in self.files:
            return
        size = os.path.getsize(filepath)
        if size > SIZE_WARNING_THRESHOLD:
            warnings.warn(
                f"Large file ({size / 1024 / 1024:.1f} MB): {filepath}"
            )
        self.files.append(filepath)

    def _is_excluded(self, name: str) -> bool:
        return any(
            fnmatch.fnmatch(name, pat.rstrip("/"))
            for pat in self.exclude
        )

    @staticmethod
    def _render_file(pdf: FPDF, filepath: str) -> None:
        """Render a single file's header, content, and footer."""
        header = f"--- FILE: {filepath} ---"
        footer = "--- END OF FILE ---"

        pdf.set_font("Courier", "B", 11)
        pdf.multi_cell(0, 5, _safe_text(header))
        pdf.ln(3)

        content = read_file(filepath)

        pdf.set_font("Courier", size=8)
        pdf.multi_cell(0, 4, _safe_text(content))
        pdf.ln(3)

        pdf.set_font("Courier", "B", 11)
        pdf.multi_cell(0, 5, _safe_text(footer))


class _ArchivePDF(FPDF):
    """Thin FPDF subclass for consistent page headers/footers."""

    def header(self) -> None:
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 5, "ZiPDF Archive", align="L")
        self.ln(8)

    def footer(self) -> None:
        self.set_y(-15)
        self.set_font("Helvetica", "I", 8)
        self.cell(0, 10, f"Page {self.page_no()}/{{nb}}", align="C")


class _ScratchPDF(FPDF):
    """Headless PDF used only for the dry-run page-count pass."""
