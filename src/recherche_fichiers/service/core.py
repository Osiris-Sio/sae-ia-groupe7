"""
service/core.py

Pipeline d'indexation et de recherche sémantique et lexicale

Ce module orchestre :
    - la lecture et le découpage (chunking) des fichiers          -> service/utils.py
    - la génération des embeddings via Ollama / EmbeddingGemma    -> ollama_client/embedding.py
    - le stockage vectoriel (ChromaDB) et lexical (BM25)          -> storage/base.py
    - la synthèse via le LLM (Gemma)                              -> ollama_client/llm.py
"""

# --------------- #
# --- Modules --- #
# --------------- #

from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
import sys
from typing import Any

# Permet la résolution des modules que le script soit lancé directement ou via le package
_src_dir = Path(__file__).resolve().parents[2]
if str(_src_dir) not in sys.path:
    sys.path.insert(0, str(_src_dir))

logger = logging.getLogger(__name__)

try:
    from recherche_fichiers.config import settings
except ImportError:
    settings = None  # type: ignore[assignment]

from recherche_fichiers.ollama_client import OllamaError, get_embedding
from recherche_fichiers.ollama_client.llm import summarize_documents
from recherche_fichiers.service import utils
from recherche_fichiers.storage.base import LexicalStore, VectorStore

# -------------------------------------- #
# --- Constantes/ Variables globales --- #
# -------------------------------------- #

SUPPORTED_FORMATS: set[str] = (
    set(settings.supported_formats)
    if settings is not None
    else {".txt", ".md", ".pdf", ".docx", ".csv", ".nb", ".xml", ".xlsx"}
)
DEFAULT_TOP_K: int = settings.top_k if settings is not None else 5
DEFAULT_DEMO_DIR: Path = (
    settings.demo_dir
    if settings is not None and settings.demo_dir is not None
    else Path("data/demo")
)

_vector_store: VectorStore | None = None
_lexical_store: LexicalStore | None = None

# ----------------- #
# --- Fonctions --- #
# ----------------- #


def _get_vector_store() -> VectorStore:
    """Accès paresseux (lazy) à l'instance unique de VectorStore."""
    global _vector_store
    if _vector_store is None:
        _vector_store = VectorStore()
    return _vector_store


def _get_lexical_store() -> LexicalStore:
    """Accès paresseux (lazy) à l'instance unique de LexicalStore."""
    global _lexical_store
    if _lexical_store is None:
        _lexical_store = LexicalStore()
    return _lexical_store


def get_indexed_directory() -> Path | None:
    """Infère le dossier source commun des documents actuellement indexés."""
    source_directories = {
        Path(source_path).expanduser().resolve().parent
        for source_path in _get_lexical_store().source_paths()
    }
    if not source_directories:
        return None

    try:
        common_directory = Path(
            os.path.commonpath([str(directory) for directory in source_directories])
        )
    except ValueError:
        return None

    if len(source_directories) > 1 and common_directory == Path(
        common_directory.anchor
    ):
        return None
    return common_directory if common_directory.is_dir() else None


async def index_directory(path: str | Path) -> int:
    """
    Indexe, de bout en bout, tous les fichiers pris en charge d'un répertoire (recherche récursive)
    lecture -> chunking -> embedding -> stockage VectorStore & LexicalStore.

    Args:
        path: chemin du répertoire à indexer.

    Returns:
        Le nombre total de chunks indexés.

    Raises:
        NotADirectoryError: si `path` n'est pas un répertoire existant.
    """
    directory = Path(path)
    if not directory.is_dir():
        raise NotADirectoryError(f"Le chemin '{path}' n'est pas un répertoire valide.")

    files = utils.list_files_by_format(directory, SUPPORTED_FORMATS)
    if not files:
        logger.warning("Aucun fichier compatible trouvé dans %s", path)
        return 0

    total_chunks = 0
    for file_path in files:
        total_chunks += await _index_file(file_path)

    logger.info(
        "Indexation terminée : %d chunk(s) ajouté(s) depuis %s", total_chunks, path
    )
    return total_chunks


async def index_directory_exclusive(path: str | Path) -> int:
    """Indexe un dossier puis retire de l'index les sources des autres dossiers."""
    directory = Path(path).expanduser().resolve()
    indexed_chunks = await index_directory(directory)
    if indexed_chunks == 0:
        return 0

    removed_vectors = _get_vector_store().delete_documents_outside_directory(directory)
    removed_lexical = _get_lexical_store().delete_documents_outside_directory(directory)
    logger.info(
        "Index limité à %s : %d ancien(s) vecteur(s) et %d chunk(s) lexical(aux) supprimé(s)",
        directory,
        removed_vectors,
        removed_lexical,
    )
    return indexed_chunks


async def _index_file(file_path: Path) -> int:
    """Indexe un unique fichier : lecture, chunking, embedding, stockage vectoriel et lexical."""

    try:
        content = utils.load_file_content(file_path)
    except Exception as e:
        logger.error("Impossible de lire le fichier %s: %s", file_path, e)
        return 0

    if not content.strip():
        logger.warning("Fichier vide ignoré : %s", file_path)
        return 0

    document_id = utils.make_document_id(file_path)
    chunks = utils.chunk_text(content)

    ids: list[str] = []
    embeddings: list[list[float]] = []
    documents: list[str] = []
    metadatas: list[dict] = []

    for chunk_index, chunk_content in enumerate(chunks):

        # Récupération du vecteur d'embedding
        try:
            embedding_vector = await get_embedding(chunk_content)
        except Exception as e:
            logger.error("Échec de l'embedding pour le chunk: %s", e)
            continue  # Passer au chunk suivant sans faire planter l'application

        # Création d'un identifiant unique pour le chunk
        chunk_id = f"{document_id}_{chunk_index}"

        ids.append(chunk_id)
        embeddings.append(embedding_vector)
        documents.append(chunk_content)
        metadatas.append(
            {
                "chunk_id": chunk_id,
                "document_id": document_id,
                "source_path": str(file_path),
                "format": file_path.suffix.lstrip("."),
                "chunk_index": chunk_index,
            }
        )

    if ids:
        # Stockage dans le store vectoriel (ChromaDB)
        _get_vector_store().replace_document(
            document_id=document_id,
            ids=ids,
            embeddings=embeddings,
            documents=documents,
            metadatas=metadatas,
        )

        # Stockage simultané dans le store lexical (BM25) avec les mêmes chunk_ids
        _get_lexical_store().replace_document(
            document_id=document_id,
            ids=ids,
            documents=documents,
            metadatas=metadatas,
        )

    logger.info("Fichier indexé : %s (%d chunk(s))", file_path, len(ids))

    return len(ids)


async def search_mixed(
    query: str,
    mode: str = "hybrid",
    k: int | None = None,
    extensions: set[str] | list[str] | None = None,
    start_directory: str | Path | None = None,
) -> list[dict]:
    """
    Recherche multi-mode : oriente vers le store lexical, le store vectoriel, ou combine les deux en mode hybride.

    Args:
        query: texte de la requête utilisateur.
        mode : mode de recherche parmi "vectorial", "lexical", "hybrid".
        k    : nombre de résultats à retourner (top-k, défaut: `settings.top_k`).

    Returns:
        Liste de résultats (dicts avec 'content', 'source_path', 'chunk_index', 'score'), triés par pertinence.
    """
    resolved_k = DEFAULT_TOP_K if k is None else k

    if not query or not query.strip():
        return []

    mode = mode.lower()
    if mode not in {"vectorial", "lexical", "hybrid"}:
        raise ValueError(
            f"Mode de recherche inconnu : '{mode}'. Valeurs acceptées : 'vectorial', 'lexical', 'hybrid'."
        )

    normalized_extensions = {
        f".{extension.lower().lstrip('.')}" for extension in (extensions or [])
    }
    directory = (
        Path(start_directory).expanduser().resolve()
        if start_directory is not None and str(start_directory).strip()
        else None
    )
    if directory is not None and not directory.is_dir():
        raise ValueError(f"Le dossier de départ n'existe pas : {directory}")

    format_filter = (
        {"format": {"$in": sorted(ext.lstrip(".") for ext in normalized_extensions)}}
        if normalized_extensions
        else None
    )

    def apply_filters(results: list[dict]) -> list[dict]:
        if not normalized_extensions and directory is None:
            return results

        filtered = []
        for result in results:
            source_path = result.get("source_path")
            if not source_path:
                continue
            if (
                normalized_extensions
                and Path(source_path).suffix.lower() not in normalized_extensions
            ):
                continue
            if directory is not None:
                try:
                    Path(source_path).expanduser().resolve().relative_to(directory)
                except ValueError:
                    continue
            filtered.append(result)
        return filtered

    # Mode 1 : Recherche vectorielle pure
    if mode == "vectorial":
        try:
            query_embedding = await get_embedding(query)
        except OllamaError:
            raise
        except Exception as e:
            logger.error("Échec de l'embedding : %s", e)
            return []
        vector_store = _get_vector_store()
        vector_count = vector_store.count() if directory is not None else resolved_k
        if vector_count == 0:
            return []
        search_options = {"where": format_filter} if format_filter else {}
        raw_results = await asyncio.to_thread(
            lambda: vector_store.search(
                embedding=query_embedding,
                k=max(vector_count, resolved_k) if directory is not None else resolved_k,
                **search_options,
            )
        )
        return apply_filters(utils.format_search_results(raw_results))[:resolved_k]

    # Mode 2 : Recherche lexicale pure
    if mode == "lexical":
        lexical_store = _get_lexical_store()
        lexical_count = lexical_store.count() if directory is not None else resolved_k
        if lexical_count == 0:
            return []
        search_options = (
            {"formats": normalized_extensions} if normalized_extensions else {}
        )
        raw_results = await asyncio.to_thread(
            lambda: lexical_store.search(
                query=query,
                k=max(lexical_count, resolved_k)
                if directory is not None
                else resolved_k,
                **search_options,
            )
        )
        return apply_filters(utils.format_search_results(raw_results))[:resolved_k]

    # Mode 3 : Recherche hybride (RRF - Reciprocal Rank Fusion)
    try:
        query_embedding = await get_embedding(query)
        vector_store = _get_vector_store()
        vector_count = vector_store.count() if directory is not None else resolved_k * 2
        if vector_count == 0:
            vec_raw = {}
        else:
            search_options = {"where": format_filter} if format_filter else {}
            vec_raw = await asyncio.to_thread(
                lambda: vector_store.search(
                    embedding=query_embedding,
                    k=max(vector_count, resolved_k * 2)
                    if directory is not None
                    else resolved_k * 2,
                    **search_options,
                )
            )
    except OllamaError:
        raise
    except Exception as e:
        logger.error("Échec de la partie vectorielle en mode hybride : %s", e)
        vec_raw = {}

    lexical_store = _get_lexical_store()
    lexical_count = (
        lexical_store.count() if directory is not None else resolved_k * 2
    )
    lexical_search_options = (
        {"formats": normalized_extensions} if normalized_extensions else {}
    )
    if lexical_count == 0:
        lex_raw = {}
    else:
        lex_raw = await asyncio.to_thread(
            lambda: lexical_store.search(
                query=query,
                k=max(lexical_count, resolved_k * 2)
                if directory is not None
                else resolved_k * 2,
                **lexical_search_options,
            )
        )

    vec_results = apply_filters(utils.format_search_results(vec_raw))
    lex_results = apply_filters(utils.format_search_results(lex_raw))

    return _reciprocal_rank_fusion(vec_results, lex_results, k=resolved_k)


def _reciprocal_rank_fusion(
    vector_results: list[dict],
    lexical_results: list[dict],
    k: int = DEFAULT_TOP_K,
    rrf_k: int = 60,
) -> list[dict]:
    """
    Combine et réordonne deux listes de résultats en utilisant l'algorithme Reciprocal Rank Fusion (RRF).
    Score RRF = sum(1 / (rrf_k + rank))
    """
    scores: dict[str, float] = {}
    doc_map: dict[str, dict] = {}

    def _process_results(results_list: list[dict]):
        for rank, res in enumerate(results_list, start=1):
            key = (res.get("source_path"), res.get("chunk_index"))
            if key not in doc_map:
                doc_map[key] = res
            scores[key] = scores.get(key, 0.0) + (1.0 / (rrf_k + rank))

    _process_results(vector_results)
    _process_results(lexical_results)

    sorted_keys = sorted(scores.keys(), key=lambda item: scores[item], reverse=True)

    fused_results = []
    for key in sorted_keys[:k]:
        item = doc_map[key].copy()
        item["score"] = scores[key]
        fused_results.append(item)

    return fused_results


async def synthesize(query: str, chunks: list[dict | Any]) -> str:
    """
    Construit la liste des contenus à partir des chunks récupérés et génère une synthèse textuelle
    en utilisant la fonction summarize_documents du module LLM.
    """
    if not query or not str(query).strip() or not chunks:
        return "Aucun contenu pertinent n'a été trouvé pour générer une synthèse."

    contents = []
    for chunk in chunks:
        if isinstance(chunk, dict):
            source = chunk.get("source_path", "Inconnu")
            chunk_idx = chunk.get("chunk_index", 0)
            content = chunk.get("content", "")
            if content.strip():
                # On structure le contenu pour que le LLM conserve la traçabilité des sources et des chunks
                contents.append(f"Fichier : {source} (Chunk {chunk_idx})\n{content}")
        elif isinstance(chunk, str) and chunk.strip():
            contents.append(chunk)

    if not contents:
        return "Aucun contenu valide n'a pu être extrait pour générer une synthèse."

    try:
        response = await summarize_documents(contents=contents, query=query)
        return response
    except Exception as e:
        logger.error("Erreur lors de la génération de la synthèse : %s", e)
        return f"Erreur lors de la génération de la synthèse : {e}"


################################################################0###############################
### FONCTION OBSOLÈTE : A SUPPRIMER DÈS QUE TOUS LES APPELS ONT ÉTÉ NETTOYÉS DANS LE PROJET ###
###############################################################################################


async def search(query: str, k: int | None = None) -> list[dict]:
    """
    Recherche sémantique par défaut (conserve la rétrocompatibilité).
    """

    import warnings

    warnings.warn(
        "La fonction 'search' est obsolète, utilisez 'search_mixed(query, mode='vectorial', k=k)' à la place.",
        DeprecationWarning,
        stacklevel=2,
    )
    return await search_mixed(query=query, mode="vectorial", k=k)


###############################################################################################
### FONCTION OBSOLÈTE : A SUPPRIMER DÈS QUE TOUS LES APPELS ONT ÉTÉ NETTOYÉS DANS LE PROJET ###
###############################################################################################

# ------------ #
# --- Main --- #
# ------------ #

if __name__ == "__main__":

    # Démonstration de bout en bout, sans création de fichier de test dédié. Usage : python core.py [chemin_du_dossier]
    import sys

    logging.basicConfig(level=logging.INFO)
    demo_path = sys.argv[1] if len(sys.argv) > 1 else str(DEFAULT_DEMO_DIR)

    async def _demo() -> None:
        print(f"Indexation de : {demo_path}")
        nb_chunks = await index_directory(demo_path)
        print(f"-> {nb_chunks} chunk(s) indexé(s).\n")

        query = "exercice"
        for mode in ["vectorial", "lexical", "hybrid"]:
            print(f"Recherche mode '{mode}' : '{query}'")
            results = await search_mixed(query, mode=mode, k=3)
            for i, result in enumerate(results, start=1):
                print(
                    f"  {i}. [{result['source_path']} - chunk {result['chunk_index']}] "
                    f"score={result['score']:.4f}"
                )
                print(f"     {result['content'][:100]}...")
            print()

            # Test de la fonction synthesize
            if results and mode == "hybrid":
                print("Test de la synthèse sur les résultats hybrides...")
                synth = await synthesize(query, results)
                print(f"Synthèse :\n{synth}\n")

    asyncio.run(_demo())
