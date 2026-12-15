"""
Package service : Orchestration de la recherche et de l'indexation sémantique et lexicale.
"""

from .core import (
    clear_index,
    get_indexed_directory,
    index_directory,
    index_directory_exclusive,
    search,
    search_mixed,
    synthesize,
)
from .utils import (
    CHUNK_OVERLAP,
    CHUNK_SIZE,
    chunk_text,
    format_search_results,
    list_files_by_format,
    load_file_content,
    make_document_id,
    read_csv_file,
    read_docx_file,
    read_pdf_file,
    read_text_file,
    read_xlsx_file,
    read_xml_file,
)

__all__ = [
    # Core
    "get_indexed_directory",
    "index_directory",
    "index_directory_exclusive",
    "search_mixed",
    "search",  # Conservé pour la rétrocompatibilité
    "synthesize",
    # Utils
    "CHUNK_SIZE",
    "CHUNK_OVERLAP",
    "list_files_by_format",
    "read_text_file",
    "read_pdf_file",
    "read_docx_file",
    "read_csv_file",
    "read_xml_file",
    "read_xlsx_file",
    "load_file_content",
    "make_document_id",
    "chunk_text",
    "format_search_results",
]