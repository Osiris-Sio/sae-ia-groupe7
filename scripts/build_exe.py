"""
scripts/build_exe.py

Génère une version exécutable Windows (`dist/RechercheFichiers/RechercheFichiers.exe`) via PyInstaller.
Usage : py -3.11 scripts/build_exe.py
"""

from __future__ import annotations

import os
from pathlib import Path
import shutil
import subprocess
import sys


# Modules lourds ou optionnels jamais utilisés par l'application
EXCLUDED_MODULES = (
    "scipy",
    "matplotlib",
    "contourpy",
    "kiwisolver",
    "fontTools",
    "pypdfium2",
    "pypdfium2_raw",
    "hf_xet",
    "bcrypt",
    "watchfiles",
    "tornado",
    "aiohttp",
    "kubernetes",
    "pypdf",
    "playwright",
    "pygments",
    "traitlets",
    "setuptools",
    "torch",
    "torchvision",
    "torchaudio",
    "tensorflow",
    "tensorboard",
    "jupyter",
    "notebook",
    "IPython",
    "pytest",
)


def _prune_unused_gradio_assets(dist_dir: Path) -> None:
    """Supprime les ressources Gradio non utilisées (exemples média, tests, ffmpeg wasm)."""
    gradio_internal = dist_dir / "_internal" / "gradio"
    if not gradio_internal.is_dir():
        return
    for rel in ("media_assets", "test_data", "cli", "CHANGELOG.md"):
        target = gradio_internal / rel
        if target.is_dir():
            shutil.rmtree(target, ignore_errors=True)
        elif target.is_file():
            target.unlink(missing_ok=True)
    for cache_dir in gradio_internal.rglob("__pycache__"):
        shutil.rmtree(cache_dir, ignore_errors=True)
    for wasm_file in gradio_internal.rglob("ffmpeg-core.wasm"):
        wasm_file.unlink(missing_ok=True)


def main() -> int:
    import gradio

    root_dir = Path(__file__).resolve().parent.parent
    entry_point = root_dir / "src" / "recherche_fichiers" / "ui_gradio.py"
    gradio_dir = Path(gradio.__file__).resolve().parent

    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onedir",  # Génère un dossier dist/RechercheFichiers/ (démarrage rapide sans décompression)
        "--name",
        "RechercheFichiers",
        "--paths",
        str(root_dir / "src"),
        # Gradio lit ses propres fichiers .py et templates HTML/JS à l'exécution
        "--add-data",
        f"{gradio_dir}{os.pathsep}gradio",
        "--collect-data",
        "gradio_client",
        "--collect-data",
        "safehttpx",
        "--collect-data",
        "groovy",
        # ChromaDB : schémas JSON + bindings Rust natifs sans embarquer les modules serveur/CLI
        "--collect-data",
        "chromadb",
        "--collect-binaries",
        "chromadb_rust_bindings",
        "--hidden-import",
        "chromadb.api.rust",
        "--hidden-import",
        "chromadb.telemetry.product.posthog",
        # Imports dynamiques (chargés à la demande selon les formats de fichiers ou la config)
        "--hidden-import",
        "pdfplumber",
        "--hidden-import",
        "docx",
        "--hidden-import",
        "pandas",
        "--hidden-import",
        "openpyxl",
        "--hidden-import",
        "markdown_it",
        "--hidden-import",
        "pydantic_settings",
    ]
    # Exclut les bibliothèques lourdes/optionnelles non utilisées pour alléger _internal/
    for mod in EXCLUDED_MODULES:
        cmd.extend(["--exclude-module", mod])
    cmd.append(str(entry_point))

    print("Construction de dist/RechercheFichiers/RechercheFichiers.exe ...")
    result = subprocess.run(cmd, cwd=root_dir)
    if result.returncode == 0:
        dist_dir = root_dir / "dist" / "RechercheFichiers"
        _prune_unused_gradio_assets(dist_dir)
        exe_path = dist_dir / "RechercheFichiers.exe"
        print(f"\n[OK] Exécutable prêt : {exe_path}")
    return result.returncode


if __name__ == "__main__":
    sys.exit(main())
