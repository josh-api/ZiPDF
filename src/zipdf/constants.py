"""Constants and defaults for ZiPDF."""

# Files/directories excluded by default when scanning directories.
DEFAULT_EXCLUDES = {
    ".git",
    "__pycache__",
    ".DS_Store",
    "node_modules",
    ".env",
    ".venv",
    "venv",
    "*.pyc",
    "*.pyo",
    "*.egg-info",
    "dist",
    "build",
}

# Warn (but still include) files larger than this threshold.
SIZE_WARNING_THRESHOLD = 5 * 1024 * 1024  # 5 MB

# System prompt written on the first page of every generated PDF.
SYSTEM_PROMPT = (
    "--- START OF ARCHIVE CONTEXT ---\n"
    "\n"
    "This PDF is a ZiPDF archive: a compiled, multi-file bundle optimised for "
    "LLM context ingestion.\n"
    "\n"
    "Structure:\n"
    "  - Each original file begins with a header line:\n"
    "      --- FILE: [path/to/file.ext] ---\n"
    "  - The raw content follows.\n"
    "  - Each file ends with a footer line:\n"
    "      --- END OF FILE ---\n"
    "\n"
    "A Table of Contents with page numbers is provided on the next page.\n"
    "Please read and parse the entire document before responding to prompts.\n"
    "\n"
    "--- END OF ARCHIVE CONTEXT ---"
)
