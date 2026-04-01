"""ZiPDF — Bundle files into LLM-optimised PDF archives."""

from .core import ZiPDF
from .reader import register, read_file

__all__ = ["ZiPDF", "register", "read_file"]
__version__ = "0.1.0"
