"""Chunking strategies (native C++ and Python fallback) behind the ``Chunker`` port."""

from code_rag.chunking.factory import ChunkerMode, create_chunker
from code_rag.chunking.spec import LanguageCatalog, default_catalog

__all__ = ["ChunkerMode", "LanguageCatalog", "create_chunker", "default_catalog"]
