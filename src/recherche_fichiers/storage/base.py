from __future__ import annotations

import json
from pathlib import Path
import re
import sqlite3
from typing import Any

import chromadb

try:
    from recherche_fichiers.config import settings
except ImportError:
    settings = None  # type: ignore[assignment]


def _default_lexical_persist_path() -> str:
    """Calcule le chemin par défaut de la base SQLite FTS5 à partir de `settings`."""
    if settings is not None and settings.data_dir is not None:
        return str(Path(settings.data_dir) / "lexical.db")
    return "data/lexical.db"


def _default_chroma_persist_path() -> str:
    """Calcule le chemin par défaut de ChromaDB à partir de `settings`."""
    if settings is not None and settings.chroma_persist_path:
        return settings.chroma_persist_path
    if settings is not None and settings.data_dir is not None:
        return str(Path(settings.data_dir) / "chroma")
    return "data/chroma"


def _default_chroma_collection_name() -> str:
    """Retourne le nom de collection ChromaDB par défaut depuis `settings`."""
    if settings is not None and settings.chroma_collection_name:
        return settings.chroma_collection_name
    return "documents"


def _default_top_k() -> int:
    """Retourne le `top_k` par défaut depuis `settings`."""
    if settings is not None and settings.top_k:
        return settings.top_k
    return 5


class LexicalStore:
    """
    Gère le stockage et la recherche lexicale des chunks avec SQLite FTS5.
    """

    def __init__(self, persist_path: str | Path | None = None):
        resolved_path = (
            _default_lexical_persist_path()
            if persist_path is None
            else str(persist_path)
        )

        # Crée le dossier de la base si nécessaire.
        if resolved_path != ":memory:":
            Path(resolved_path).parent.mkdir(parents=True, exist_ok=True)

        # Ouvre la base SQLite.
        self.connection = sqlite3.connect(resolved_path, check_same_thread=False)

        # Crée la table qui conserve le texte et les métadonnées des chunks.
        self.connection.execute("""
            CREATE TABLE IF NOT EXISTS documents (
                id TEXT PRIMARY KEY,
                content TEXT NOT NULL,
                metadata TEXT
            )
            """)

        # Crée l'index lexical FTS5 utilisé pour la recherche.
        self.connection.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS chunks_fts
            USING fts5(id UNINDEXED, content)
            """)

        # Enregistre la création des tables.
        self.connection.commit()

    def replace_document(
        self,
        document_id: str,
        ids: list[str],
        documents: list[str],
        metadatas: list[dict],
    ) -> None:
        """Remplace en une transaction tous les chunks d'un document."""
        if not ids:
            return
        if len(ids) != len(documents):
            raise ValueError("ids et documents doivent avoir la même longueur.")
        if len(metadatas) != len(ids):
            raise ValueError("metadatas doit avoir la même longueur que ids.")

        metadata_values = [json.dumps(metadata) for metadata in metadatas]
        with self.connection:
            self.connection.execute(
                """
                DELETE FROM chunks_fts
                WHERE id IN (
                    SELECT id FROM documents
                    WHERE json_extract(metadata, '$.document_id') = ?
                )
                """,
                (document_id,),
            )
            self.connection.execute(
                "DELETE FROM documents WHERE json_extract(metadata, '$.document_id') = ?",
                (document_id,),
            )
            self.connection.executemany(
                "INSERT INTO documents (id, content, metadata) VALUES (?, ?, ?)",
                zip(ids, documents, metadata_values),
            )
            self.connection.executemany(
                "INSERT INTO chunks_fts (id, content) VALUES (?, ?)",
                zip(ids, documents),
            )

    def delete_documents_outside_directory(self, directory: str | Path) -> int:
        """Supprime les chunks dont la source n'appartient pas au dossier retenu."""
        root = Path(directory).expanduser().resolve()
        rows = self.connection.execute(
            "SELECT id, metadata FROM documents"
        ).fetchall()
        ids_to_delete: list[str] = []
        for document_id, metadata_json in rows:
            metadata = json.loads(metadata_json) if metadata_json else {}
            source_path = metadata.get("source_path")
            if not source_path:
                ids_to_delete.append(document_id)
                continue
            try:
                Path(source_path).expanduser().resolve().relative_to(root)
            except (TypeError, ValueError):
                ids_to_delete.append(document_id)

        if not ids_to_delete:
            return 0

        placeholders = ", ".join("?" for _ in ids_to_delete)
        with self.connection:
            self.connection.execute(
                f"DELETE FROM chunks_fts WHERE id IN ({placeholders})",
                ids_to_delete,
            )
            self.connection.execute(
                f"DELETE FROM documents WHERE id IN ({placeholders})",
                ids_to_delete,
            )
        return len(ids_to_delete)

    def search(
        self,
        query: str,
        k: int | None = None,
        formats: set[str] | None = None,
    ) -> dict:
        """Recherche les k chunks les mieux classés par BM25."""
        resolved_k = _default_top_k() if k is None else k

        # Vérifie que le nombre de résultats demandé est valide.
        if resolved_k <= 0:
            raise ValueError("k doit être supérieur à 0.")

        # Nettoyage des mots pour éviter les erreurs de syntaxe SQLite FTS5
        # (ex: ponctuation isolée comme '?', parenthèses, guillemets).
        tokens = re.findall(r"\w+", query)
        if not tokens:
            return {
                "ids": [[]],
                "documents": [[]],
                "metadatas": [[]],
                "scores": [[]],
            }

        # Encadrement de chaque token pour forcer une recherche de termes littéraux sécurisée.
        safe_query = " ".join(f'"{token}"' for token in tokens)
        normalized_formats = {
            file_format.lower().lstrip(".") for file_format in (formats or set())
        }
        where_clauses = ["chunks_fts MATCH ?"]
        parameters: list[str | int] = [safe_query]
        if normalized_formats:
            placeholders = ", ".join("?" for _ in normalized_formats)
            where_clauses.append(
                "LOWER(json_extract(documents.metadata, '$.format')) "
                f"IN ({placeholders})"
            )
            parameters.extend(sorted(normalized_formats))
        parameters.append(resolved_k)

        try:
            # Recherche les chunks correspondants et les classe avec BM25.
            rows = self.connection.execute(
                f"""
                SELECT chunks_fts.id, chunks_fts.content, documents.metadata,
                       bm25(chunks_fts) AS score
                FROM chunks_fts
                JOIN documents ON documents.id = chunks_fts.id
                WHERE {" AND ".join(where_clauses)}
                ORDER BY score
                LIMIT ?
                """,
                parameters,
            ).fetchall()
        except sqlite3.OperationalError:
            rows = []

        # Renvoie les résultats dans une structure similaire à VectorStore.
        return {
            "ids": [[row[0] for row in rows]],
            "documents": [[row[1] for row in rows]],
            "metadatas": [
                [json.loads(row[2]) if row[2] is not None else None for row in rows]
            ],
            "scores": [[row[3] for row in rows]],
        }

    def close(self) -> None:
        """Ferme la connexion SQLite."""
        self.connection.close()

    def clear(self) -> None:
        """Vide complètement l'index lexical SQLite."""
        with self.connection:
            self.connection.execute("DELETE FROM chunks_fts")
            self.connection.execute("DELETE FROM documents")

    def count(self) -> int:
        """Retourne le nombre de documents indexés."""
        return int(
            self.connection.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        )

    def source_paths(self) -> list[str]:
        """Retourne les chemins source uniques présents dans les métadonnées."""
        rows = self.connection.execute(
            """
            SELECT DISTINCT json_extract(metadata, '$.source_path')
            FROM documents
            WHERE metadata IS NOT NULL
            """
        ).fetchall()
        return sorted(
            source_path
            for (source_path,) in rows
            if isinstance(source_path, str) and source_path
        )


class VectorStore:
    """
    Gère le stockage et la recherche des vecteurs avec ChromaDB.
    """

    def __init__(
        self,
        persist_path: str | Path | None = None,
        collection_name: str | None = None,
    ):
        resolved_path = (
            _default_chroma_persist_path()
            if persist_path is None
            else str(persist_path)
        )
        resolved_collection = (
            _default_chroma_collection_name()
            if collection_name is None
            else collection_name
        )

        # Initialise la base ChromaDB.
        self.client = chromadb.PersistentClient(path=resolved_path)
        self.collection_name = resolved_collection

        # Récupère ou crée la collection.
        self.collection = self.client.get_or_create_collection(name=resolved_collection)

    def clear(self) -> None:
        """Supprime et recrée la collection ChromaDB (utile si la dimension change)."""
        try:
            self.client.delete_collection(name=self.collection_name)
        except Exception:
            pass
        self.collection = self.client.get_or_create_collection(
            name=self.collection_name
        )

    def replace_document(
        self,
        document_id: str,
        ids: list[str],
        documents: list[str],
        embeddings: list[list[float]],
        metadatas: list[dict],
    ) -> None:
        """Met à jour les chunks d'un document et supprime ses anciens chunks."""
        if not ids:
            return
        if not (len(ids) == len(documents) == len(embeddings)):
            raise ValueError(
                "ids, documents et embeddings doivent avoir la même longueur."
            )
        if len(metadatas) != len(ids):
            raise ValueError("metadatas doit avoir la même longueur que ids.")

        existing_ids = set(
            self.collection.get(
                where={"document_id": document_id},
                include=["metadatas"],
            )["ids"]
        )
        self.collection.upsert(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )
        obsolete_ids = sorted(existing_ids.difference(ids))
        if obsolete_ids:
            self.collection.delete(ids=obsolete_ids)

    def delete_documents_outside_directory(self, directory: str | Path) -> int:
        """Supprime les vecteurs dont la source n'appartient pas au dossier retenu."""
        root = Path(directory).expanduser().resolve()
        records = self.collection.get(include=["metadatas"])
        record_ids = records["ids"]
        record_metadatas = records.get("metadatas")
        if record_metadatas is None:
            record_metadatas = [None] * len(record_ids)

        ids_to_delete: list[str] = []
        for chunk_id, metadata in zip(record_ids, record_metadatas):
            source_path = (metadata or {}).get("source_path")
            if not source_path:
                ids_to_delete.append(chunk_id)
                continue
            try:
                Path(source_path).expanduser().resolve().relative_to(root)
            except (TypeError, ValueError):
                ids_to_delete.append(chunk_id)

        if ids_to_delete:
            self.collection.delete(ids=ids_to_delete)
        return len(ids_to_delete)

    def search(
        self,
        query_embedding: list[float] | None = None,
        k: int | None = None,
        embedding: list[float] | None = None,
        where: dict[str, Any] | None = None,
    ) -> dict:
        """
        Recherche les k chunks les plus proches.
        """
        target_embedding = query_embedding if query_embedding is not None else embedding
        if target_embedding is None:
            raise ValueError("Un vecteur d'embedding doit être fourni.")

        resolved_k = _default_top_k() if k is None else k
        if resolved_k <= 0:
            raise ValueError("k doit être supérieur à 0.")

        # Recherche les chunks les plus similaires.
        query_options: dict[str, Any] = {
            "query_embeddings": [target_embedding],
            "n_results": resolved_k,
        }
        if where is not None:
            query_options["where"] = where
        return self.collection.query(**query_options)

    def count(self) -> int:
        """Retourne le nombre de vecteurs indexés."""
        return int(self.collection.count())
