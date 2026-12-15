import asyncio
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

# Permet d'importer le package situé dans le dossier src/
# lorsque les tests sont lancés depuis la racine du projet.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from recherche_fichiers import ui_gradio
from recherche_fichiers import responsive_css
from recherche_fichiers.ollama_client import OllamaConnectionError


class GradioSearchTests(unittest.IsolatedAsyncioTestCase):
    """
    Tests unitaires de la recherche dans l'interface Gradio.

    Les appels au moteur de recherche et au LLM sont simulés afin de tester
    le comportement de l'interface sans effectuer de vraies recherches.
    """

    @patch("recherche_fichiers.ui_gradio.synthesize", new_callable=AsyncMock)
    async def test_rechercher_displays_only_selected_modes(self, mock_synthesize):
        """
        Vérifie que seuls les modes sélectionnés sont exécutés
        et affichés, et que le contenu est correctement échappé en HTML.
        """
        mock_synthesize.return_value = "Description LLM générée"

        # Simule une recherche et retourne un résultat fictif.
        async def search_side_effect(query, mode, k):
            return [
                {
                    "source_path": "a.txt",
                    "chunk_index": 0,
                    "score": 0.8,
                    "content": "Résultat <important>",
                }
            ]

        # Remplace le moteur de recherche par un mock asynchrone.
        with patch.object(
            ui_gradio,
            "search_mixed",
            new_callable=AsyncMock,
            side_effect=search_side_effect,
        ) as search:

            # Lance une recherche avec les modes lexical et vectoriel (descriptions LLM activées).
            result = await ui_gradio.rechercher(
                "ma recherche",
                ["Lexical (Mots-clés)", "Vectoriel (Sémantique)"],
                True,
            )

        # Vérifie que le moteur a été appelé deux fois.
        self.assertEqual(len(search.await_args_list), 2)

        # Vérifie que les bons modes ont été transmis au moteur.
        self.assertEqual(
            {call.kwargs["mode"] for call in search.await_args_list},
            {"lexical", "vectorial"},
        )

        # Vérifie que seuls les modes sélectionnés sont affichés.
        self.assertIn("Lexical (Mots-clés)", result)
        self.assertIn("Vectoriel (Sémantique)", result)
        self.assertNotIn("Hybride (recommandé)", result)

        # Vérifie que les caractères spéciaux du contenu sont échappés.
        self.assertIn("Résultat &lt;important&gt;", result)

        # Vérifie que la description LLM est bien présente.
        self.assertIn("Description LLM :", result)
        self.assertIn("Description LLM générée", result)

        # Vérifie que le contenu de l'extrait apparaît avant la description LLM.
        content_pos = result.find("Résultat &lt;important&gt;")
        desc_pos = result.find("Description LLM :")
        self.assertTrue(content_pos < desc_pos)
        self.assertIn('class="results-table"', result)
        self.assertIn('data-label="Source"', result)
        self.assertIn('data-label="Score brut"', result)
        self.assertIn('data-label="Contenu &amp; Description LLM"', result)

    async def test_rechercher_requires_at_least_one_mode(self):
        """
        Vérifie qu'un message est affiché lorsqu'aucun mode
        de recherche n'est sélectionné.
        """

        # Simule le moteur pour vérifier qu'il n'est pas appelé.
        with patch.object(ui_gradio, "search_mixed", new_callable=AsyncMock) as search:
            result = await ui_gradio.rechercher("ma recherche", [], True)

        # Vérifie le message affiché à l'utilisateur.
        self.assertIn("Sélectionnez au moins un mode", result)

        # Vérifie qu'aucune recherche n'a été lancée.
        search.assert_not_awaited()

    async def test_rechercher_requires_a_query(self):
        """
        Vérifie qu'une requête vide ou composée uniquement d'espaces
        est refusée avant l'appel au moteur de recherche.
        """

        # Simule le moteur pour vérifier qu'il n'est pas appelé.
        with patch.object(ui_gradio, "search_mixed", new_callable=AsyncMock) as search:
            result = await ui_gradio.rechercher(" ", ["Lexical (Mots-clés)"], True)

        # Vérifie le message demandant de saisir une recherche.
        self.assertIn("Entrez une recherche", result)

        # Vérifie qu'aucune recherche n'a été lancée.
        search.assert_not_awaited()

    async def test_rechercher_shows_warning_when_ollama_is_unavailable(self):
        with patch.object(
            ui_gradio,
            "search_mixed",
            new_callable=AsyncMock,
            side_effect=OllamaConnectionError("connection refused"),
        ):
            with patch.object(ui_gradio.gr, "Warning") as warning:
                result = await ui_gradio.rechercher(
                    "ma recherche", ["Vectoriel (Sémantique)"], False
                )

        self.assertIn("Le serveur Ollama ne répond pas", result)
        warning.assert_called_once()
        self.assertIn("Le serveur Ollama ne répond pas", warning.call_args.args[0])

    @patch("recherche_fichiers.ui_gradio.synthesize", new_callable=AsyncMock)
    async def test_rechercher_warns_when_context_window_is_exceeded(
        self, mock_synthesize
    ):
        mock_synthesize.return_value = (
            "Erreur lors de la génération de la synthèse : context length exceeded"
        )
        results = [
            {
                "source_path": "a.txt",
                "chunk_index": 0,
                "score": 0.8,
                "content": "Contenu",
            }
        ]
        with patch.object(
            ui_gradio, "search_mixed", new_callable=AsyncMock, return_value=results
        ):
            with patch.object(ui_gradio.gr, "Warning") as warning:
                result = await ui_gradio.rechercher(
                    "ma recherche", ["Lexical (Mots-clés)"], True
                )

        self.assertIn("dépasse la fenêtre de contexte", result)
        warning.assert_called_once()
        self.assertIn("dépasse la fenêtre de contexte", warning.call_args.args[0])

    async def test_rechercher_ui_disables_and_reenables_search_button(self):
        with patch.object(ui_gradio, "rechercher", new_callable=AsyncMock) as search:
            search.return_value = "<p>Résultats</p>"
            with patch.object(ui_gradio.gr, "update") as update:
                updates = [
                    item
                    async for item in ui_gradio.rechercher_ui(
                        "ma recherche", ["Lexical (Mots-clés)"], False
                    )
                ]

        self.assertEqual(len(updates), 2)
        self.assertEqual(updates[0][0], "<p>Recherche en cours : 0 s</p>")
        self.assertEqual(updates[-1][0], "<p>Résultats</p>")
        self.assertEqual(
            update.call_args_list,
            [
                unittest.mock.call(interactive=False),
                unittest.mock.call(visible=True),
                unittest.mock.call(interactive=True),
                unittest.mock.call(visible=False),
            ],
        )
        search.assert_awaited_once()
        self.assertIn("execution_start_time", search.await_args.kwargs)

    def test_cancel_search_resets_buttons_and_displays_status(self):
        """Vérifie que cancel_search() réactive Rechercher et masque Annuler."""
        status, search_btn, cancel_btn = ui_gradio.cancel_search()
        self.assertIn("Recherche annulée", status)
        self.assertTrue(search_btn["interactive"])
        self.assertFalse(cancel_btn["visible"])

    def test_format_results_html_includes_only_selected_panel(self):
        """
        Vérifie que le HTML contient uniquement le panneau sélectionné,
        gère le formatage Markdown riche (titres, listes, liens, gras)
        et affiche un message lorsque le panneau ne contient aucun résultat.
        """

        # Vérifie le rendu Markdown de base (titres, listes, liens, gras)
        md_sample = (
            "## Titre du document\n\n"
            "1. Premier point\n"
            "* Puce importante\n"
            "[Lien externe](https://example.com)\n"
            "**texte en gras**"
        )
        rendered = ui_gradio.render_simple_markdown(md_sample)
        self.assertTrue(
            "<h3" in rendered or "<h2" in rendered or "Titre du document" in rendered
        )
        self.assertIn("Lien externe", rendered)
        self.assertIn('<a href="https://example.com">Lien externe</a>', rendered)
        self.assertIn("<strong>texte en gras</strong>", rendered)

        # Génère le HTML avec le mode hybride sélectionné
        # et des listes de résultats vides.
        result = ui_gradio.format_results_html(
            ["Hybride (recommandé)"],
            {
                "Hybride (recommandé)": [],
                "Lexical (Mots-clés)": [],
            },
            {},
            query="",
            enable_llm_desc=True,
        )

        # Vérifie que seul le panneau sélectionné est affiché.
        self.assertIn("Hybride (recommandé)", result)
        self.assertNotIn("Lexical (Mots-clés)", result)

        # Vérifie le message affiché en l'absence de résultats.
        self.assertIn("Aucun résultat trouvé", result)

        # Vérifie que les panneaux sont disposés verticalement.
        self.assertIn("flex-direction:column", result)

    def test_highlight_passage_safe_against_html_keywords(self):
        """Vérifie que le surlignage de mots clés sensibles (style, color) ne corrompt pas le HTML."""
        content = "Le style du code et la color sont importants."
        res = ui_gradio.highlight_passage(content, "style color")
        self.assertIn(
            '<mark style="background-color: #f0c988; padding: 2px 4px; border-radius: 4px; color: black">style</mark>',
            res,
        )
        self.assertIn(
            '<mark style="background-color: #f0c988; padding: 2px 4px; border-radius: 4px; color: black">color</mark>',
            res,
        )
        self.assertNotIn("style=<mark", res)

    @patch("recherche_fichiers.ui_gradio.synthesize", new_callable=AsyncMock)
    async def test_rechercher_includes_metrics_and_global_synthesis(
        self, mock_synthesize
    ):
        """Vérifie que le temps d'exécution et la synthèse globale RAG sont affichés sans emoji et avec déduplication."""
        mock_synthesize.return_value = "Synthèse globale complète"

        # Simule deux modes qui retournent le même chunk identique (déduplication)
        duplicate_chunk = [
            {
                "source_path": "cours.pdf",
                "chunk_index": 1,
                "score": 0.95,
                "content": "Contenu du cours",
            }
        ]

        with patch.object(
            ui_gradio,
            "search_mixed",
            new_callable=AsyncMock,
            return_value=duplicate_chunk,
        ):
            result = await ui_gradio.rechercher(
                "cours",
                ["Hybride (recommandé)", "Vectoriel (Sémantique)"],
                True,
            )

        # Vérifie métriques et synthèse globale
        self.assertIn("Temps d'exécution :", result)
        self.assertIn("Synthèse globale des documents (RAG)", result)
        self.assertIn("Synthèse globale complète", result)

        # Vérifie l'absence absolue d'emojis dans le HTML retourné
        self.assertNotIn("⏱", result)
        self.assertNotIn("🤖", result)
        self.assertNotIn("🔍", result)

        # Vérifie la déduplication : 1 appel description unitaire + 1 appel synthèse globale = 2 appels
        # (sans déduplication, il y aurait eu 2 appels unitaires + 1 synthèse = 3 appels)
        self.assertEqual(len(mock_synthesize.await_args_list), 2)

    def test_format_results_html_includes_tokens_per_second_and_raw_score_header(self):
        """Vérifie que le débit de tokens/s et l'en-tête de score brut sont bien affichés."""
        result = ui_gradio.format_results_html(
            selected_modes=["Hybride (recommandé)"],
            results_by_label={
                "Hybride (recommandé)": [
                    {
                        "source_path": "a.txt",
                        "chunk_index": 0,
                        "score": 0.85,
                        "content": "texte",
                    }
                ]
            },
            descriptions_by_label={},
            query="test",
            enable_llm_desc=False,
            execution_time_ms=120.5,
            tokens_per_second=45.2,
        )

        self.assertIn("Temps d'exécution :", result)
        self.assertIn("0.12 s", result)
        self.assertIn("Tokens générés/seconde :", result)
        self.assertIn("45.2 tokens/s", result)
        self.assertIn("Score brut", result)
        self.assertIn("color:var(--body-text-color)", result)

    async def test_rechercher_passes_selected_filters_to_search(self):
        selected_directory = Path.cwd()
        with patch.object(
            ui_gradio, "search_mixed", new_callable=AsyncMock, return_value=[]
        ) as search:
            await ui_gradio.rechercher(
                "recherche",
                ["Lexical (Mots-clés)"],
                False,
                selected_extensions=[".txt"],
                start_directory=str(selected_directory),
            )

        search.assert_awaited_once_with(
            query="recherche",
            mode="lexical",
            k=ui_gradio._default_top_k(),
            extensions=[".txt"],
            start_directory=str(selected_directory.resolve()),
        )

    async def test_rechercher_rejects_invalid_start_directory(self):
        with patch.object(
            ui_gradio, "search_mixed", new_callable=AsyncMock
        ) as search:
            with patch.object(ui_gradio.gr, "Warning") as warning:
                result = await ui_gradio.rechercher(
                    "recherche",
                    ["Lexical (Mots-clés)"],
                    False,
                    start_directory=str(Path.cwd() / "dossier-inexistant"),
                )

        self.assertIn("dossier de départ valide", result)
        warning.assert_called_once()
        search.assert_not_awaited()

    def test_create_interface_selects_all_extensions_by_default(self):
        with patch.object(ui_gradio, "_database_available", return_value=True):
            interface = ui_gradio.create_interface()

        extension_components = [
            component
            for component in interface.config["components"]
            if component.get("props", {}).get("label") == "Extensions"
        ]
        self.assertEqual(len(extension_components), 1)
        self.assertEqual(
            extension_components[0]["props"]["value"],
            sorted(ui_gradio.SUPPORTED_FORMATS),
        )

    def test_create_interface_connects_cancel_to_both_indexing_events(self):
        with patch.object(ui_gradio, "_database_available", return_value=True):
            interface = ui_gradio.create_interface()

        cancel_events = [
            dependency
            for dependency in interface.config["dependencies"]
            if dependency.get("cancels")
        ]
        modal = next(
            component
            for component in interface.config["components"]
            if component.get("props", {}).get("elem_id") == "indexing-modal"
        )

        self.assertEqual(len(cancel_events), 2)
        cancel_counts = sorted(len(dep["cancels"]) for dep in cancel_events)
        self.assertEqual(cancel_counts, [1, 3])
        self.assertFalse(modal["props"]["visible"])

    async def test_initial_indexing_displays_selected_directory(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            selected_directory = Path(temp_dir).resolve()
            data_directory = Path(temp_dir) / "data"
            chroma_directory = data_directory / "chroma"
            with (
                patch.object(
                    ui_gradio.asyncio,
                    "to_thread",
                    new_callable=AsyncMock,
                    return_value=(str(selected_directory), True),
                ),
                patch.object(
                    ui_gradio, "_data_directory", return_value=data_directory
                ),
                patch.object(
                    ui_gradio,
                    "_chroma_persist_directory",
                    return_value=chroma_directory,
                ),
                patch.object(
                    ui_gradio,
                    "index_directory_exclusive",
                    new_callable=AsyncMock,
                    return_value=2,
                ),
            ):
                results = [
                    result
                    async for result in ui_gradio.choose_initial_directory()
                ]

            self.assertEqual(len(results), 2)
            self.assertTrue(results[0][5]["visible"])
            self.assertEqual(results[0][6], "Indexation en cours : 0 s")
            self.assertFalse(results[1][5]["visible"])
            self.assertIn("Temps d'indexation :", results[1][6])
            self.assertEqual(results[1][3], str(selected_directory))
            self.assertEqual(results[1][4], str(selected_directory))

    async def test_initial_indexing_shows_error_when_no_files_are_indexed(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            selected_directory = Path(temp_dir).resolve()
            with (
                patch.object(
                    ui_gradio.asyncio,
                    "to_thread",
                    new_callable=AsyncMock,
                    return_value=(str(selected_directory), True),
                ),
                patch.object(
                    ui_gradio,
                    "index_directory_exclusive",
                    new_callable=AsyncMock,
                    return_value=0,
                ),
            ):
                results = [
                    result
                    async for result in ui_gradio.choose_initial_directory()
                ]

        self.assertEqual(len(results), 2)
        self.assertTrue(results[-1][5]["visible"])
        self.assertIn("extension prise en charge", results[-1][7])
        self.assertFalse(results[-1][8]["visible"])

    async def test_search_directory_shows_modal_while_indexing(self):
        selected_directory = "C:\\documents"
        with (
            patch.object(
                ui_gradio.asyncio,
                "to_thread",
                new_callable=AsyncMock,
                return_value=(selected_directory, True),
            ),
            patch.object(
                ui_gradio,
                "select_search_directory",
                new_callable=AsyncMock,
                return_value=(selected_directory, selected_directory),
            ),
        ):
            results = [
                result async for result in ui_gradio.choose_search_directory()
            ]

        self.assertEqual(len(results), 2)
        self.assertTrue(results[0][2]["visible"])
        self.assertEqual(results[0][3], "Indexation en cours : 0 s")
        self.assertFalse(results[1][2]["visible"])
        self.assertIn("Temps d'indexation :", results[1][3])
        self.assertEqual(results[1][:2], (selected_directory, selected_directory))

    async def test_search_directory_displays_errors_inside_modal(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            selected_directory = str(Path(temp_dir).resolve())
            failure_cases = (
                (None, 0),
                (RuntimeError("Stockage indisponible."), None),
            )
            for indexing_error, indexed_chunks in failure_cases:
                with self.subTest(error=indexing_error or "aucun fichier indexé"):
                    with (
                        patch.object(
                            ui_gradio.asyncio,
                            "to_thread",
                            new_callable=AsyncMock,
                            return_value=(selected_directory, True),
                        ),
                        patch.object(
                            ui_gradio,
                            "index_directory_exclusive",
                            new_callable=AsyncMock,
                            side_effect=indexing_error,
                            return_value=indexed_chunks,
                        ),
                    ):
                        results = [
                            result
                            async for result in ui_gradio.choose_search_directory()
                        ]

                    self.assertTrue(results[-1][2]["visible"])
                    self.assertIn("Indexation impossible", results[-1][4])
                    self.assertIn(
                        "extension prise en charge"
                        if indexing_error is None
                        else "Stockage indisponible",
                        results[-1][4],
                    )
                    self.assertFalse(results[-1][5]["visible"])

    async def test_search_directory_updates_elapsed_time(self):
        selected_directory = "C:\\documents"
        finish_indexing = asyncio.Event()
        original_wait = asyncio.wait

        async def hold_indexing(*args):
            await finish_indexing.wait()
            return selected_directory, selected_directory

        async def poll_without_delay(tasks, timeout=None):
            if finish_indexing.is_set():
                return await original_wait(tasks, timeout=timeout)
            return set(), set(tasks)

        with (
            patch.object(
                ui_gradio.asyncio,
                "to_thread",
                new_callable=AsyncMock,
                return_value=(selected_directory, True),
            ),
            patch.object(
                ui_gradio,
                "select_search_directory",
                new_callable=AsyncMock,
                side_effect=hold_indexing,
            ),
            patch.object(
                ui_gradio.asyncio,
                "wait",
                side_effect=poll_without_delay,
            ),
        ):
            callback = ui_gradio.choose_search_directory()
            await anext(callback)
            progress_update = await anext(callback)
            self.assertTrue(progress_update[3].startswith("Indexation en cours : "))

            finish_indexing.set()
            final_update = await anext(callback)

        self.assertIn("Temps d'indexation :", final_update[3])

    async def test_cancelling_search_directory_stops_indexing_callback(self):
        selected_directory = "C:\\documents"
        indexing_started = asyncio.Event()
        indexing_cancelled = asyncio.Event()

        async def wait_for_cancellation(*args):
            indexing_started.set()
            try:
                await asyncio.Event().wait()
            finally:
                indexing_cancelled.set()

        with (
            patch.object(
                ui_gradio.asyncio,
                "to_thread",
                new_callable=AsyncMock,
                return_value=(selected_directory, True),
            ),
            patch.object(
                ui_gradio,
                "select_search_directory",
                new_callable=AsyncMock,
                side_effect=wait_for_cancellation,
            ),
        ):
            callback = ui_gradio.choose_search_directory()
            modal_update = await anext(callback)
            self.assertTrue(modal_update[2]["visible"])

            pending_result = asyncio.create_task(anext(callback))
            await indexing_started.wait()
            pending_result.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await pending_result

        self.assertTrue(indexing_cancelled.is_set())

    def test_cancel_indexing_hides_modal_and_reports_cancellation(self):
        status, modal_update = ui_gradio.cancel_indexing()

        self.assertEqual(status, "Indexation annulée.")
        self.assertFalse(modal_update["visible"])

    async def test_selected_directory_is_persisted_and_restored(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_directory = Path(temp_dir)
            chroma_directory = data_directory / "chroma"
            selected_directory = data_directory / "documents"
            selected_directory.mkdir()
            expected_path = str(selected_directory.resolve())

            with (
                patch.object(
                    ui_gradio,
                    "index_directory_exclusive",
                    new_callable=AsyncMock,
                    return_value=1,
                ),
                patch.object(
                    ui_gradio, "_data_directory", return_value=data_directory
                ),
                patch.object(
                    ui_gradio,
                    "_chroma_persist_directory",
                    return_value=chroma_directory,
                ),
            ):
                result = await ui_gradio.index_selected_folder(
                    str(selected_directory)
                )
                restored_path = ui_gradio._load_selected_directory()

            self.assertEqual(result[3], expected_path)
            self.assertEqual(result[4], expected_path)
            self.assertEqual(restored_path, expected_path)

    def test_create_interface_recovers_directory_from_existing_index(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            data_directory = Path(temp_dir) / "data"
            chroma_directory = data_directory / "chroma"
            selected_directory = Path(temp_dir) / "documents"
            data_directory.mkdir()
            selected_directory.mkdir()
            expected_path = str(selected_directory.resolve())

            with (
                patch.object(
                    ui_gradio, "_data_directory", return_value=data_directory
                ),
                patch.object(
                    ui_gradio,
                    "_chroma_persist_directory",
                    return_value=chroma_directory,
                ),
                patch.object(
                    ui_gradio, "_database_available", return_value=True
                ),
                patch.object(
                    ui_gradio,
                    "get_indexed_directory",
                    return_value=selected_directory,
                ),
            ):
                interface = ui_gradio.create_interface()

            directory_component = next(
                component
                for component in interface.config["components"]
                if component.get("props", {}).get("label") == "Dossier de départ"
            )
            self.assertEqual(directory_component["props"]["value"], expected_path)
            self.assertEqual(
                (chroma_directory / ".selected_directory").read_text(
                    encoding="utf-8"
                ),
                expected_path,
            )


    def test_create_interface_configures_responsive_layout(self):
        """Vérifie que l'interface et RESPONSIVE_CSS définissent la mise en page adaptative attendue."""
        interface = ui_gradio.create_interface()
        css = responsive_css.RESPONSIVE_CSS
        component_classes = {
            class_name
            for component in interface.config["components"]
            for class_name in (component.get("props", {}).get("elem_classes") or [])
        }

        # Classes posées sur les conteneurs Gradio dans create_interface()
        for expected_class in (
            "search-layout",
            "search-query",
            "search-options",
            "results-output",
        ):
            self.assertIn(expected_class, component_classes)

        # Règles et points de rupture définis dans RESPONSIVE_CSS
        for expected_rule in (
            ".search-layout",
            ".search-layout > .search-query",
            ".search-layout > .search-options",
            ".results-output",
            ".results-output .results-table",
            "@media (max-width: 768px)",
            "@media (max-width: 640px)",
            ".results-output .results-scroll",
        ):
            self.assertIn(expected_rule, css)

    @patch("recherche_fichiers.ui_gradio.synthesize", new_callable=AsyncMock)
    async def test_rechercher_displays_tokens_per_second_when_available(
        self, mock_synthesize
    ):
        """Vérifie que la métrique de débit LLM est bien propagée par rechercher()."""
        mock_synthesize.return_value = "Synthèse"
        mock_results = [
            {
                "source_path": "doc.txt",
                "chunk_index": 0,
                "score": 0.9,
                "content": "hello",
            }
        ]

        with patch.object(
            ui_gradio, "search_mixed", new_callable=AsyncMock, return_value=mock_results
        ):
            with patch.object(
                ui_gradio, "get_session_tokens_per_second", return_value=55.8
            ):
                result = await ui_gradio.rechercher(
                    "hello", ["Hybride (recommandé)"], True
                )

        self.assertIn("Temps d'exécution :", result)
        self.assertIn("Tokens générés/seconde :", result)
        self.assertIn("55.8 tokens/s", result)

    @patch("recherche_fichiers.ui_gradio.gr.Warning")
    async def test_rechercher_handles_dimension_mismatch_cleanly(self, mock_warning):
        """Vérifie qu'une erreur de dimension ChromaDB affiche un avertissement clair sans crash."""
        with patch.object(
            ui_gradio,
            "search_mixed",
            new_callable=AsyncMock,
            side_effect=ValueError("Embedding dimension 1024 does not match 768"),
        ):
            result = await ui_gradio.rechercher("test", ["Vectoriel (Sémantique)"], False)

        mock_warning.assert_called_once()
        self.assertIn("Incompatibilité de dimension vectorielle", result)
        self.assertIn("data/chroma", result)

    @patch("recherche_fichiers.ui_gradio.gr.Info")
    @patch("recherche_fichiers.ui_gradio.gr.Warning")
    def test_save_settings_ui_updates_and_rejects_invalid(self, mock_warning, mock_info):
        """Vérifie save_settings_ui() en cas de succès et de paramètres invalides."""
        with patch.object(
            ui_gradio, "save_env_settings", return_value=ui_gradio.settings
        ) as mock_save:
            note, banner, ext_update = ui_gradio.save_settings_ui(
                "http://localhost:11434",
                "",
                "",
                ui_gradio.settings.embedding_model,
                ui_gradio.settings.embedding_dim,
                ui_gradio.settings.llm_model,
                5,
                500,
                50,
                300.0,
                ".txt, .md",
            )
        mock_save.assert_called_once()
        mock_info.assert_called_once()
        self.assertIn("Paramètres enregistrés", note)
        self.assertIn(ui_gradio.settings.llm_model, banner)
        self.assertIn("choices", ext_update)

        with patch.object(
            ui_gradio,
            "save_env_settings",
            side_effect=ValueError("URL invalide"),
        ):
            err_note, _, _ = ui_gradio.save_settings_ui(
                "bad-url", "", "", "embeddinggemma", 768, "gemma2:2b", 5, 500, 50, 300.0, ".txt"
            )
        mock_warning.assert_called_once()
        self.assertIn("Erreur", err_note)

    @patch("recherche_fichiers.ui_gradio.gr.Info")
    async def test_rebuild_database_ui_success(self, mock_info):
        """Vérifie que rebuild_database_ui() appelle rebuild_index et met à jour l'état."""
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(
                    ui_gradio, "rebuild_index", new_callable=AsyncMock, return_value=4
                ) as mock_rebuild,
                patch.object(
                    ui_gradio, "_save_selected_directory", return_value=temp_dir
                ),
            ):
                updates = [u async for u in ui_gradio.rebuild_database_ui(temp_dir)]

        mock_rebuild.assert_awaited_once()
        mock_info.assert_called_once()
        self.assertTrue(updates[0][4]["visible"])
        self.assertFalse(updates[0][3]["interactive"])
        self.assertIn("Base reconstruite : 4 fragment(s)", updates[-1][0])
        self.assertTrue(updates[-1][3]["interactive"])
        self.assertFalse(updates[-1][4]["visible"])

    @patch("recherche_fichiers.ui_gradio.gr.Info")
    def test_save_settings_ui_warns_rebuild_for_chunking_and_formats(self, _mock_info):
        """Vérifie l'avertissement de reconstruction pour chunk_size, chunk_overlap et supported_formats."""
        from recherche_fichiers.config import Settings

        base = Settings(_env_file=None)

        def fake_save(updates):
            data = {f: getattr(base, f) for f in Settings.model_fields}
            data.update(updates)
            return Settings.model_validate(data)

        with (
            patch.object(ui_gradio, "settings", base),
            patch.object(ui_gradio, "save_env_settings", side_effect=fake_save),
        ):
            note_top_k, _, _ = ui_gradio.save_settings_ui(
                base.ollama_url, "", "", base.embedding_model, base.embedding_dim,
                base.llm_model, base.top_k + 1, base.chunk_size, base.chunk_overlap,
                base.ollama_timeout, ", ".join(sorted(base.supported_formats)),
            )
            self.assertNotIn("reconstruisez la base de données", note_top_k)

            note_chunk, _, _ = ui_gradio.save_settings_ui(
                base.ollama_url, "", "", base.embedding_model, base.embedding_dim,
                base.llm_model, base.top_k, base.chunk_size + 100, base.chunk_overlap,
                base.ollama_timeout, ", ".join(sorted(base.supported_formats)),
            )
            self.assertIn("reconstruisez la base de données", note_chunk)

            note_overlap, _, _ = ui_gradio.save_settings_ui(
                base.ollama_url, "", "", base.embedding_model, base.embedding_dim,
                base.llm_model, base.top_k, base.chunk_size, base.chunk_overlap + 10,
                base.ollama_timeout, ", ".join(sorted(base.supported_formats)),
            )
            self.assertIn("reconstruisez la base de données", note_overlap)

            note_fmt, _, _ = ui_gradio.save_settings_ui(
                base.ollama_url, "", "", base.embedding_model, base.embedding_dim,
                base.llm_model, base.top_k, base.chunk_size, base.chunk_overlap,
                base.ollama_timeout, ".txt, .md",
            )
            self.assertIn("reconstruisez la base de données", note_fmt)

    @patch("recherche_fichiers.ui_gradio.gr.Info")
    def test_reset_settings_ui_restores_defaults(self, mock_info):
        """Vérifie que reset_settings_ui() restaure les valeurs par défaut."""
        with patch.object(
            ui_gradio, "save_env_settings", return_value=ui_gradio.settings
        ) as mock_save:
            res = ui_gradio.reset_settings_ui()

        mock_save.assert_called_once()
        mock_info.assert_called_once()
        self.assertEqual(res[0], "http://localhost:11434")
        self.assertEqual(res[1], "")
        self.assertEqual(res[2], "")
        self.assertEqual(res[3], "embeddinggemma")
        self.assertEqual(res[4], 768)
        self.assertEqual(res[5], "gemma2:2b")
        self.assertEqual(res[6], 5)
        self.assertIn("Paramètres enregistrés", res[11])

    @patch("recherche_fichiers.ui_gradio.gr.Warning")
    async def test_check_ollama_servers_ui_warns_only_for_unreachable(self, mock_warning):
        """Vérifie que check_ollama_servers_ui() signale uniquement les serveurs injoignables."""
        # 1. URL partagée joignable -> aucun popup
        with (
            patch.object(ui_gradio.settings, "ollama_url", "http://localhost:11434"),
            patch.object(ui_gradio.settings, "ollama_embedding_url", None),
            patch.object(ui_gradio.settings, "ollama_llm_url", None),
            patch.object(
                ui_gradio, "is_server_running", new_callable=AsyncMock, return_value=True
            ) as mock_ping,
        ):
            await ui_gradio.check_ollama_servers_ui()
        mock_ping.assert_awaited_once_with(host="http://localhost:11434", timeout=2.0)
        mock_warning.assert_not_called()

        # 2. Serveurs distincts où seul le LLM échoue -> popup ciblé sur le LLM
        async def fake_ping(host: str | None = None, timeout: float = 2.0) -> bool:
            return host == "http://localhost:11434"

        with (
            patch.object(ui_gradio.settings, "ollama_embedding_url", "http://localhost:11434"),
            patch.object(ui_gradio.settings, "ollama_llm_url", "http://10.22.28.190:11434"),
            patch.object(ui_gradio, "is_server_running", side_effect=fake_ping),
        ):
            await ui_gradio.check_ollama_servers_ui()
        mock_warning.assert_called_once()
        warn_msg = mock_warning.call_args[0][0]
        self.assertIn("LLM (http://10.22.28.190:11434)", warn_msg)
        self.assertNotIn("Embedding (http://localhost:11434)", warn_msg)

    @patch("recherche_fichiers.ui_gradio.gr.Info")
    async def test_select_search_directory_notification_includes_elapsed_seconds(
        self, mock_info
    ):
        """Vérifie que la notification de fin d'indexation affiche le temps en secondes."""
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(
                    ui_gradio,
                    "index_directory_exclusive",
                    new_callable=AsyncMock,
                    return_value=7,
                ),
                patch.object(
                    ui_gradio, "_save_selected_directory", return_value=temp_dir
                ),
            ):
                await ui_gradio.select_search_directory(temp_dir, True)

        mock_info.assert_called_once()
        notif = mock_info.call_args[0][0]
        self.assertIn("7 fragment(s) indexé(s)", notif)
        self.assertRegex(notif, r"en \d+\.\d{2} s\.")

    @patch("recherche_fichiers.ui_gradio.gr.Info")
    def test_delete_database_ui_clears_index_without_leaving_page(self, mock_info):
        """Vérifie que delete_database_ui() vide l'index et efface le chemin tout en restant sur la page."""
        with (
            patch.object(ui_gradio, "clear_index") as mock_clear,
            patch.object(ui_gradio, "_clear_selected_directory") as mock_clear_dir,
        ):
            res = ui_gradio.delete_database_ui()

        mock_clear.assert_called_once()
        mock_clear_dir.assert_called_once()
        mock_info.assert_called_once_with("Indexation supprimée.")
        self.assertIsNone(res[0])
        self.assertEqual(res[1], "Aucun dossier indexé")
        self.assertEqual(res[2], "")
        self.assertEqual(res[3], "Indexation supprimée.")
        self.assertFalse(res[4]["visible"])

    async def test_search_directory_clears_path_when_empty_index_leaves_db_empty(self):
        """Vérifie que le chemin affiché est effacé si l'indexation échoue avec une BDD vide."""
        with tempfile.TemporaryDirectory() as temp_dir:
            with (
                patch.object(
                    ui_gradio.asyncio,
                    "to_thread",
                    new_callable=AsyncMock,
                    return_value=(temp_dir, True),
                ),
                patch.object(
                    ui_gradio,
                    "index_directory_exclusive",
                    new_callable=AsyncMock,
                    return_value=0,
                ),
                patch.object(ui_gradio, "_database_available", return_value=False),
                patch.object(ui_gradio, "_clear_selected_directory") as mock_clear_dir,
            ):
                results = [
                    result async for result in ui_gradio.choose_search_directory()
                ]

        mock_clear_dir.assert_called_once()
        self.assertIsNone(results[-1][0])
        self.assertEqual(results[-1][1], "Aucun dossier indexé")

    def test_create_interface_includes_delete_confirmation_modal(self):
        """Vérifie la présence du bouton et de la popup de confirmation de suppression."""
        with patch.object(ui_gradio, "_database_available", return_value=True):
            interface = ui_gradio.create_interface()

        confirm_modal = next(
            (
                c
                for c in interface.config["components"]
                if c.get("props", {}).get("elem_id") == "confirm-delete-modal"
            ),
            None,
        )
        self.assertIsNotNone(confirm_modal)
        self.assertFalse(confirm_modal["props"]["visible"])
        labels = [
            c.get("props", {}).get("value")
            for c in interface.config["components"]
            if c.get("type") == "button"
        ]
        self.assertIn("Supprimer l'indexation", labels)
        self.assertIn("Confirmer", labels)

    def test_database_available_requires_non_empty_index(self):
        """Vérifie qu'une BDD vide (sans documents) n'est pas considérée disponible."""
        import sqlite3

        with tempfile.TemporaryDirectory() as temp_dir:
            data_dir = Path(temp_dir)
            chroma_dir = data_dir / "chroma"
            chroma_dir.mkdir()
            (chroma_dir / "chroma.sqlite3").write_bytes(b"")
            lexical_db = data_dir / "lexical.db"
            conn = sqlite3.connect(lexical_db)
            try:
                conn.execute(
                    "CREATE TABLE documents (id TEXT PRIMARY KEY, content TEXT NOT NULL, metadata TEXT)"
                )
                conn.commit()
            finally:
                conn.close()

            with (
                patch.object(ui_gradio, "_data_directory", return_value=data_dir),
                patch.object(
                    ui_gradio, "_chroma_persist_directory", return_value=chroma_dir
                ),
            ):
                self.assertFalse(ui_gradio._database_available())
                interface = ui_gradio.create_interface()
                dir_box = next(
                    c
                    for c in interface.config["components"]
                    if c.get("props", {}).get("label") == "Dossier de départ"
                )
                self.assertEqual(dir_box["props"]["value"], "Aucun dossier indexé")
                search_inputs = [
                    c
                    for c in interface.config["components"]
                    if c.get("props", {}).get("label") == "Votre recherche"
                ]
                self.assertEqual(len(search_inputs), 1)
                self.assertTrue(search_inputs[0]["props"]["visible"])

                # Ajout d'un document -> BDD disponible
                conn = sqlite3.connect(lexical_db)
                try:
                    conn.execute(
                        "INSERT INTO documents (id, content, metadata) VALUES ('1', 'txt', '{}')"
                    )
                    conn.commit()
                finally:
                    conn.close()
                self.assertTrue(ui_gradio._database_available())

    @patch("recherche_fichiers.ui_gradio.gr.Warning")
    async def test_rechercher_warns_when_zero_extensions_selected(self, mock_warning):
        """Vérifie que décocher toutes les extensions avertit au lieu d'ignorer le filtre."""
        result = await ui_gradio.rechercher(
            "algorithme",
            ["Lexical (Mots-clés)"],
            False,
            selected_extensions=[],
        )
        mock_warning.assert_called_once_with("Sélectionnez au moins une extension.")
        self.assertIn("Sélectionnez au moins une extension.", result)

    @patch("recherche_fichiers.ui_gradio.gr.Warning")
    def test_save_settings_ui_rejects_empty_supported_formats(self, mock_warning):
        """Vérifie que save_settings_ui() rejette un champ SUPPORTED_FORMATS vide."""
        note, _, _ = ui_gradio.save_settings_ui(
            "http://localhost:11434",
            "",
            "",
            "embeddinggemma",
            768,
            "gemma2:2b",
            5,
            500,
            50,
            300.0,
            "   ",
        )
        mock_warning.assert_called_once()
        self.assertIn("SUPPORTED_FORMATS ne peut pas être vide", note)

    @patch("recherche_fichiers.ui_gradio.gr.Warning")
    def test_save_settings_ui_formats_pydantic_validation_cleanly(self, mock_warning):
        """Vérifie qu'une ValidationError Pydantic n'affiche ni URL ni dict technique."""
        from pydantic import ValidationError
        from recherche_fichiers.config import Settings

        with self.assertRaises(ValidationError) as ctx:
            Settings(_env_file=None, chunk_size=500, chunk_overlap=600)

        with patch.object(ui_gradio, "save_env_settings", side_effect=ctx.exception):
            note, _, _ = ui_gradio.save_settings_ui(
                "http://localhost:11434",
                "",
                "",
                "embeddinggemma",
                768,
                "gemma2:2b",
                5,
                500,
                600,
                300.0,
                ".txt, .md",
            )
        mock_warning.assert_called_once()
        self.assertIn("chunk_overlap (600)", note)
        self.assertNotIn("errors.pydantic.dev", note)
        self.assertNotIn("input_value", note)

    async def test_rechercher_ui_tick_does_not_retrigger_button_updates(self):
        """Vérifie que le rafraîchissement du chrono ne réémet pas visible=True sur Annuler."""
        release_search = asyncio.Event()

        async def slow_search(*_args, **_kwargs):
            await release_search.wait()
            return "<p>OK</p>"

        real_wait = asyncio.wait
        tick_calls = 0

        async def fast_wait(fs, timeout=None):
            nonlocal tick_calls
            tick_calls += 1
            if tick_calls == 1:
                await asyncio.sleep(0)
                return set(), set(fs)
            release_search.set()
            return await real_wait(fs, timeout=timeout)

        with (
            patch.object(ui_gradio, "rechercher", side_effect=slow_search),
            patch.object(ui_gradio.asyncio, "wait", side_effect=fast_wait),
            patch.object(ui_gradio.gr, "update") as update,
        ):
            updates = [
                item
                async for item in ui_gradio.rechercher_ui(
                    "tri", ["Lexical (Mots-clés)"], False
                )
            ]

        self.assertEqual(len(updates), 3)
        self.assertIn("Recherche en cours :", updates[1][0])
        self.assertEqual(
            update.call_args_list,
            [
                unittest.mock.call(interactive=False),
                unittest.mock.call(visible=True),
                unittest.mock.call(),
                unittest.mock.call(),
                unittest.mock.call(interactive=True),
                unittest.mock.call(visible=False),
            ],
        )


if __name__ == "__main__":
    unittest.main()