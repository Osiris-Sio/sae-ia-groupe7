"""
Interface utilisateur web Gradio pour le moteur de recherche documentaire.

Permet de :
- Rechercher par mots-clés (lexical), sémantique (vectoriel) ou hybride (RRF).
- Afficher les passages pertinents avec surbrillance des termes recherchés.
- Visualiser le score, la source et le contenu de chaque extrait.
- Générer à la demande des descriptions et synthèses documentaires via LLM local.
- Afficher les métriques de recherche (temps d'exécution).
"""

from __future__ import annotations

import asyncio
from html import escape
import logging
import os
from pathlib import Path
import re
import sqlite3
import sys
import time

# Désactive la télémétrie distante pour éviter tout blocage réseau ou délai inutile
os.environ.setdefault("GRADIO_ANALYTICS_ENABLED", "False")

# Permet la résolution des modules que le script soit lancé directement ou via -m
_src_dir = Path(__file__).resolve().parent.parent
if str(_src_dir) not in sys.path:
    sys.path.insert(0, str(_src_dir))

import gradio as gr

logger = logging.getLogger(__name__)


class IndexingError(Exception):
    """Erreur d'indexation destinée à être présentée dans l'interface."""


_NO_INDEXED_FILES_MESSAGE = (
    "Aucun fichier n'a pu être indexé. Vérifiez que le dossier contient "
    "des fichiers avec une extension prise en charge, qu'ils ne sont pas "
    "vides et qu'Ollama est disponible."
)

try:
    from markdown_it import MarkdownIt

    _md: MarkdownIt | None = MarkdownIt("commonmark", {"breaks": True, "html": False})
except Exception:
    _md = None

try:
    from recherche_fichiers.service import core as core_service
    from recherche_fichiers.service.core import (
        SUPPORTED_FORMATS,
        clear_index,
        get_indexed_directory,
        index_directory_exclusive,
        rebuild_index,
        search_mixed,
        synthesize,
    )
except ImportError:
    from service import core as core_service
    from service.core import (
        SUPPORTED_FORMATS,
        clear_index,
        get_indexed_directory,
        index_directory_exclusive,
        rebuild_index,
        search_mixed,
        synthesize,
    )

try:
    from recherche_fichiers.ollama_client.llm import (
        get_session_tokens_per_second,
        reset_session_stats,
    )
except ImportError:
    try:
        from ollama_client.llm import (
            get_session_tokens_per_second,
            reset_session_stats,
        )
    except ImportError:

        def get_session_tokens_per_second():
            return None

        def reset_session_stats():
            pass


from recherche_fichiers.responsive_css import RESPONSIVE_CSS

try:
    from recherche_fichiers.ollama_client import (
        OllamaConnectionError,
        OllamaError,
        is_server_running,
    )
except ImportError:
    from ollama_client import OllamaConnectionError, OllamaError, is_server_running


try:
    from recherche_fichiers.config import (
        DEFAULT_SUPPORTED_FORMATS,
        save_env_settings,
        settings,
    )
except ImportError:
    try:
        from config import DEFAULT_SUPPORTED_FORMATS, save_env_settings, settings
    except ImportError:
        DEFAULT_SUPPORTED_FORMATS = frozenset(
            {".txt", ".md", ".pdf", ".docx", ".csv", ".nb", ".xml", ".xlsx"}
        )
        settings = None  # type: ignore[assignment]
        save_env_settings = None  # type: ignore[assignment]


# =====================================================================
# Configuration, Chemins & État Local de l'Index
# =====================================================================


def _data_directory() -> Path:
    """Retourne le répertoire local des données de l'application."""
    data_directory = (
        Path(settings.data_dir)
        if settings is not None and settings.data_dir is not None
        else Path("data")
    )
    return data_directory.expanduser().resolve()


def _chroma_persist_directory() -> Path:
    """Retourne le répertoire de persistance de ChromaDB."""
    chroma_directory = (
        Path(settings.chroma_persist_path)
        if settings is not None and settings.chroma_persist_path
        else _data_directory() / "chroma"
    )
    return chroma_directory.expanduser().resolve()


def _selected_directory_file() -> Path:
    """Chemin du fichier local qui mémorise le dossier de départ."""
    # Sans extension prise en charge, ce fichier ne sera pas ajouté à l'index.
    return _chroma_persist_directory() / ".selected_directory"


def _load_selected_directory() -> str | None:
    """Restaure le dernier dossier choisi s'il existe encore."""
    selection_file = _selected_directory_file()
    legacy_file = _data_directory() / ".selected_directory"
    for candidate in (selection_file, legacy_file):
        try:
            selected_directory = candidate.read_text(encoding="utf-8").strip()
        except FileNotFoundError:
            continue

        directory = Path(selected_directory).expanduser()
        if not selected_directory or not directory.is_dir():
            continue

        resolved_directory = str(directory.resolve())
        if candidate != selection_file:
            _save_selected_directory(directory)
            candidate.unlink()
        return resolved_directory
    return None


def _save_selected_directory(directory: str | Path) -> str:
    """Mémorise le dossier choisi pour les prochains lancements."""
    resolved_directory = Path(directory).expanduser().resolve()
    selection_file = _selected_directory_file()
    selection_file.parent.mkdir(parents=True, exist_ok=True)
    selection_file.write_text(str(resolved_directory), encoding="utf-8")
    return str(resolved_directory)


def _clear_selected_directory() -> None:
    """Supprime la mémorisation locale du dernier dossier sélectionné."""
    for candidate in (
        _selected_directory_file(),
        _data_directory() / ".selected_directory",
    ):
        try:
            candidate.unlink()
        except FileNotFoundError:
            pass


def _directory_reset_if_empty():
    """Efface le dossier mémorisé si la BDD est vide et retourne les mises à jour UI."""
    if _database_available():
        return gr.update(), gr.update()
    _clear_selected_directory()
    return None, "Aucun dossier indexé"


def _database_available() -> bool:
    lexical_db = _data_directory() / "lexical.db"
    chroma_db = _chroma_persist_directory() / "chroma.sqlite3"
    if not (lexical_db.is_file() and chroma_db.is_file()):
        return False

    conn = sqlite3.connect(lexical_db)
    try:
        row = conn.execute("SELECT 1 FROM documents LIMIT 1").fetchone()
        return row is not None
    except sqlite3.Error:
        return False
    finally:
        conn.close()


def _default_top_k() -> int:
    """Retourne `settings.top_k` si disponible, sinon 5."""
    return settings.top_k if settings is not None else 5


def _default_embedding_model() -> str:
    """Retourne `settings.embedding_model` si disponible, sinon 'embeddinggemma'."""
    return settings.embedding_model if settings is not None else "embeddinggemma"


def _default_llm_model() -> str:
    """Retourne `settings.llm_model` si disponible, sinon 'gemma2:2b'."""
    return settings.llm_model if settings is not None else "gemma2:2b"


# =====================================================================
# Formatage HTML, Surlignage & Descriptions LLM
# =====================================================================

MODE_MAPPING = {
    "Hybride (recommandé)": "hybrid",
    "Vectoriel (Sémantique)": "vectorial",
    "Lexical (Mots-clés)": "lexical",
}

_CONTEXT_WINDOW_MARKERS = (
    "context length",
    "context window",
    "context size",
    "maximum context",
    "too many tokens",
    "prompt is too long",
    "input length exceeds",
    "fenêtre de contexte",
    "dépasse la fenêtre",
)


def highlight_passage(content: str, query: str) -> str:
    """Surligne les termes de la recherche de manière sécurisée en une seule passe."""
    if not content:
        return ""

    escaped_content = escape(str(content))
    if not query or not str(query).strip():
        return escaped_content

    words = [re.escape(w) for w in set(query.strip().split()) if len(w) > 2]
    if not words:
        return escaped_content

    try:
        pattern = re.compile(r"(" + "|".join(words) + r")", re.IGNORECASE)
        return pattern.sub(
            r'<mark style="background-color: #f0c988; padding: 2px 4px; border-radius: 4px; color: black">\1</mark>',
            escaped_content,
        )
    except Exception:
        return escaped_content


def render_simple_markdown(text: str) -> str:
    """Convertit le Markdown en HTML avec la bibliothèque markdown-it-py."""
    if not text:
        return ""
    if _md is not None:
        return _md.render(text).strip()
    return escape(str(text)).replace("\n", "<br>")


async def generate_chunk_description(query: str, result: dict) -> str:
    """Génère une description/résumé LLM spécifique pour un chunk donné."""
    content = result.get("content", "")
    source = result.get("source_path", "Inconnu")
    if not content.strip():
        return "Pas de contenu à décrire."

    try:
        desc = await synthesize(
            query,
            [
                {
                    "source_path": source,
                    "chunk_index": result.get("chunk_index", 0),
                    "content": content,
                }
            ],
        )
        return desc
    except Exception as exc:
        return f"Erreur lors de la génération de la description : {exc}"


def _ollama_warning_message(error: OllamaError | str) -> str:
    """Convertit une erreur Ollama en message compréhensible pour l'utilisateur."""
    messages = [str(error)]
    current_error = error if isinstance(error, BaseException) else None
    while current_error is not None:
        if isinstance(current_error, OllamaConnectionError):
            return (
                "Le serveur Ollama ne répond pas. Vérifiez qu'il est démarré, "
                "puis réessayez."
            )
        current_error = current_error.__cause__
        if current_error is not None:
            messages.append(str(current_error))

    error_text = " ".join(messages).casefold()
    if any(marker in error_text for marker in _CONTEXT_WINDOW_MARKERS):
        return (
            "Votre requête dépasse la fenêtre de contexte du modèle. "
            "Réduisez la requête ou désactivez les descriptions et la synthèse IA, "
            "puis réessayez."
        )
    if any(
        marker in error_text
        for marker in (
            "impossible de se connecter",
            "connection refused",
            "failed to connect",
            "could not connect",
            "timed out",
            "timeout",
        )
    ):
        return (
            "Le serveur Ollama ne répond pas. Vérifiez qu'il est démarré, "
            "puis réessayez."
        )
    return f"Ollama n'a pas pu traiter la requête : {error}"


def _is_synthesis_error(value: str) -> bool:
    """Repère les erreurs renvoyées sous forme de texte par le service de synthèse."""
    return value.startswith(
        (
            "Erreur lors de la génération de la synthèse",
            "Erreur lors de la génération de la description",
        )
    )


def _storage_warning_message(error: Exception) -> str:
    """Transforme une erreur de stockage/exécution en message clair pour l'utilisateur."""
    text = str(error).casefold()
    if "dimension" in text or "embedding" in text:
        return (
            "Incompatibilité de dimension vectorielle avec la base ChromaDB "
            "(modèle d'embedding modifié ?). Supprimez data/chroma et data/lexical.db "
            "puis relancez l'indexation."
        )
    return f"Erreur lors de la recherche documentaire : {error}"


def format_results_html(
    selected_modes: list[str],
    results_by_label: dict[str, list[dict]],
    descriptions_by_label: dict[str, dict[int, str]],
    query: str = "",
    enable_llm_desc: bool = True,
    execution_time_ms: float | None = None,
    global_synthesis: str = "",
    tokens_per_second: float | None = None,
) -> str:
    """Affiche les modes sélectionnés dans des panneaux empilés avec surbrillance, métriques et synthèse globale."""
    selected_mode_set = set(selected_modes)
    selected_labels = [label for label in MODE_MAPPING if label in selected_mode_set]
    if not selected_labels:
        return "<p>Sélectionnez au moins un mode de recherche.</p>"

    content_header = "Contenu & Description LLM" if enable_llm_desc else "Contenu"

    panels = []
    for label in selected_labels:
        results = results_by_label.get(label, [])
        mode_descs = descriptions_by_label.get(label, {})
        if results:
            rows = ""
            for idx, result in enumerate(results):
                score = f"{float(result.get('score') or 0.0):.4f}"
                content_html = highlight_passage(
                    str(result.get("content") or ""), query
                )

                # Construction de la cellule : contenu extrait en premier
                cell_content = f"<div style='line-height:1.4;'>{content_html}</div>"
                if enable_llm_desc:
                    raw_llm_desc = mode_descs.get(idx, "En attente de description...")
                    llm_desc_html = render_simple_markdown(raw_llm_desc)
                    cell_content += (
                        "<div style='margin-top:10px;padding:8px 12px;"
                        "background-color:rgba(234, 88, 12, 0.08);border-left:3px solid #ea580c;"
                        "border-radius:4px;font-size:0.95em;line-height:1.5;'>"
                        "<strong style='display:block;margin-bottom:4px;color:#ea580c;'>Description LLM :</strong>"
                        f"<div class='llm-desc-text'>{llm_desc_html}</div>"
                        "</div>"
                    )

                rows += (
                    "<tr>"
                    f'<td data-label="Source">{escape(str(result.get("source_path") or ""))}</td>'
                    f'<td data-label="Score brut">{escape(score)}</td>'
                    f'<td data-label="{escape(content_header)}">{cell_content}</td>'
                    "</tr>"
                )
        else:
            rows = '<tr><td colspan="3">Aucun résultat trouvé.</td></tr>'

        panels.append(
            '<section style="min-width:0;border:1px solid #d1d5db;'
            'border-radius:10px;padding:16px;background:var(--background-fill-primary);">'
            f'<h3 style="margin:0 0 12px">{escape(label)}</h3>'
            '<div class="results-scroll" style="overflow-x:auto">'
            '<table class="results-table" style="width:100%;border-collapse:collapse;'
            'text-align:left;table-layout:fixed">'
            "<thead><tr>"
            '<th style="width:24%">Source</th>'
            '<th style="width:12%" title="Score brut (similarité cosinus en vectoriel, BM25 en lexical, RRF en hybride)">Score brut</th>'
            f'<th style="width:64%">{content_header}</th>'
            "</tr></thead>"
            f"<tbody>{rows}</tbody>"
            "</table></div></section>"
        )

    output_parts = [
        "<style>"
        ".llm-desc-text h2, .llm-desc-text h3, .llm-desc-text h4 { margin: 8px 0 4px 0; font-size: 1.05em; font-weight: 600; }"
        ".llm-desc-text ul, .llm-desc-text ol { margin: 4px 0 6px 18px; padding: 0; }"
        ".llm-desc-text li { margin-bottom: 2px; }"
        ".llm-desc-text p { margin: 4px 0; }"
        ".llm-desc-text a { color: #38bdf8; text-decoration: underline; }"
        "</style>"
    ]

    if execution_time_ms is not None:
        metrics_html = (
            f"<strong>Temps d'exécution :</strong> {execution_time_ms / 1000:.2f} s"
        )
        if tokens_per_second is not None:
            metrics_html += f" | <strong>Tokens générés/seconde :</strong> {tokens_per_second:.1f} tokens/s"
        output_parts.append(
            f'<div style="font-size:0.95em;color:var(--body-text-color);margin-bottom:12px;">'
            f"{metrics_html}"
            f"</div>"
        )

    output_parts.append(
        '<div style="display:flex;flex-direction:column;gap:16px">'
        f'{"".join(panels)}'
        "</div>"
    )

    if global_synthesis and global_synthesis.strip():
        output_parts.append(
            '<section style="margin-top:16px;border:1px solid #ea580c;'
            'border-radius:10px;padding:16px;background:var(--background-fill-primary);">'
            '<h3 style="margin:0 0 10px;color:#ea580c;">Synthèse globale des documents (RAG)</h3>'
            f'<div class="llm-desc-text" style="line-height:1.6;">{render_simple_markdown(global_synthesis)}</div>'
            "</section>"
        )

    return "".join(output_parts)


# =====================================================================
# Recherche & Annulation (Callbacks Gradio)
# =====================================================================


async def rechercher(
    query: str,
    selected_modes: list[str] | None,
    enable_llm_desc: bool,
    execution_start_time: float | None = None,
    selected_extensions: list[str] | None = None,
    start_directory: str | None = None,
):
    """Exécute la recherche, mesure la latence et génère les descriptions / synthèse LLM."""
    if not query or not query.strip():
        return "<p>Entrez une recherche.</p>"

    if start_directory:
        directory = Path(start_directory).expanduser()
        if not directory.is_dir():
            message = "Sélectionnez un dossier de départ valide."
            gr.Warning(message)
            return f"<p>{escape(message)}</p>"
        start_directory = str(directory.resolve())

    selected_labels = set(selected_modes or [])
    modes = [
        (label, mode)
        for label, mode in MODE_MAPPING.items()
        if label in selected_labels
    ]
    if not modes:
        return format_results_html([], {}, {}, query, enable_llm_desc)

    if selected_extensions is not None and len(selected_extensions) == 0:
        message = "Sélectionnez au moins une extension."
        gr.Warning(message)
        return f"<p>{escape(message)}</p>"

    top_k = _default_top_k()
    reset_session_stats()
    start_time = (
        execution_start_time
        if execution_start_time is not None
        else time.perf_counter()
    )

    # Exécution asynchrone des recherches mixtes
    search_kwargs: dict = {}
    if selected_extensions:
        search_kwargs["extensions"] = selected_extensions
    if start_directory:
        search_kwargs["start_directory"] = start_directory

    try:
        mode_results = await asyncio.gather(
            *(
                search_mixed(query=query, mode=mode, k=top_k, **search_kwargs)
                for _, mode in modes
            )
        )
    except OllamaError as exc:
        message = _ollama_warning_message(exc)
        gr.Warning(message)
        return f"<p>{escape(message)}</p>"
    except Exception as exc:
        message = _storage_warning_message(exc)
        gr.Warning(message)
        return f"<p>{escape(message)}</p>"
    results_by_label = dict(zip((label for label, _ in modes), mode_results))

    descriptions_by_label = {label: {} for label in results_by_label}
    global_synthesis = ""

    if enable_llm_desc:
        # Optimisation : déduplication des chunks pour éviter les appels LLM redondants
        unique_chunks_map: dict[tuple, dict] = {}
        for results in results_by_label.values():
            for res in results:
                ckey = (res.get("source_path"), res.get("chunk_index"))
                if ckey not in unique_chunks_map:
                    unique_chunks_map[ckey] = res

        # 1. Génération unitaire des descriptions sur les chunks uniques
        chunk_keys = list(unique_chunks_map.keys())
        desc_tasks = [
            generate_chunk_description(query, unique_chunks_map[k]) for k in chunk_keys
        ]
        if desc_tasks:
            generated_descs = await asyncio.gather(*desc_tasks)
            descs_by_key = dict(zip(chunk_keys, generated_descs))
            for label, results in results_by_label.items():
                for idx, res in enumerate(results):
                    ckey = (res.get("source_path"), res.get("chunk_index"))
                    descriptions_by_label[label][idx] = descs_by_key.get(ckey, "")

        # 2. Synthèse globale RAG sur les meilleurs chunks uniques
        unique_chunks = list(unique_chunks_map.values())
        if unique_chunks:
            try:
                global_synthesis = await synthesize(query, unique_chunks[:top_k])
            except Exception:
                global_synthesis = (
                    "Erreur lors de la génération de la synthèse globale."
                )

    synthesis_errors = [
        value
        for descriptions in descriptions_by_label.values()
        for value in descriptions.values()
        if _is_synthesis_error(value)
    ]
    if _is_synthesis_error(global_synthesis):
        synthesis_errors.append(global_synthesis)
    if synthesis_errors:
        message = _ollama_warning_message(synthesis_errors[0])
        gr.Warning(message)
        for descriptions in descriptions_by_label.values():
            for idx, value in descriptions.items():
                if _is_synthesis_error(value):
                    descriptions[idx] = message
        if _is_synthesis_error(global_synthesis):
            global_synthesis = message

    execution_time_ms = (time.perf_counter() - start_time) * 1000
    tokens_per_second = get_session_tokens_per_second() if enable_llm_desc else None

    html_results = format_results_html(
        selected_labels,
        results_by_label,
        descriptions_by_label,
        query,
        enable_llm_desc,
        execution_time_ms=execution_time_ms,
        global_synthesis=global_synthesis,
        tokens_per_second=tokens_per_second,
    )
    return html_results


async def rechercher_ui(
    query: str,
    selected_modes: list[str] | None,
    enable_llm_desc: bool,
    selected_extensions: list[str] | None = None,
    start_directory: str | None = None,
):
    """Affiche le temps écoulé, désactive Rechercher et affiche Annuler pendant la recherche."""
    start_time = time.perf_counter()
    search_task = asyncio.create_task(
        rechercher(
            query,
            selected_modes,
            enable_llm_desc,
            execution_start_time=start_time,
            selected_extensions=selected_extensions,
            start_directory=start_directory,
        )
    )
    try:
        yield (
            "<p>Recherche en cours : 0 s</p>",
            gr.update(interactive=False),
            gr.update(visible=True),
        )
        while not search_task.done():
            await asyncio.wait((search_task,), timeout=1.0)
            if not search_task.done():
                elapsed_seconds = time.perf_counter() - start_time
                yield (
                    f"<p>Recherche en cours : {elapsed_seconds:.0f} s</p>",
                    gr.update(),
                    gr.update(),
                )
        result = await search_task
    except Exception:
        yield gr.update(), gr.update(interactive=True), gr.update(visible=False)
        raise
    finally:
        if not search_task.done():
            search_task.cancel()
            await asyncio.gather(search_task, return_exceptions=True)
    yield result, gr.update(interactive=True), gr.update(visible=False)


def cancel_search():
    """Réinitialise l'interface après l'annulation d'une recherche en cours."""
    return (
        "<p>Recherche annulée.</p>",
        gr.update(interactive=True),
        gr.update(visible=False),
    )


# =====================================================================
# Paramètres (.env), Vérification Ollama & Base de Données
# =====================================================================


def _active_models_markdown(llm_model: str, embedding_model: str) -> str:
    """Formate le bandeau affichant les modèles actifs."""
    return (
        f"Recherche hybride, vectorielle et lexicale dans le contenu des documents.<br>"
        f"*(Modèles actifs : LLM <code>{llm_model}</code> | Embedding <code>{embedding_model}</code>)*"
    )


def _format_settings_error(exc: Exception) -> str:
    """Formate les erreurs de configuration sans exposer le bloc technique Pydantic."""
    errors_fn = getattr(exc, "errors", None)
    if callable(errors_fn):
        parts: list[str] = []
        for err in errors_fn():
            loc = ".".join(str(item) for item in err.get("loc", ()))
            msg = str(err.get("msg", "")).removeprefix("Value error, ").strip()
            parts.append(f"{loc} : {msg}" if loc else msg)
        if parts:
            return "; ".join(parts)
    return str(exc)


def save_settings_ui(
    ollama_url: str,
    ollama_embedding_url: str,
    ollama_llm_url: str,
    embedding_model: str,
    embedding_dim: float | int,
    llm_model: str,
    top_k: float | int,
    chunk_size: float | int,
    chunk_overlap: float | int,
    ollama_timeout: float,
    supported_formats_str: str,
):
    """Valide et enregistre les paramètres dans `.env`, puis actualise la configuration active."""
    global SUPPORTED_FORMATS
    if save_env_settings is None or settings is None:
        message = "Module de configuration indisponible."
        gr.Warning(message)
        return message, gr.update(), gr.update()

    if not str(supported_formats_str or "").strip():
        message = "Paramètres invalides : SUPPORTED_FORMATS ne peut pas être vide."
        gr.Warning(message)
        return f"**Erreur :** {escape(message)}", gr.update(), gr.update()

    old_indexing_params = (
        settings.embedding_model,
        settings.embedding_dim,
        settings.chunk_size,
        settings.chunk_overlap,
        frozenset(settings.supported_formats),
    )
    updates = {
        "ollama_url": ollama_url,
        "ollama_embedding_url": ollama_embedding_url,
        "ollama_llm_url": ollama_llm_url,
        "embedding_model": embedding_model,
        "embedding_dim": int(embedding_dim),
        "llm_model": llm_model,
        "top_k": int(top_k),
        "chunk_size": int(chunk_size),
        "chunk_overlap": int(chunk_overlap),
        "ollama_timeout": float(ollama_timeout),
        "supported_formats": supported_formats_str,
    }

    try:
        updated = save_env_settings(updates)
    except Exception as exc:
        message = f"Paramètres invalides : {_format_settings_error(exc)}"
        gr.Warning(message)
        return f"**Erreur :** {escape(message)}", gr.update(), gr.update()

    SUPPORTED_FORMATS = set(updated.supported_formats)
    core_service.SUPPORTED_FORMATS = set(updated.supported_formats)
    sorted_formats = sorted(SUPPORTED_FORMATS)

    note = "Paramètres enregistrés dans `.env` et appliqués immédiatement."
    new_indexing_params = (
        updated.embedding_model,
        updated.embedding_dim,
        updated.chunk_size,
        updated.chunk_overlap,
        frozenset(updated.supported_formats),
    )
    if new_indexing_params != old_indexing_params:
        note += (
            " **Paramètres d'indexation modifiés : reconstruisez la base de données.**"
        )
    gr.Info("Paramètres enregistrés dans .env.")

    return (
        note,
        _active_models_markdown(updated.llm_model, updated.embedding_model),
        gr.update(choices=sorted_formats, value=sorted_formats),
    )


def _configured_ollama_targets() -> list[tuple[str, str]]:
    """Retourne les couples `(rôle, url)` Ollama actifs, dédupliqués si identiques."""
    if settings is None:
        return [("Embedding & LLM", "http://localhost:11434")]

    emb_url = (settings.ollama_embedding_url or settings.ollama_url).strip().rstrip("/")
    llm_url = (settings.ollama_llm_url or settings.ollama_url).strip().rstrip("/")
    if emb_url == llm_url:
        return [("Embedding & LLM", emb_url)]
    return [("Embedding", emb_url), ("LLM", llm_url)]


async def check_ollama_servers_ui(timeout: float = 2.0) -> None:
    """Ping les serveurs Ollama configurés et affiche un popup `gr.Warning` si l'un échoue."""
    targets = _configured_ollama_targets()
    statuses = await asyncio.gather(
        *(is_server_running(host=url, timeout=timeout) for _, url in targets)
    )
    unreachable = [
        f"{role} ({url})" for (role, url), is_ok in zip(targets, statuses) if not is_ok
    ]
    if unreachable:
        gr.Warning(
            f"Serveur(s) Ollama inaccessible(s) : {' | '.join(unreachable)}. "
            "Vérifiez qu'Ollama est démarré ou corrigez l'URL dans « Paramètres (.env) »."
        )


def reset_settings_ui():
    """Réinitialise les paramètres du formulaire et du fichier `.env` aux valeurs par défaut."""
    default_formats = ", ".join(sorted(DEFAULT_SUPPORTED_FORMATS))
    defaults = (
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
        default_formats,
    )
    note, banner, ext_update = save_settings_ui(*defaults)
    return (*defaults, note, banner, ext_update)


async def rebuild_database_ui(current_directory: str | None):
    """Vide et reconstruit entièrement la base de données depuis le dossier actif (ou démo)."""
    target_dir = current_directory
    if not target_dir:
        indexed_dir = get_indexed_directory()
        if indexed_dir is not None:
            target_dir = str(indexed_dir)
        elif settings is not None and settings.demo_dir is not None:
            target_dir = str(settings.demo_dir)
        else:
            target_dir = "data/demo"

    directory = Path(target_dir).expanduser()
    if not directory.is_dir():
        message = f"Dossier introuvable : {target_dir}"
        gr.Warning(message)
        yield (
            f"**Erreur :** {escape(message)}",
            gr.update(),
            gr.update(),
            gr.update(interactive=True),
            gr.update(visible=False),
            gr.update(),
            "Indexation des fichiers en cours...",
            gr.update(visible=True),
        )
        return

    yield (
        f"Reconstruction de la base en cours depuis `{directory}`...",
        gr.update(),
        gr.update(),
        gr.update(interactive=False),
        gr.update(visible=True),
        "Reconstruction de la base : 0 s",
        "Reconstruction de la base de données en cours...",
        gr.update(visible=True),
    )
    start_time = time.perf_counter()
    rebuild_task = asyncio.create_task(rebuild_index(directory))
    try:
        while not rebuild_task.done():
            await asyncio.wait((rebuild_task,), timeout=1.0)
            if not rebuild_task.done():
                elapsed_seconds = time.perf_counter() - start_time
                yield (
                    gr.update(),
                    gr.update(),
                    gr.update(),
                    gr.update(interactive=False),
                    gr.update(visible=True),
                    f"Reconstruction de la base : {elapsed_seconds:.0f} s",
                    gr.update(),
                    gr.update(visible=True),
                )
        indexed_chunks = await rebuild_task
        if indexed_chunks == 0:
            raise IndexingError(_NO_INDEXED_FILES_MESSAGE)
        saved_dir = _save_selected_directory(directory)
        elapsed = time.perf_counter() - start_time
        status = f"Base reconstruite : {indexed_chunks} fragment(s) indexé(s) en {elapsed:.2f} s."
        gr.Info(status)
        yield (
            status,
            saved_dir,
            saved_dir,
            gr.update(interactive=True),
            gr.update(visible=False),
            f"Temps de reconstruction : {elapsed:.2f} s",
            "Indexation des fichiers en cours...",
            gr.update(visible=True),
        )
    except Exception as exc:
        elapsed = time.perf_counter() - start_time
        message = f"Échec de la reconstruction : {exc}"
        gr.Warning(message)
        dir_state_update, dir_label_update = _directory_reset_if_empty()
        yield (
            f"**Erreur :** {escape(message)}",
            dir_state_update,
            dir_label_update,
            gr.update(interactive=True),
            gr.update(visible=True),
            f"Temps écoulé : {elapsed:.2f} s",
            _indexing_error_message(exc),
            gr.update(visible=False),
        )
    finally:
        if not rebuild_task.done():
            # L'annulation du callback Gradio doit arrêter la tâche de reconstruction aussi.
            rebuild_task.cancel()
            await asyncio.gather(rebuild_task, return_exceptions=True)


def delete_database_ui():
    """Vide complètement les bases vectorielle et lexicale sans quitter l'interface."""
    try:
        clear_index()
        _clear_selected_directory()
    except Exception as exc:
        message = f"Échec de la suppression : {exc}"
        gr.Warning(message)
        return (
            gr.update(),
            gr.update(),
            gr.update(),
            f"**Erreur :** {escape(message)}",
            gr.update(visible=False),
        )

    gr.Info("Indexation supprimée.")
    return (
        None,
        "Aucun dossier indexé",
        "",
        "Indexation supprimée.",
        gr.update(visible=False),
    )


# =====================================================================
# Construction de l'Interface Web Gradio
# =====================================================================


def create_interface(startup_warning: str | None = None) -> gr.Blocks:
    """Construit et configure l'interface Gradio."""
    llm_model = _default_llm_model()
    embedding_model = _default_embedding_model()
    has_database = _database_available()
    if has_database:
        selected_directory = _load_selected_directory()
        if selected_directory is None:
            indexed_directory = get_indexed_directory()
            if indexed_directory is not None:
                selected_directory = _save_selected_directory(indexed_directory)
    else:
        selected_directory = None
        _clear_selected_directory()

    print(
        f"\n======================================================\n"
        f" Modèles IA actifs :\n"
        f" - LLM       : {llm_model}\n"
        f" - Embedding : {embedding_model}\n"
        f"======================================================\n",
        flush=True,
    )
    with gr.Blocks(title=" 🔍 Recherche de fichiers & Descriptions LLM") as demo:
        gr.Markdown("# 🔍 Recherche de fichiers & Descriptions LLM")
        if startup_warning:
            gr.Markdown(f"> **Avertissement :** {startup_warning}")
        setup_status = gr.Markdown()
        with gr.Column(visible=False) as setup_panel:
            gr.Markdown(
                "Aucun index de recherche n'est disponible ou il est incomplet. "
                "Sélectionnez un dossier pour créer l'index. Seuls les formats "
                "pris en charge par le projet seront indexés."
            )
            setup_directory_button = gr.Button("Ouvrir un dossier", variant="primary")

        with gr.Column(visible=True) as search_panel:
            models_banner = gr.Markdown(
                _active_models_markdown(llm_model, embedding_model)
            )
            gr.Markdown("### Filtres de recherche")
            with gr.Row():
                extension_filter = gr.CheckboxGroup(
                    choices=sorted(SUPPORTED_FORMATS),
                    value=sorted(SUPPORTED_FORMATS),
                    label="Extensions",
                    info="Toutes les extensions prises en charge sont sélectionnées.",
                )
                with gr.Column():
                    open_directory_button = gr.Button("Ouvrir un dossier")
                    selected_directory_label = gr.Textbox(
                        value=selected_directory
                        or (
                            "Tous les dossiers indexés"
                            if has_database
                            else "Aucun dossier indexé"
                        ),
                        label="Dossier de départ",
                        lines=2,
                        interactive=False,
                    )

            directory_state = gr.State(selected_directory)

            with gr.Accordion("Paramètres (.env) & Base de données", open=False):
                gr.Markdown("### Base de données")
                with gr.Row(elem_classes=["db-actions-row"]):
                    rebuild_db_button = gr.Button(
                        "Reconstruire la base de données", variant="secondary"
                    )
                    delete_db_button = gr.Button(
                        "Supprimer l'indexation", variant="stop"
                    )
                rebuild_status = gr.Markdown()

                gr.Markdown("### Paramètres du fichier `.env`")
                with gr.Row():
                    cfg_ollama_url = gr.Textbox(
                        value=(
                            settings.ollama_url
                            if settings
                            else "http://localhost:11434"
                        ),
                        label="OLLAMA_URL",
                    )
                    cfg_ollama_embedding_url = gr.Textbox(
                        value=(settings.ollama_embedding_url or "") if settings else "",
                        label="OLLAMA_EMBEDDING_URL (optionnel)",
                    )
                    cfg_ollama_llm_url = gr.Textbox(
                        value=(settings.ollama_llm_url or "") if settings else "",
                        label="OLLAMA_LLM_URL (optionnel)",
                    )
                with gr.Row():
                    cfg_llm_model = gr.Textbox(value=llm_model, label="LLM_MODEL")
                    cfg_embedding_model = gr.Textbox(
                        value=embedding_model, label="EMBEDDING_MODEL"
                    )
                    cfg_embedding_dim = gr.Number(
                        value=settings.embedding_dim if settings else 768,
                        label="EMBEDDING_DIM",
                        precision=0,
                    )
                with gr.Row():
                    cfg_top_k = gr.Number(
                        value=_default_top_k(), label="TOP_K", precision=0
                    )
                    cfg_chunk_size = gr.Number(
                        value=settings.chunk_size if settings else 500,
                        label="CHUNK_SIZE",
                        precision=0,
                    )
                    cfg_chunk_overlap = gr.Number(
                        value=settings.chunk_overlap if settings else 50,
                        label="CHUNK_OVERLAP",
                        precision=0,
                    )
                    cfg_timeout = gr.Number(
                        value=settings.ollama_timeout if settings else 300.0,
                        label="OLLAMA_TIMEOUT (s)",
                    )
                cfg_supported_formats = gr.Textbox(
                    value=", ".join(sorted(SUPPORTED_FORMATS)),
                    label="SUPPORTED_FORMATS (séparés par virgules ou JSON)",
                )
                with gr.Row():
                    save_settings_button = gr.Button(
                        "Enregistrer dans .env", variant="primary"
                    )
                    reset_settings_button = gr.Button(
                        "Réinitialiser par défaut", variant="secondary"
                    )
                settings_status = gr.Markdown()

                settings_fields = [
                    cfg_ollama_url,
                    cfg_ollama_embedding_url,
                    cfg_ollama_llm_url,
                    cfg_embedding_model,
                    cfg_embedding_dim,
                    cfg_llm_model,
                    cfg_top_k,
                    cfg_chunk_size,
                    cfg_chunk_overlap,
                    cfg_timeout,
                    cfg_supported_formats,
                ]
                save_settings_button.click(
                    fn=save_settings_ui,
                    inputs=settings_fields,
                    outputs=[settings_status, models_banner, extension_filter],
                ).then(
                    fn=check_ollama_servers_ui,
                    show_progress="hidden",
                )
                reset_settings_button.click(
                    fn=reset_settings_ui,
                    outputs=[
                        *settings_fields,
                        settings_status,
                        models_banner,
                        extension_filter,
                    ],
                ).then(
                    fn=check_ollama_servers_ui,
                    show_progress="hidden",
                )

            with gr.Row(elem_classes=["search-layout"]):
                with gr.Column(scale=2, elem_classes=["search-query"]):
                    query_input = gr.Textbox(
                        label="Votre recherche",
                        placeholder="Entrez vos mots-clés ou une question...",
                        lines=2,
                    )
                with gr.Column(scale=1, elem_classes=["search-options"]):
                    mode_input = gr.CheckboxGroup(
                        choices=list(MODE_MAPPING),
                        value=["Hybride (recommandé)"],
                        label="Modes de recherche",
                        info="Vous pouvez en sélectionner plusieurs.",
                    )
                    llm_desc_checkbox = gr.Checkbox(
                        label="Activer les descriptions et la synthèse IA (LLM)",
                        value=False,
                        info="Optionnel. Laisser décoché pour une recherche instantanée.",
                    )
                    with gr.Row():
                        search_button = gr.Button("Rechercher", variant="primary")
                        cancel_search_button = gr.Button(
                            "Annuler", variant="stop", visible=False
                        )

            results_output = gr.HTML(elem_classes=["results-output"])

            search_event = gr.on(
                triggers=[search_button.click, query_input.submit],
                fn=rechercher_ui,
                inputs=[
                    query_input,
                    mode_input,
                    llm_desc_checkbox,
                    extension_filter,
                    directory_state,
                ],
                outputs=[results_output, search_button, cancel_search_button],
                show_progress="hidden",
            )
            cancel_search_button.click(
                fn=cancel_search,
                outputs=[results_output, search_button, cancel_search_button],
                cancels=[search_event],
                show_progress="hidden",
            )

        # Empiler chargement, temps et action évite d'étirer le popup.
        with gr.Column(visible=False, elem_id="indexing-modal") as indexing_modal:
            with gr.Column(elem_classes=["indexing-modal-card"]):
                indexing_spinner = gr.HTML(
                    '<div class="indexing-spinner" role="status" '
                    'aria-label="Indexation en cours"></div>'
                )
                indexing_title = gr.Markdown(
                    "Indexation des fichiers en cours...",
                    elem_classes=["indexing-title"],
                )
                indexing_elapsed = gr.Markdown(
                    "Indexation en cours : 0 s",
                    elem_classes=["indexing-elapsed"],
                )
                cancel_indexing_button = gr.Button("Annuler", variant="stop")

        with gr.Column(
            visible=False, elem_id="confirm-delete-modal"
        ) as confirm_delete_modal:
            with gr.Column(elem_classes=["indexing-modal-card"]):
                gr.Markdown(
                    "**Supprimer l'indexation ?**\n\n"
                    "Cette action videra définitivement la base vectorielle et la base lexicale.",
                    elem_classes=["indexing-title"],
                )
                with gr.Row():
                    confirm_delete_button = gr.Button("Confirmer", variant="stop")
                    cancel_delete_button = gr.Button("Annuler", variant="secondary")

        search_directory_event = open_directory_button.click(
            fn=choose_search_directory,
            outputs=[
                directory_state,
                selected_directory_label,
                indexing_modal,
                indexing_elapsed,
                indexing_title,
                indexing_spinner,
            ],
            show_progress="hidden",
        )
        setup_directory_event = setup_directory_button.click(
            fn=choose_initial_directory,
            outputs=[
                setup_status,
                setup_panel,
                search_panel,
                directory_state,
                selected_directory_label,
                indexing_modal,
                indexing_elapsed,
                indexing_title,
                indexing_spinner,
            ],
            show_progress="hidden",
        )
        rebuild_db_event = rebuild_db_button.click(
            fn=rebuild_database_ui,
            inputs=[directory_state],
            outputs=[
                rebuild_status,
                directory_state,
                selected_directory_label,
                rebuild_db_button,
                indexing_modal,
                indexing_elapsed,
                indexing_title,
                indexing_spinner,
            ],
            show_progress="hidden",
        )
        cancel_indexing_button.click(
            fn=cancel_indexing,
            outputs=[setup_status, indexing_modal],
            cancels=[search_directory_event, setup_directory_event, rebuild_db_event],
            show_progress="hidden",
        ).then(
            fn=lambda: gr.update(interactive=True),
            outputs=[rebuild_db_button],
            show_progress="hidden",
        )
        delete_db_button.click(
            fn=lambda: gr.update(visible=True),
            outputs=[confirm_delete_modal],
            show_progress="hidden",
        )
        cancel_delete_button.click(
            fn=lambda: gr.update(visible=False),
            outputs=[confirm_delete_modal],
            show_progress="hidden",
        )
        confirm_delete_button.click(
            fn=delete_database_ui,
            outputs=[
                directory_state,
                selected_directory_label,
                results_output,
                rebuild_status,
                confirm_delete_modal,
            ],
            show_progress="hidden",
        )
        demo.load(fn=check_ollama_servers_ui, show_progress="hidden")
    return demo


# =====================================================================
# Sélection de Dossier, Indexation & Modales
# =====================================================================


async def index_selected_folder(folder_path: str | None):
    if not folder_path:
        raise IndexingError("Sélectionnez un dossier contenant des documents.")

    directory = Path(folder_path).expanduser()
    if not directory.is_dir():
        raise IndexingError("Le chemin sélectionné n'est pas un dossier valide.")

    start_time = time.perf_counter()
    indexed_chunks = await index_directory_exclusive(directory)
    if indexed_chunks == 0:
        # Un index vide n'est pas un succès : le dossier ne sera pas mémorisé.
        raise IndexingError(_NO_INDEXED_FILES_MESSAGE)

    elapsed = time.perf_counter() - start_time
    selected_directory = _save_selected_directory(directory)
    status = f"Indexation terminée : {indexed_chunks} fragment(s) ajouté(s) en {elapsed:.2f} s."
    gr.Info(status)
    return (
        status,
        gr.update(visible=False),
        gr.update(visible=True),
        selected_directory,
        selected_directory,
    )


async def select_search_directory(folder_path: str, should_index: bool):
    directory = Path(folder_path).expanduser()
    if not directory.is_dir():
        raise IndexingError("Le chemin sélectionné n'est pas un dossier valide.")

    directory = directory.resolve()
    if should_index:
        start_time = time.perf_counter()
        indexed_chunks = await index_directory_exclusive(directory)
        if indexed_chunks == 0:
            # Ne pas changer le filtre si aucun document n'a été indexé.
            raise IndexingError(_NO_INDEXED_FILES_MESSAGE)
        elapsed = time.perf_counter() - start_time
        status = (
            f"{indexed_chunks} fragment(s) indexé(s) depuis ce dossier en {elapsed:.2f} s. "
            "Seuls les formats pris en charge sont indexés."
        )
    else:
        status = "Dossier sélectionné pour limiter la recherche sans indexer."

    selected_directory = _save_selected_directory(directory)
    gr.Info(status)
    return selected_directory, selected_directory


def _indexing_error_message(error: Exception) -> str:
    # L'erreur reste visible dans le popup et les détails inattendus sont consignés.
    if isinstance(error, IndexingError):
        logger.warning("Indexation impossible : %s", error)
        details = str(error)
    else:
        logger.exception("Une erreur est survenue pendant l'indexation.")
        details = str(error).strip() or type(error).__name__
    return (
        f"**Indexation impossible**\n\n{escape(details)}"
        "\n\nCliquez sur **Annuler** pour fermer cette fenêtre."
    )


def _ask_native_directory_and_indexing() -> tuple[str | None, bool]:
    import tkinter as tk
    from tkinter import filedialog, messagebox

    root = tk.Tk()
    root.withdraw()
    root.attributes("-topmost", True)
    try:
        folder_path = filedialog.askdirectory(
            parent=root,
            title="Choisir le dossier de départ",
        )
        if not folder_path:
            return None, False

        should_index = messagebox.askyesno(
            "Indexer le dossier ?",
            "Indexer ce dossier remplacera l'index actuel. Seuls les fichiers "
            "aux extensions prises en charge par le projet seront conservés.\n\n"
            "Oui : remplacer l'index avec ce dossier.\n"
            "Non : utiliser le dossier uniquement comme filtre de recherche.",
            parent=root,
        )
        return folder_path, should_index
    finally:
        root.destroy()


async def choose_search_directory():
    folder_path, should_index = await asyncio.to_thread(
        _ask_native_directory_and_indexing
    )
    if not folder_path:
        yield (
            gr.update(),
            gr.update(),
            gr.update(visible=False),
            gr.update(),
            gr.update(),
            gr.update(),
        )
        return

    if not should_index:
        try:
            selected_directory, directory_label = await select_search_directory(
                folder_path, should_index
            )
        except Exception as exc:
            gr.Warning(str(exc))
            yield (
                gr.update(),
                gr.update(),
                gr.update(visible=False),
                gr.update(),
                gr.update(),
                gr.update(),
            )
            return
        yield (
            selected_directory,
            directory_label,
            gr.update(visible=False),
            gr.update(),
            gr.update(),
            gr.update(),
        )
        return

    start_time = time.perf_counter()
    yield (
        gr.update(),
        gr.update(),
        gr.update(visible=True),
        "Indexation en cours : 0 s",
        "Indexation des fichiers en cours...",
        gr.update(visible=True),
    )
    # La tâche séparée laisse le callback actualiser le chrono pendant l'indexation.
    indexing_task = asyncio.create_task(
        select_search_directory(folder_path, should_index)
    )
    try:
        while not indexing_task.done():
            await asyncio.wait((indexing_task,), timeout=1.0)
            if not indexing_task.done():
                elapsed_seconds = time.perf_counter() - start_time
                yield (
                    gr.update(),
                    gr.update(),
                    gr.update(visible=True),
                    f"Indexation en cours : {elapsed_seconds:.0f} s",
                    gr.update(),
                    gr.update(visible=True),
                )
        selected_directory, directory_label = await indexing_task
    except Exception as exc:
        elapsed_seconds = time.perf_counter() - start_time
        dir_state_update, dir_label_update = _directory_reset_if_empty()
        yield (
            dir_state_update,
            dir_label_update,
            gr.update(visible=True),
            f"Temps écoulé : {elapsed_seconds:.2f} s",
            _indexing_error_message(exc),
            gr.update(visible=False),
        )
        return
    finally:
        if not indexing_task.done():
            # L'annulation du callback Gradio doit arrêter la tâche d'indexation aussi.
            indexing_task.cancel()
            await asyncio.gather(indexing_task, return_exceptions=True)

    elapsed_seconds = time.perf_counter() - start_time
    yield (
        selected_directory,
        directory_label,
        gr.update(visible=False),
        f"Temps d'indexation : {elapsed_seconds:.2f} s",
        "Indexation des fichiers en cours...",
        gr.update(visible=True),
    )


async def choose_initial_directory():
    folder_path, should_index = await asyncio.to_thread(
        _ask_native_directory_and_indexing
    )
    if not folder_path:
        yield (
            "Sélection de dossier annulée.",
            gr.update(visible=True),
            gr.update(visible=False),
            gr.update(),
            gr.update(),
            gr.update(visible=False),
            gr.update(),
            "Indexation des fichiers en cours...",
            gr.update(visible=True),
        )
        return
    if not should_index:
        yield (
            "Indexation annulée. Confirmez l'indexation pour créer la base de données.",
            gr.update(visible=True),
            gr.update(visible=False),
            gr.update(),
            gr.update(),
            gr.update(visible=False),
            gr.update(),
            "Indexation des fichiers en cours...",
            gr.update(visible=True),
        )
        return

    yield (
        "Indexation en cours...",
        gr.update(visible=True),
        gr.update(visible=False),
        gr.update(),
        gr.update(),
        gr.update(visible=True),
        "Indexation en cours : 0 s",
        "Indexation des fichiers en cours...",
        gr.update(visible=True),
    )
    start_time = time.perf_counter()
    # Le callback peut ainsi actualiser le chronomètre sans bloquer l'interface.
    indexing_task = asyncio.create_task(index_selected_folder(folder_path))
    try:
        while not indexing_task.done():
            await asyncio.wait((indexing_task,), timeout=1.0)
            if not indexing_task.done():
                elapsed_seconds = time.perf_counter() - start_time
                yield (
                    gr.update(),
                    gr.update(),
                    gr.update(),
                    gr.update(),
                    gr.update(),
                    gr.update(visible=True),
                    f"Indexation en cours : {elapsed_seconds:.0f} s",
                    gr.update(),
                    gr.update(visible=True),
                )
        result = await indexing_task
    except Exception as exc:
        elapsed_seconds = time.perf_counter() - start_time
        yield (
            "Indexation impossible. Consultez le message dans la fenêtre.",
            gr.update(visible=True),
            gr.update(visible=False),
            gr.update(),
            gr.update(),
            gr.update(visible=True),
            f"Temps écoulé : {elapsed_seconds:.2f} s",
            _indexing_error_message(exc),
            gr.update(visible=False),
        )
        return
    finally:
        if not indexing_task.done():
            # L'annulation du callback Gradio doit arrêter la tâche d'indexation aussi.
            indexing_task.cancel()
            await asyncio.gather(indexing_task, return_exceptions=True)

    elapsed_seconds = time.perf_counter() - start_time
    yield (
        *result,
        gr.update(visible=False),
        f"Temps d'indexation : {elapsed_seconds:.2f} s",
        "Indexation des fichiers en cours...",
        gr.update(visible=True),
    )


def cancel_indexing():
    return "Indexation annulée.", gr.update(visible=False)


# =====================================================================
# Point d'Entrée & Lancement
# =====================================================================


def __getattr__(name: str):
    """Permet l'accès paresseux à l'interface pour éviter de l'instancier à l'import."""
    if name == "interface":
        return create_interface()
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")


if __name__ == "__main__":
    # Pré-chargement des bases au démarrage pour éviter tout freeze au 1er clic
    startup_warning = None
    try:
        from recherche_fichiers.service.core import (
            _get_lexical_store,
            _get_vector_store,
        )

        _get_vector_store()
        _get_lexical_store()
    except Exception as exc:
        startup_warning = f"Pré-chargement des bases impossible : {exc}"
        print(f"[AVERTISSEMENT] {startup_warning}", flush=True)
    is_frozen = getattr(sys, "frozen", False)
    app = create_interface(startup_warning=startup_warning)
    app.queue().launch(debug=not is_frozen, inbrowser=is_frozen, css=RESPONSIVE_CSS)
