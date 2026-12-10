"""Configuration centralisée de l'application de recherche sémantique.

Définit l'ensemble des paramètres globaux et valeurs par défaut
(serveur Ollama, modèles IA, stockage ChromaDB, chunking et seuils)
via `pydantic-settings`. Ces paramètres peuvent être surchargés par des
variables d'environnement ou un fichier `.env`.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Annotated, Any

from pydantic import (
    AliasChoices,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# Racine du dépôt (trois niveaux au-dessus de ce fichier)
_DEFAULT_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_ENV_FILE = _DEFAULT_PROJECT_ROOT / ".env"
DEFAULT_SUPPORTED_FORMATS: frozenset[str] = frozenset(
    {".txt", ".md", ".pdf", ".docx", ".csv", ".nb", ".xml", ".xlsx"}
)


class Settings(BaseSettings):
    """Paramètres de configuration chargés depuis l'environnement / `.env`."""

    model_config = SettingsConfigDict(
        env_file=_ENV_FILE if _ENV_FILE.exists() else ".env",
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    # =====================================================================
    # Chemins du Projet & Stockage
    # =====================================================================
    project_root: Path | None = Field(default=_DEFAULT_PROJECT_ROOT)
    data_dir: Path | None = Field(default=None)
    demo_dir: Path | None = Field(default=None)
    chroma_persist_path: str | None = Field(default=None)
    chroma_collection_name: str = Field(default="documents", min_length=1)

    # =====================================================================
    # Serveur Ollama
    # =====================================================================
    ollama_url: str = Field(
        default="http://localhost:11434",
        validation_alias=AliasChoices("OLLAMA_URL", "OLLAMA_HOST"),
    )
    ollama_embedding_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_EMBEDDING_URL", "EMBEDDING_URL"),
    )
    ollama_llm_url: str | None = Field(
        default=None,
        validation_alias=AliasChoices("OLLAMA_LLM_URL", "LLM_URL"),
    )
    ollama_timeout: float = Field(default=300.0, gt=0)

    # =====================================================================
    # Modèles d'Intelligence Artificielle
    # =====================================================================
    embedding_model: str = Field(default="embeddinggemma", min_length=1)
    embedding_dim: int = Field(default=768, gt=0)
    llm_model: str = Field(default="gemma2:2b", min_length=1)
    vlm_model: str = Field(default="qwen3-vl", min_length=1)

    # =====================================================================
    # Paramètres de Recherche
    # =====================================================================
    top_k: int = Field(default=5, ge=1)
    similarity_threshold: float = Field(default=1.2)

    # =====================================================================
    # Paramètres de Découpage (Chunking) & Formats
    # =====================================================================
    chunk_size: int = Field(default=500, gt=0)
    chunk_overlap: int = Field(default=50, ge=0)
    supported_formats: Annotated[set[str], NoDecode] = Field(
        default_factory=lambda: set(DEFAULT_SUPPORTED_FORMATS)
    )

    @field_validator(
        "ollama_url", "ollama_embedding_url", "ollama_llm_url", mode="before"
    )
    @classmethod
    def _validate_ollama_url(cls, value: Any) -> str | None:
        """Exige une URL Ollama commençant par `http://` ou `https://`."""
        if value is None or not str(value).strip():
            return None
        text = str(value).strip().rstrip("/")
        if not text.startswith(("http://", "https://")):
            raise ValueError(
                f"URL Ollama invalide '{value}' : doit commencer par http:// ou https://."
            )
        return text

    @field_validator("supported_formats", mode="before")
    @classmethod
    def _parse_supported_formats(cls, value: Any) -> set[str]:
        """Accepte les formats en JSON ou sous forme de liste séparée par virgules."""
        if value is None or (isinstance(value, str) and not value.strip()):
            return set(DEFAULT_SUPPORTED_FORMATS)
        if isinstance(value, str):
            raw = value.strip()
            items = json.loads(raw) if raw.startswith("[") else raw.split(",")
        else:
            items = value
        formats = {
            f".{s.lstrip('.').lower()}" for item in items if (s := str(item).strip())
        }
        if not formats:
            raise ValueError("SUPPORTED_FORMATS ne peut pas être vide.")
        return formats

    @model_validator(mode="before")
    @classmethod
    def _empty_env_strings_to_none(cls, data: Any) -> Any:
        """Évite qu'une variable d'environnement vide (`""`) écrase un défaut."""
        if isinstance(data, dict):
            return {
                k: (None if isinstance(v, str) and v.strip() == "" else v)
                for k, v in data.items()
            }
        return data

    @model_validator(mode="after")
    def _populate_derived_paths_and_validate(self) -> Settings:
        """Calcule les chemins par défaut et vérifie la cohérence des paramètres."""
        if self.project_root is None:
            self.project_root = _DEFAULT_PROJECT_ROOT
        else:
            self.project_root = Path(self.project_root).expanduser().resolve()

        resolved_data_dir = (
            Path(self.data_dir).expanduser()
            if self.data_dir is not None
            else self.project_root / "data"
        )
        self.data_dir = resolved_data_dir

        if self.demo_dir is None:
            self.demo_dir = resolved_data_dir / "demo"
        else:
            self.demo_dir = Path(self.demo_dir).expanduser()

        if self.chroma_persist_path is None:
            self.chroma_persist_path = str(resolved_data_dir / "chroma")

        if self.chunk_overlap >= self.chunk_size:
            raise ValueError(
                f"chunk_overlap ({self.chunk_overlap}) doit être strictement inférieur "
                f"à chunk_size ({self.chunk_size})."
            )

        return self


try:
    settings = Settings()
except ValidationError as exc:
    raise ValueError(
        "Configuration invalide (vérifiez votre fichier .env ou vos variables d'environnement) :\n"
        f"{exc}"
    ) from exc


def get_env_file_path() -> Path:
    """Retourne le chemin du fichier `.env` actif du projet."""
    root = settings.project_root or _DEFAULT_PROJECT_ROOT
    return Path(root) / ".env"


def _format_env_value(value: Any) -> str:
    """Formate une valeur Python pour l'écriture dans un fichier `.env`."""
    if value is None:
        return ""
    if isinstance(value, (set, frozenset, list, tuple)):
        return json.dumps(sorted(str(item) for item in value))
    return str(value)


def save_env_settings(
    updates: dict[str, Any], env_path: Path | None = None
) -> Settings:
    """Valide, enregistre les paramètres dans `.env` et met à jour `settings` en mémoire."""
    target_path = Path(env_path) if env_path is not None else get_env_file_path()

    # Prépare un dictionnaire complet en fusionnant l'existant avec les modifications
    merged: dict[str, Any] = {
        field_name: getattr(settings, field_name)
        for field_name in Settings.model_fields
    }
    for key, val in updates.items():
        field_key = key.lower()
        if field_key in merged:
            merged[field_key] = val

    # Valide via Pydantic avant toute écriture disque (lève ValidationError/ValueError si invalide)
    validated = Settings.model_validate(merged)

    # Construit les paires CLÉ=VALEUR à écrire dans le fichier .env
    env_updates = {
        key.upper(): _format_env_value(getattr(validated, key.lower()))
        for key in updates
        if key.lower() in Settings.model_fields
    }

    if target_path.exists():
        lines = target_path.read_text(encoding="utf-8").splitlines()
    else:
        example_path = target_path.parent / ".env.example"
        lines = (
            example_path.read_text(encoding="utf-8").splitlines()
            if example_path.exists()
            else []
        )

    written_keys: set[str] = set()
    new_lines: list[str] = []
    for line in lines:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in line:
            key_part = line.split("=", 1)[0].strip().upper()
            if key_part in env_updates:
                new_lines.append(f"{key_part}={env_updates[key_part]}")
                written_keys.add(key_part)
                continue
        new_lines.append(line)

    for key, val in env_updates.items():
        if key not in written_keys:
            new_lines.append(f"{key}={val}")

    target_path.parent.mkdir(parents=True, exist_ok=True)
    target_path.write_text("\n".join(new_lines) + "\n", encoding="utf-8")

    # Met à jour l'instance globale `settings` en place pour effet immédiat
    for field_name in Settings.model_fields:
        setattr(settings, field_name, getattr(validated, field_name))

    return settings
