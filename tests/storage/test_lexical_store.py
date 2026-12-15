import sys
import tempfile
import unittest
from pathlib import Path

# Permet d'importer le package situé dans le dossier src/
# lorsque les tests sont lancés depuis la racine du projet.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

from recherche_fichiers.storage.base import LexicalStore


def _replace_chunks(
    store: LexicalStore,
    ids: list[str],
    documents: list[str],
    metadatas: list[dict] | None = None,
) -> None:
    metadata_values = metadatas or [{} for _ in ids]
    grouped_chunks: dict[str, list[tuple[str, str, dict]]] = {}
    for chunk_id, document, metadata in zip(ids, documents, metadata_values):
        document_id = metadata.get("document_id", chunk_id)
        chunk_metadata = {**metadata, "document_id": document_id}
        grouped_chunks.setdefault(document_id, []).append(
            (chunk_id, document, chunk_metadata)
        )

    for document_id, chunks in grouped_chunks.items():
        store.replace_document(
            document_id=document_id,
            ids=[chunk_id for chunk_id, _, _ in chunks],
            documents=[document for _, document, _ in chunks],
            metadatas=[metadata for _, _, metadata in chunks],
        )


class LexicalStoreTests(unittest.TestCase):
    """
    Tests unitaires de la classe LexicalStore.

    Les tests utilisent une base SQLite en mémoire afin
    de tester réellement SQLite et FTS5 sans créer de fichier.
    """

    def setUp(self) -> None:
        # Création d'une base SQLite temporaire en mémoire.
        self.store = LexicalStore(persist_path=":memory:")

    def tearDown(self) -> None:
        # Ferme la connexion SQLite après chaque test.
        self.store.close()

    def test_initializes_database_and_tables(self) -> None:
        """
        Vérifie que les tables documents et chunks_fts
        sont correctement créées.
        """

        tables = self.store.connection.execute("""
            SELECT name
            FROM sqlite_master
            WHERE name IN ('documents', 'chunks_fts')
            ORDER BY name
            """).fetchall()

        self.assertEqual(
            [row[0] for row in tables],
            ["chunks_fts", "documents"],
        )

    def test_replace_document_stores_chunks(self) -> None:
        """
        Vérifie que les documents sont correctement
        enregistrés dans SQLite.
        """

        _replace_chunks(
            self.store,
            ids=["doc-1", "doc-2"],
            documents=[
                "Les examens ont lieu en juin.",
                "Les absences doivent être justifiées.",
            ],
        )

        rows = self.store.connection.execute(
            "SELECT id, content FROM documents ORDER BY id"
        ).fetchall()

        self.assertEqual(
            rows,
            [
                ("doc-1", "Les examens ont lieu en juin."),
                ("doc-2", "Les absences doivent être justifiées."),
            ],
        )

    def test_replace_document_stores_metadata(self) -> None:
        """
        Vérifie que les métadonnées sont correctement
        enregistrées dans SQLite.
        """

        metadatas = [
            {
                "document_id": "doc-1",
                "source_path": "data/demo/examens.txt",
                "format": "txt",
                "chunk_index": 0,
            }
        ]

        _replace_chunks(
            self.store,
            ids=["doc-1"],
            documents=["Les examens ont lieu en juin."],
            metadatas=metadatas,
        )

        result = self.store.search("examens")

        self.assertEqual(
            result["metadatas"][0][0],
            metadatas[0],
        )

    def test_source_paths_returns_unique_paths(self) -> None:
        _replace_chunks(
            self.store,
            ids=["chunk-1", "chunk-2", "chunk-3"],
            documents=["first", "second", "third"],
            metadatas=[
                {"source_path": "folder/a.txt"},
                {"source_path": "folder/a.txt"},
                {"source_path": "folder/b.txt"},
            ],
        )

        self.assertEqual(
            self.store.source_paths(),
            ["folder/a.txt", "folder/b.txt"],
        )

    def test_replace_document_does_nothing_when_ids_are_empty(self) -> None:
        """
        Vérifie qu'aucun document n'est ajouté lorsque
        la liste des IDs est vide.
        """

        self.store.replace_document(
            document_id="empty",
            ids=[],
            documents=[],
            metadatas=[],
        )

        count = self.store.connection.execute(
            "SELECT COUNT(*) FROM documents"
        ).fetchone()[0]

        self.assertEqual(count, 0)

    def test_replace_document_rejects_different_data_lengths(self) -> None:
        """
        Vérifie que la méthode refuse des listes
        de tailles différentes entre IDs et documents.
        """

        with self.assertRaisesRegex(
            ValueError,
            "ids et documents doivent avoir la même longueur",
        ):
            self.store.replace_document(
                document_id="doc-1",
                ids=["doc-1"],
                documents=[],
                metadatas=[{"document_id": "doc-1"}],
            )

    def test_replace_document_rejects_different_metadata_length(self) -> None:
        """
        Vérifie que le nombre de métadonnées correspond
        au nombre de documents.
        """

        with self.assertRaisesRegex(
            ValueError,
            "metadatas doit avoir la même longueur que ids",
        ):
            self.store.replace_document(
                document_id="doc-1",
                ids=["doc-1", "doc-2"],
                documents=["first", "second"],
                metadatas=[{"document_id": "doc-1"}],
            )

    def test_search_returns_matching_documents(self) -> None:
        """
        Vérifie que la recherche FTS5 retrouve les documents
        contenant le terme recherché.
        """

        _replace_chunks(
            self.store,
            ids=["doc-1", "doc-2"],
            documents=[
                "Les examens ont lieu en juin.",
                "Les absences doivent être justifiées.",
            ],
        )

        result = self.store.search("examens")

        self.assertEqual(
            result["ids"][0],
            ["doc-1"],
        )

        self.assertEqual(
            result["documents"][0],
            ["Les examens ont lieu en juin."],
        )

    def test_search_returns_scores(self) -> None:
        """
        Vérifie que la recherche retourne un score BM25.
        """

        _replace_chunks(
            self.store,
            ids=["doc-1"],
            documents=["Les examens ont lieu en juin."],
        )

        result = self.store.search("examens")

        self.assertEqual(len(result["scores"][0]), 1)
        self.assertIsInstance(result["scores"][0][0], float)

    def test_search_filters_by_format(self) -> None:
        _replace_chunks(
            self.store,
            ids=["doc-txt", "doc-pdf"],
            documents=[
                "Les examens ont lieu en juin.",
                "Les examens sont reportés.",
            ],
            metadatas=[
                {"format": "txt"},
                {"format": "pdf"},
            ],
        )

        result = self.store.search("examens", formats={".txt"})

        self.assertEqual(result["ids"][0], ["doc-txt"])

    def test_replace_document_removes_old_chunks_and_updates_fts(self) -> None:
        _replace_chunks(
            self.store,
            ids=["old-0", "old-1"],
            documents=["ancien contenu", "ancien complément"],
            metadatas=[
                {"document_id": "doc-1", "chunk_index": 0},
                {"document_id": "doc-1", "chunk_index": 1},
            ],
        )

        self.store.replace_document(
            document_id="doc-1",
            ids=["new-0"],
            documents=["contenu révisé"],
            metadatas=[{"document_id": "doc-1", "chunk_index": 0}],
        )

        self.assertEqual(self.store.count(), 1)
        self.assertEqual(self.store.search("ancien")["ids"][0], [])
        self.assertEqual(self.store.search("révisé")["ids"][0], ["new-0"])

    def test_delete_documents_outside_directory_keeps_only_selected_sources(self) -> None:
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            selected_directory = root / "selected"
            _replace_chunks(
                self.store,
                ids=["selected", "other"],
                documents=["contenu sélectionné", "autre dossier"],
                metadatas=[
                    {"source_path": str(selected_directory / "a.txt")},
                    {"source_path": str(root / "other" / "b.txt")},
                ],
            )

            deleted_count = self.store.delete_documents_outside_directory(
                selected_directory
            )

        self.assertEqual(deleted_count, 1)
        self.assertEqual(self.store.count(), 1)
        self.assertEqual(
            self.store.connection.execute("SELECT id FROM documents").fetchone()[0],
            "selected",
        )

    def test_search_rejects_non_positive_result_count(self) -> None:
        """
        Vérifie que le nombre de résultats demandé (k)
        doit être strictement supérieur à 0.
        """

        for count in (0, -1):
            with self.subTest(count=count):
                with self.assertRaisesRegex(
                    ValueError,
                    "k doit être supérieur",
                ):
                    self.store.search(
                        query="examens",
                        k=count,
                    )

    def test_search_handles_punctuation_safely(self) -> None:
        """
        Vérifie que des caractères de ponctuation (?, !, :, quotes)
        ne provoquent pas d'erreur de syntaxe FTS5 et retournent le document.
        """
        _replace_chunks(
            self.store,
            ids=["doc-1"],
            documents=["Les examens ont lieu en juin."],
        )

        # Recherche avec un point d'interrogation ou parenthèses
        result = self.store.search("examens ? (juin)!")
        self.assertEqual(len(result["ids"][0]), 1)
        self.assertEqual(result["ids"][0][0], "doc-1")

    def test_search_with_only_punctuation_returns_empty(self) -> None:
        """
        Vérifie qu'une requête composée uniquement de ponctuation
        retourne des listes vides sans lever d'exception.
        """
        _replace_chunks(
            self.store,
            ids=["doc-1"],
            documents=["Les examens ont lieu en juin."],
        )

        result = self.store.search("??? !!!")
        self.assertEqual(result["ids"][0], [])
        self.assertEqual(result["documents"][0], [])

    def test_close_closes_connection(self) -> None:
        """
        Vérifie que la connexion SQLite peut être fermée.
        """

        self.store.close()

        with self.assertRaisesRegex(
            Exception,
            "closed",
        ):
            self.store.connection.execute("SELECT 1")


if __name__ == "__main__":
    unittest.main()
