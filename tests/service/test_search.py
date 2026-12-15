"""
tests/service/test_search.py

Tests de validation pour la recherche lexicale, vectorielle et hybride.
"""

import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

# Ajout du dossier 'src' au chemin de recherche Python
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from recherche_fichiers.service import core
from recherche_fichiers.storage.base import LexicalStore, VectorStore


def _seed_index(
    store: LexicalStore | VectorStore,
    ids: list[str],
    documents: list[str],
    metadatas: list[dict],
    embeddings: list[list[float]] | None = None,
) -> None:
    grouped_chunks: dict[str, list[tuple[str, str, dict, list[float] | None]]] = {}
    for index, (chunk_id, document, metadata) in enumerate(
        zip(ids, documents, metadatas)
    ):
        document_id = metadata.get("document_id", chunk_id)
        chunk_metadata = {**metadata, "document_id": document_id}
        embedding = embeddings[index] if embeddings is not None else None
        grouped_chunks.setdefault(document_id, []).append(
            (chunk_id, document, chunk_metadata, embedding)
        )

    for document_id, chunks in grouped_chunks.items():
        ids_for_document = [chunk_id for chunk_id, _, _, _ in chunks]
        documents_for_document = [document for _, document, _, _ in chunks]
        metadatas_for_document = [metadata for _, _, metadata, _ in chunks]
        if isinstance(store, LexicalStore):
            store.replace_document(
                document_id=document_id,
                ids=ids_for_document,
                documents=documents_for_document,
                metadatas=metadatas_for_document,
            )
        else:
            if any(embedding is None for _, _, _, embedding in chunks):
                raise ValueError("Un vecteur est requis pour chaque chunk vectoriel.")
            embeddings_for_document = [
                embedding for _, _, _, embedding in chunks
            ]
            store.replace_document(
                document_id=document_id,
                ids=ids_for_document,
                documents=documents_for_document,
                embeddings=[
                    embedding
                    for embedding in embeddings_for_document
                    if embedding is not None
                ],
                metadatas=metadatas_for_document,
            )


class SearchIntegrationTests(unittest.IsolatedAsyncioTestCase):
    """
    Tests de recherche couvrant le store lexical, le store vectoriel et la fusion hybride.
    """

    def setUp(self):
        """Initialise un environnement temporaire avec des stores dédiés."""
        self.temp_dir = tempfile.TemporaryDirectory()
        self.db_path = Path(self.temp_dir.name) / "test_lexical.db"
        self.chroma_path = str(Path(self.temp_dir.name) / "chroma")

        self.lexical_store = LexicalStore(persist_path=str(self.db_path))
        self.vector_store = VectorStore(
            persist_path=self.chroma_path, collection_name="test_col"
        )

        # Remplacement des stores globaux par les stores de test
        core._lexical_store = self.lexical_store
        core._vector_store = self.vector_store

    def tearDown(self):
        """Nettoie les ressources et bases temporaires."""
        self.lexical_store.close()
        core._lexical_store = None
        core._vector_store = None
        try:
            self.temp_dir.cleanup()
        except Exception:
            pass

    def test_lexical_search_returns_coherent_results(self):
        """
        LexicalStore.search() retourne des résultats cohérents
        sur une requête test avec le classement BM25.
        """
        ids = ["doc_1", "doc_2", "doc_3"]
        docs = [
            "Le tri à bulles est un algorithme de tri simple.",
            "La récursion est une méthode fondamentale en informatique.",
            "Le tri par fusion utilise le principe diviser pour régner.",
        ]
        metadatas = [
            {"source_path": "tri.txt", "chunk_index": 0},
            {"source_path": "recursion.txt", "chunk_index": 0},
            {"source_path": "fusion.txt", "chunk_index": 0},
        ]

        _seed_index(self.lexical_store, ids, docs, metadatas)

        # Recherche du mot exact "algorithme"
        results = self.lexical_store.search("algorithme", k=2)

        self.assertEqual(len(results["ids"][0]), 1)
        self.assertEqual(results["ids"][0][0], "doc_1")
        self.assertIn("tri à bulles", results["documents"][0][0])

    async def test_chunk_id_identical_between_sqlite_and_chromadb(self):
        """
        Vérifie que le chunk_id est rigoureusement identique
        entre ChromaDB et SQLite lors de l'indexation.
        """
        file_path = Path(self.temp_dir.name) / "test_doc.txt"
        file_path.write_text(
            "Premier paragraphe.\nDeuxième paragraphe.", encoding="utf-8"
        )

        fake_embedding = [0.1] * 768
        with patch(
            "recherche_fichiers.service.core.get_embedding",
            new_callable=AsyncMock,
            return_value=fake_embedding,
        ):
            nb_chunks = await core._index_file(file_path)

        self.assertGreater(nb_chunks, 0)

        # Vérification des IDs enregistrés dans SQLite
        sqlite_rows = self.lexical_store.connection.execute(
            "SELECT id FROM documents ORDER BY id"
        ).fetchall()
        sqlite_ids = [r[0] for r in sqlite_rows]

        # Vérification des IDs enregistrés dans ChromaDB
        chroma_res = self.vector_store.collection.get()
        chroma_ids = sorted(chroma_res["ids"])

        self.assertEqual(sqlite_ids, chroma_ids)
        self.assertIn("test_doc_txt", sqlite_ids[0])
        self.assertTrue(sqlite_ids[0].endswith("_0"))

    async def test_reindexing_replaces_old_chunks_without_duplicates(self):
        file_path = Path(self.temp_dir.name) / "reindexed.txt"
        file_path.write_text(
            "Ancien contenu répété.\n" * 150,
            encoding="utf-8",
        )
        with patch(
            "recherche_fichiers.service.core.get_embedding",
            new_callable=AsyncMock,
            return_value=[0.1] * 768,
        ):
            initial_chunks = await core._index_file(file_path)
            self.assertGreater(initial_chunks, 1)
            file_path.write_text("Contenu révisé.", encoding="utf-8")
            updated_chunks = await core._index_file(file_path)

        self.assertEqual(updated_chunks, 1)
        self.assertEqual(self.lexical_store.count(), 1)
        self.assertEqual(self.vector_store.count(), 1)
        sqlite_ids = {
            row[0]
            for row in self.lexical_store.connection.execute(
                "SELECT id FROM documents"
            ).fetchall()
        }
        chroma_ids = set(self.vector_store.collection.get()["ids"])
        self.assertEqual(sqlite_ids, chroma_ids)
        self.assertEqual(self.lexical_store.search("Ancien")["ids"][0], [])

    async def test_index_directory_exclusive_keeps_only_last_selected_directory(self):
        root = Path(self.temp_dir.name)
        previous_directory = root / "previous"
        latest_directory = root / "latest"
        previous_directory.mkdir()
        latest_directory.mkdir()
        (previous_directory / "previous.txt").write_text(
            "contenu ancien unique", encoding="utf-8"
        )
        (latest_directory / "latest.txt").write_text(
            "contenu dernier unique", encoding="utf-8"
        )

        with patch(
            "recherche_fichiers.service.core.get_embedding",
            new_callable=AsyncMock,
            return_value=[0.1] * 768,
        ):
            self.assertEqual(
                await core.index_directory_exclusive(previous_directory), 1
            )
            self.assertEqual(
                await core.index_directory_exclusive(latest_directory), 1
            )

        self.assertEqual(self.lexical_store.count(), 1)
        self.assertEqual(self.vector_store.count(), 1)
        self.assertEqual(self.lexical_store.search("ancien")["ids"][0], [])
        indexed_paths = {
            Path(metadata["source_path"]).resolve()
            for metadata in self.vector_store.collection.get()["metadatas"]
        }
        self.assertEqual(indexed_paths, {(latest_directory / "latest.txt").resolve()})

    async def test_search_mixed_three_modes(self):
        """
        Les 3 modes de search_mixed() (vectorial, lexical, hybrid)
        fonctionnent et sont testés.
        """
        ids = ["c_0", "c_1"]
        docs = [
            "Introduction aux réseaux informatiques et routage IP.",
            "Gestion des bases de données relationnelles SQL.",
        ]
        metadatas = [
            {"source_path": "reseau.txt", "chunk_index": 0},
            {"source_path": "bdd.txt", "chunk_index": 0},
        ]
        embeddings = [[0.1] * 768, [0.9] * 768]

        _seed_index(self.vector_store, ids, docs, metadatas, embeddings)
        _seed_index(self.lexical_store, ids, docs, metadatas)

        fake_query_embedding = [0.1] * 768

        # 1. Mode vectoriel pur
        with patch(
            "recherche_fichiers.service.core.get_embedding",
            new_callable=AsyncMock,
            return_value=fake_query_embedding,
        ):
            vec_res = await core.search_mixed("réseaux", mode="vectorial", k=2)
        self.assertGreaterEqual(len(vec_res), 1)

        # 2. Mode lexical pur
        lex_res = await core.search_mixed("SQL", mode="lexical", k=2)
        self.assertEqual(len(lex_res), 1)
        self.assertIn("SQL", lex_res[0]["content"])

        # 3. Mode hybride
        with patch(
            "recherche_fichiers.service.core.get_embedding",
            new_callable=AsyncMock,
            return_value=fake_query_embedding,
        ):
            hybrid_res = await core.search_mixed("réseaux", mode="hybrid", k=2)
        self.assertGreaterEqual(len(hybrid_res), 1)

    async def test_search_mixed_filters_by_extension_and_start_directory(self):
        selected_directory = Path(self.temp_dir.name) / "selected"
        nested_directory = selected_directory / "nested"
        nested_directory.mkdir(parents=True)
        outside_directory = Path(self.temp_dir.name) / "outside"
        outside_directory.mkdir()

        ids = ["inside_txt", "inside_pdf", "outside_txt"]
        documents = [
            "uniquefilter contenu texte",
            "uniquefilter contenu pdf",
            "uniquefilter autre dossier",
        ]
        metadatas = [
            {
                "source_path": str(nested_directory / "inside.txt"),
                "format": "txt",
                "chunk_index": 0,
            },
            {
                "source_path": str(nested_directory / "inside.pdf"),
                "format": "pdf",
                "chunk_index": 0,
            },
            {
                "source_path": str(outside_directory / "outside.txt"),
                "format": "txt",
                "chunk_index": 0,
            },
        ]
        embeddings = [[0.1] * 768, [0.2] * 768, [0.3] * 768]
        _seed_index(self.vector_store, ids, documents, metadatas, embeddings)
        _seed_index(self.lexical_store, ids, documents, metadatas)

        with patch(
            "recherche_fichiers.service.core.get_embedding",
            new_callable=AsyncMock,
            return_value=[0.1] * 768,
        ):
            results = await core.search_mixed(
                "uniquefilter",
                mode="hybrid",
                k=5,
                extensions={".txt"},
                start_directory=selected_directory,
            )

        self.assertEqual(len(results), 1)
        self.assertEqual(Path(results[0]["source_path"]).name, "inside.txt")

    async def test_search_mixed_without_filters_preserves_results_without_source_path(
        self,
    ):
        _seed_index(
            self.vector_store,
            ids=["no-source"],
            documents=["uniquefilter contenu"],
            embeddings=[[0.1] * 768],
            metadatas=[{"chunk_index": 0}],
        )

        with patch(
            "recherche_fichiers.service.core.get_embedding",
            new_callable=AsyncMock,
            return_value=[0.1] * 768,
        ):
            results = await core.search_mixed(
                "uniquefilter",
                mode="vectorial",
                k=1,
            )

        self.assertEqual(len(results), 1)
        self.assertIsNone(results[0]["source_path"])

    async def test_full_pipeline_ingestion_search_synthesize(self):
        """
        Test d'intégration de bout en bout :
        ingestion d'un dossier -> recherche hybride -> synthèse avec citations locales.
        """
        from recherche_fichiers.config import Settings

        sample_file = Path(self.temp_dir.name) / "cours_algo.txt"
        sample_file.write_text(
            "Le tri rapide (quicksort) a une complexité moyenne en O(n log n).",
            encoding="utf-8",
        )

        # Vérifie aussi la résilience de Settings avec différents formats et la validation stricte d'URL
        custom_settings = Settings(
            ollama_url="http://127.0.0.1:11434/",
            supported_formats=".txt, md",
        )
        self.assertEqual(custom_settings.ollama_url, "http://127.0.0.1:11434")
        self.assertEqual(custom_settings.supported_formats, {".txt", ".md"})
        with self.assertRaises(ValueError):
            Settings(ollama_url="127.0.0.1:11434")

        fake_vec = [0.25] * 768
        with (
            patch(
                "recherche_fichiers.service.core.get_embedding",
                new_callable=AsyncMock,
                return_value=fake_vec,
            ),
            patch(
                "recherche_fichiers.service.core.summarize_documents",
                new_callable=AsyncMock,
                return_value="Le tri rapide s'exécute en O(n log n) selon cours_algo.txt.",
            ) as mock_summarize,
        ):
            indexed = await core.index_directory(self.temp_dir.name)
            self.assertGreaterEqual(indexed, 1)

            results = await core.search_mixed("tri rapide", mode="hybrid", k=3)
            self.assertGreaterEqual(len(results), 1)

            synthesis = await core.synthesize("tri rapide", results)

        self.assertIn("cours_algo.txt", synthesis)
        mock_summarize.assert_awaited_once()

    async def test_index_and_search_nb_xml_xlsx_files(self):
        from openpyxl import Workbook

        from recherche_fichiers.config import Settings

        default_settings = Settings(_env_file=None)
        custom_settings = Settings(
            _env_file=None,
            supported_formats={".txt", ".md"},
        )
        self.assertTrue(
            {".nb", ".xml", ".xlsx"}.issubset(default_settings.supported_formats)
        )
        self.assertEqual(custom_settings.supported_formats, {".txt", ".md"})

        files = {
            "test.nb": "nbtokenunique valentin",
            "test.xml": "<document>xmltokenunique valentin</document>",
            "test.xlsx": "xlsxtokenunique valentin",
        }
        (Path(self.temp_dir.name) / "test.nb").write_text(
            files["test.nb"], encoding="utf-8"
        )
        (Path(self.temp_dir.name) / "test.xml").write_text(
            files["test.xml"], encoding="utf-8"
        )
        workbook = Workbook()
        worksheet = workbook.active
        worksheet.title = "Contenu"
        worksheet.append(["xlsxtokenunique", "valentin"])
        workbook.save(Path(self.temp_dir.name) / "test.xlsx")
        workbook.close()

        fake_embedding = [0.1] * 768
        with patch(
            "recherche_fichiers.service.core.get_embedding",
            new_callable=AsyncMock,
            return_value=fake_embedding,
        ):
            indexed_chunks = await core.index_directory(self.temp_dir.name)

        self.assertEqual(indexed_chunks, 3)
        for token, filename in (
            ("nbtokenunique", "test.nb"),
            ("xmltokenunique", "test.xml"),
            ("xlsxtokenunique", "test.xlsx"),
        ):
            results = await core.search_mixed(token, mode="lexical", k=5)
            self.assertTrue(
                any(
                    Path(result["source_path"]).name == filename
                    and token in result["content"]
                    for result in results
                ),
                f"{filename} was not searchable for {token}",
            )
            with patch(
                "recherche_fichiers.service.core.get_embedding",
                new_callable=AsyncMock,
                return_value=fake_embedding,
            ):
                vector_results = await core.search_mixed(
                    token, mode="vectorial", k=3
                )
            self.assertTrue(
                any(
                    Path(result["source_path"]).name == filename
                    and token in result["content"]
                    for result in vector_results
                ),
                f"{filename} was not available in vector search for {token}",
            )

        self.assertEqual(self.vector_store.collection.count(), 3)

    async def test_rebuild_index_clears_and_reindexes(self):
        """Vérifie que rebuild_index() vide les deux bases avant de réindexer."""
        self.vector_store.replace_document(
            document_id="old",
            ids=["old_0"],
            documents=["Ancien contenu obsolète"],
            embeddings=[[0.5] * 768],
            metadatas=[{"source_path": "old.txt", "chunk_index": 0}],
        )
        self.lexical_store.replace_document(
            document_id="old",
            ids=["old_0"],
            documents=["Ancien contenu obsolète"],
            metadatas=[{"source_path": "old.txt", "chunk_index": 0}],
        )

        fresh_file = Path(self.temp_dir.name) / "nouveau.txt"
        fresh_file.write_text("Nouveau cours sur les graphes.", encoding="utf-8")

        with patch(
            "recherche_fichiers.service.core.get_embedding",
            new_callable=AsyncMock,
            return_value=[0.1] * 768,
        ):
            count = await core.rebuild_index(self.temp_dir.name)

        self.assertEqual(count, 1)
        self.assertEqual(self.vector_store.count(), 1)
        self.assertEqual(self.lexical_store.count(), 1)
        self.assertIn("nouveau.txt", self.lexical_store.source_paths()[0])

    def test_save_env_settings_writes_and_validates_without_corrupting(self):
        """Vérifie que save_env_settings valide, écrit un .env temporaire et rejette les valeurs invalides."""
        from recherche_fichiers.config import Settings, save_env_settings, settings

        snapshot = {f: getattr(settings, f) for f in Settings.model_fields}
        env_file = Path(self.temp_dir.name) / ".env"
        env_file.write_text("# Commentaire conservé\nLLM_MODEL=gemma2:2b\n", encoding="utf-8")
        try:
            updated = save_env_settings(
                {"llm_model": "gemma4:26b", "top_k": 7}, env_path=env_file
            )
            self.assertEqual(updated.llm_model, "gemma4:26b")
            self.assertEqual(updated.top_k, 7)
            content = env_file.read_text(encoding="utf-8")
            self.assertIn("# Commentaire conservé", content)
            self.assertIn("LLM_MODEL=gemma4:26b", content)
            self.assertIn("TOP_K=7", content)

            with self.assertRaises(Exception):
                save_env_settings({"ollama_url": "sans_protocole"}, env_path=env_file)
        finally:
            for k, v in snapshot.items():
                setattr(settings, k, v)

    def test_ensure_default_env_file_creates_local_defaults_without_overwriting(self):
        """Vérifie la création automatique d'un `.env` local par défaut s'il est absent."""
        from recherche_fichiers.config import Settings, ensure_default_env_file

        env_file = Path(self.temp_dir.name) / ".env"
        self.assertFalse(env_file.exists())

        created = ensure_default_env_file(env_file)
        self.assertEqual(created, env_file)
        self.assertTrue(env_file.exists())

        loaded = Settings(_env_file=env_file)
        self.assertEqual(loaded.ollama_url, "http://localhost:11434")
        self.assertEqual(loaded.embedding_model, "embeddinggemma")
        self.assertEqual(loaded.llm_model, "gemma2:2b")

        # Un fichier `.env` déjà existant ne doit pas être écrasé
        env_file.write_text("LLM_MODEL=custom-local\n", encoding="utf-8")
        ensure_default_env_file(env_file)
        self.assertEqual(env_file.read_text(encoding="utf-8"), "LLM_MODEL=custom-local\n")


if __name__ == "__main__":
    unittest.main()
