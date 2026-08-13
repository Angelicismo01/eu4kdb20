"""Public API for EU4-KB."""

from .knowledge import KnowledgeBase
from .models import Diagnostic, Entity, SearchResult, SourceRef, Symbol

__all__ = [
    "Diagnostic",
    "Entity",
    "KnowledgeBase",
    "SearchResult",
    "SourceRef",
    "Symbol",
]

__version__ = "2.0.0a1"

