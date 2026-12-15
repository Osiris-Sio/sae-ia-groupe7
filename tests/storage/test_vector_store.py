import sys
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

# Permet d'importer le package situé dans le dossier src/
# lorsque les tests sont lancés depuis la racine du projet.
sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "src"))

try:
    from recherche_fichiers.config import settings
except ImportError:
    settings = None  # type: ignore[assignment]

from recherche_fichiers.storage.base import VectorStore


class VectorStoreTests(unittest.TestCase):
    """
    Tests unitaires de la classe VectorStore.

    Les tests utilisent des mocks afin de tester VectorStore
    sans réellement utiliser ChromaDB.
    """

    def setUp(self) -> None:
        # Création d'un faux objet collection ChromaDB.
        # Il permet de vérifier les appels effectués par VectorStore.
        self.collection = Mock()

        # Création d'un faux client ChromaDB.
        self.client = Mock()

        # Lorsque get_or_create_collection() est appelé,
        # il retournera notre fausse collection.
        self.client.get_or_create_collection.return_value = self.collection
        self.collection.get.return_value = {"ids": []}

        # Remplacement temporaire de chromadb.PersistentClient
        # par notre faux client.
        self.client_factory = patch(
            "recherche_fichiers.storage.base.chromadb.PersistentClient",
            return_value=self.client,
        )

        # Activation du mock.
        self.persistent_client = self.client_factory.start()

        # Restauration automatique du vrai PersistentClient
        # à la fin de chaque test.
        self.addCleanup(self.client_factory.stop)

        # Création du VectorStore qui utilisera notre faux client.
        self.store = VectorStore()

    def test_initializes_persistent_client_and_collection(self) -> None:
        """
        Vérifie que VectorStore initialise correctement
        le client ChromaDB et la collection par défaut.
        """
        expected_path = (
            settings.chroma_persist_path
            if settings is not None and settings.chroma_persist_path
            else "data/chroma"
        )
        expected_collection = (
            settings.chroma_collection_name
            if settings is not None and settings.chroma_collection_name
            else "documents"
        )

        # Vérifie que PersistentClient est appelé avec
        # le chemin de stockage configuré par défaut.
        self.persistent_client.assert_called_once_with(path=expected_path)

        # Vérifie que la collection par défaut est créée ou récupérée.
        self.client.get_or_create_collection.assert_called_once_with(
            name=expected_collection
        )

        # Vérifie que VectorStore utilise bien la collection créée.
        self.assertIs(self.store.collection, self.collection)

    def test_initializes_with_custom_path_and_collection(self) -> None:
        """
        Vérifie qu'il est possible de personnaliser
        le chemin de stockage et le nom de la collection.
        """

        VectorStore(persist_path="custom/path", collection_name="custom")

        # Vérifie que le chemin personnalisé est utilisé.
        self.persistent_client.assert_called_with(path="custom/path")

        # Vérifie que le nom de collection personnalisé est utilisé.
        self.client.get_or_create_collection.assert_called_with(name="custom")

    def test_replace_document_passes_data_and_metadata_to_collection(self) -> None:
        """
        Vérifie que replace_document() transmet correctement
        les IDs, documents, embeddings et métadonnées
        à la collection ChromaDB.
        """

        ids = ["doc-1", "doc-2"]
        documents = ["first", "second"]
        embeddings = [[0.1, 0.2], [0.3, 0.4]]
        metadatas = [{"source": "a"}, {"source": "b"}]

        # Appel de la méthode à tester.
        self.store.replace_document(
            document_id="doc",
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )

        # Vérifie que collection.upsert() reçoit exactement
        # les données fournies.
        self.collection.upsert.assert_called_once_with(
            ids=ids,
            documents=documents,
            embeddings=embeddings,
            metadatas=metadatas,
        )

    def test_replace_document_does_nothing_when_ids_are_empty(self) -> None:
        """
        Vérifie qu'aucun document n'est ajouté lorsque
        la liste des IDs est vide.
        """

        self.store.replace_document(
            document_id="doc",
            ids=[],
            documents=["unused"],
            embeddings=[],
            metadatas=[],
        )

        self.collection.get.assert_not_called()
        self.collection.upsert.assert_not_called()

    def test_replace_document_rejects_different_data_lengths(self) -> None:
        """
        Vérifie que la méthode refuse des listes
        de tailles différentes entre IDs, documents et embeddings.
        """

        with self.assertRaisesRegex(ValueError, "ids, documents et embeddings"):
            self.store.replace_document(
                document_id="doc-1",
                ids=["doc-1"],
                documents=[],
                embeddings=[[0.1]],
                metadatas=[{"document_id": "doc-1"}],
            )

        self.collection.upsert.assert_not_called()

    def test_replace_document_rejects_different_metadata_length(self) -> None:
        """
        Vérifie que le nombre de métadonnées correspond
        au nombre de documents.
        """

        with self.assertRaisesRegex(ValueError, "metadatas"):
            self.store.replace_document(
                document_id="doc-1",
                ids=["doc-1", "doc-2"],
                documents=["first", "second"],
                embeddings=[[0.1], [0.2]],
                metadatas=[{"document_id": "doc-1"}],
            )

        self.collection.upsert.assert_not_called()

    def test_search_uses_query_embedding_and_returns_collection_result(self) -> None:
        """
        Vérifie que search() utilise correctement l'embedding
        de la requête et retourne le résultat de ChromaDB.
        """

        # Résultat simulé que ChromaDB doit retourner.
        expected = {"documents": [["result"]]}

        self.collection.query.return_value = expected

        # Recherche avec un embedding.
        result = self.store.search(query_embedding=[0.1, 0.2], k=3)

        # Vérifie que le résultat de ChromaDB est bien retourné.
        self.assertIs(result, expected)

        # Vérifie que query() est appelé avec le bon embedding
        # et le nombre de résultats demandé.
        self.collection.query.assert_called_once_with(
            query_embeddings=[[0.1, 0.2]],
            n_results=3,
        )

    def test_search_accepts_embedding_alias(self) -> None:
        """
        Vérifie que le paramètre embedding peut également
        être utilisé pour effectuer une recherche.
        """

        self.store.search(embedding=[0.4, 0.5])

        # Vérifie que l'embedding est bien transmis à ChromaDB.
        # k vaut settings.top_k par défaut.
        expected_k = settings.top_k if settings is not None else 5
        self.collection.query.assert_called_once_with(
            query_embeddings=[[0.4, 0.5]],
            n_results=expected_k,
        )

    def test_search_passes_metadata_filter_to_collection(self) -> None:
        where = {"format": {"$in": ["txt"]}}

        self.store.search(query_embedding=[0.1], k=2, where=where)

        self.collection.query.assert_called_once_with(
            query_embeddings=[[0.1]],
            n_results=2,
            where=where,
        )

    def test_replace_document_upserts_current_chunks_and_deletes_stale_ones(self) -> None:
        self.collection.get.return_value = {"ids": ["doc-0", "doc-1"]}

        self.store.replace_document(
            document_id="doc",
            ids=["doc-0"],
            documents=["updated text"],
            embeddings=[[0.1]],
            metadatas=[{"document_id": "doc", "chunk_index": 0}],
        )

        self.collection.upsert.assert_called_once_with(
            ids=["doc-0"],
            documents=["updated text"],
            embeddings=[[0.1]],
            metadatas=[{"document_id": "doc", "chunk_index": 0}],
        )
        self.collection.delete.assert_called_once_with(ids=["doc-1"])

    def test_delete_documents_outside_directory_removes_other_sources(self) -> None:
        self.collection.get.return_value = {
            "ids": ["selected", "other", "no-source"],
            "metadatas": [
                {"source_path": "C:/documents/selected/a.txt"},
                {"source_path": "C:/documents/other/b.txt"},
                None,
            ],
        }

        deleted_count = self.store.delete_documents_outside_directory(
            "C:/documents/selected"
        )

        self.assertEqual(deleted_count, 2)
        self.collection.delete.assert_called_once_with(ids=["other", "no-source"])

    def test_search_prefers_query_embedding_when_both_are_provided(self) -> None:
        """
        Vérifie que query_embedding est prioritaire
        lorsque query_embedding et embedding sont fournis.
        """

        self.store.search(query_embedding=[0.1], embedding=[0.9])

        # L'embedding [0.1] doit être utilisé,
        # et non [0.9].
        expected_k = settings.top_k if settings is not None else 5
        self.collection.query.assert_called_once_with(
            query_embeddings=[[0.1]],
            n_results=expected_k,
        )

    def test_search_requires_an_embedding(self) -> None:
        """
        Vérifie qu'une erreur est générée lorsqu'aucun
        embedding n'est fourni pour effectuer une recherche.
        """

        with self.assertRaisesRegex(ValueError, "embedding doit être fourni"):
            self.store.search()

        # Aucune requête ne doit être envoyée à ChromaDB.
        self.collection.query.assert_not_called()

    def test_search_rejects_non_positive_result_count(self) -> None:
        """
        Vérifie que le nombre de résultats demandé (k)
        doit être strictement supérieur à 0.
        """

        # Teste plusieurs valeurs invalides.
        for count in (0, -1):

            # subTest permet d'identifier quelle valeur
            # a provoqué un éventuel échec.
            with self.subTest(count=count):

                with self.assertRaisesRegex(ValueError, "k doit être supérieur"):
                    self.store.search(query_embedding=[0.1], k=count)

        # Aucune recherche ne doit être effectuée
        # avec un nombre de résultats invalide.
        self.collection.query.assert_not_called()


# Lancement des tests
if __name__ == "__main__":
    unittest.main()