"""Backward-compatible re-exports for Python parsing and directory indexing."""
from app.services.parsers.indexer import index_directory
from app.services.parsers.python_parser import parse_python_detailed, parse_python_file

__all__ = ["index_directory", "parse_python_detailed", "parse_python_file"]
