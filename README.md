# 🔍 Moteur de Recherche Documentaire Hybride (Lexical & Sémantique)

> **SAE S5 - Application IA** | BUT Informatique (3ᵉ année, 2026 - 2027)  
> **IUT de Calais - Université du Littoral Côte d'Opale**

---

## 👥 Équipe & Encadrement

- **Étudiants (TPC) :**
  - Louis AMEDRO (_Osiris Sio_) - Responsable
  - Noé COLIN (_Kiizer861_)
  - Valentin MINNEBO (_Jonedeuf_)
- **Enseignants référents :**
  - M. COZOT
  - Mme PACOU

---

## 📌 Présentation & Objectifs

Ce projet permet de retrouver des informations directement **au cœur des documents** (`.pdf`, `.docx`, `.md`, `.txt`, `.nb`, `.csv`, `.xml`, `.xlsx`), puis d'en générer une synthèse structurée et sourcée via un modèle de langage (LLM).

Les fichiers `.nb` sont lus comme du texte UTF-8, les fichiers `.xml` sont parcourus pour en extraire les textes, et les classeurs `.xlsx` sont lus sur toutes leurs feuilles.

Chaque méthode de recherche a ses forces et ses limites :

- **Recherche par mots-clés (lexicale) :** très rapide pour trouver un mot exact, mais ne comprend pas les synonymes ni les phrases naturelles.
- **Recherche par le sens (sémantique avec IA) :** comprend le sens général de la question, mais peut manquer de précision sur du code ou des termes très précis.

**Le but du projet :** combiner les deux approches et comparer leurs résultats en direct dans une interface web simple (**Gradio**).

---

## 📘 Guide utilisateur

Pour apprendre à utiliser l'application facilement et rapidement, consulter le **[Guide utilisateur](docs/guide_utilisateur.md)**.

---

## 🌐 Explorer le Projet en Ligne

Vous pouvez inspecter, visualiser et explorer l'intégralité de ce dépôt via ces outils en ligne :

- 📖 **[Documentation en ligne (GitHub Pages)](https://osiris-sio.github.io/sae-ia-groupe7/)** : Consulter la documentation complète du projet et le suivi des sprints.
- 🎬 **[Vidéo de démonstration (YouTube)](https://youtu.be/denyC4Rr6BI?si=J7kgfNYb0lhNs14Y)** : Découvrir l'application en action.
- 🖼️ **[Poster du projet (PDF)](https://github.com/Osiris-Sio/sae-ia-groupe7/blob/main/docs/groupe7_Poster-SAE-IA.pdf)** : Consulter le poster de présentation réalisé durant le projet (le 12/11/2026).
- 📦 **[GitIngest](https://gitingest.com/Osiris-Sio/sae-ia-groupe7)** : Analyser et formater l'intégralité du code pour les LLM / IA.
- 💻 **[GitHub1s](https://github1s.com/Osiris-Sio/sae-ia-groupe7)** : Parcourir le code dans un éditeur VS Code directement dans votre navigateur.
- 📊 **[GitDiagram](https://gitdiagram.com/osiris-sio/sae-ia-groupe7)** : Visualiser interactivement l'architecture du projet sous forme de diagramme.

---

## 🗺️ État d'Avancement des Sprints

- 🟢 **Sprint 0 (Organisation & Cadrage) :** Cahier des charges, architecture du code et planning validés.
- 🟢 **Sprint 1 (Socle Ollama & Premier Pipeline Vectoriel) :**
  - Connexion locale à Ollama (`base.py`, `embedding.py`, `llm.py`).
  - Transformation du texte en vecteurs avec **EmbeddingGemma**.
  - Sauvegarde et recherche des vecteurs avec **ChromaDB** (`storage/base.py`).
  - Découpage et recherche dans les fichiers texte (`service/core.py`).
  - Interface graphique dans le navigateur (**Gradio**).
  - Fichiers d'exemple pour tester (`data/demo/`).
  - **66 tests automatiques** initiaux.
- 🟢 **Sprint 2 (Index Lexical & Extraction Multi-formats) :**
  - Indexation lexicale avec **SQLite FTS5** et scoring **BM25** (`storage/base.py`).
  - Extraction multi-formats : **PDF** (`pdfplumber`), **Word** (`python-docx`), **CSV** (`pandas`), en plus de `.txt` et `.md` (`service/utils.py`).
  - Synchronisation stricte des `chunk_id` entre ChromaDB et SQLite (`service/core.py`).
  - Moteur de recherche unifié `search_mixed()` avec 3 modes (Vectoriel, Lexical, Hybride avec algorithme RRF).
  - Sélection multiple des modes de recherche dans l'interface Gradio (`ui_gradio.py`), avec affichage vertical des seuls modes sélectionnés.
  - Dataset de démonstration complet dans `data/demo/` couvrant les 5 formats.
  - **94 tests automatiques** organisés en sous-dossiers.
- 🟢 **Sprint 3 (Synthèse Gemma4, Citations & Interface Comparative) :**
  - Synthèse de documents avec citations des sources (`synthesize()` dans `service/core.py`).
  - Sélection multi-modes dans l'interface Gradio (`ui_gradio.py`), avec affichage comparatif des résultats.
  - Surlignage dynamique des termes recherchés dans les extraits.
  - Option de description/résumé par LLM pour chaque document retourné.
  - Métriques d'inférence en direct (temps d'exécution, débit de génération en tokens/s, scores bruts).
  - **109 tests automatiques** initiaux pour le Sprint 3 (`tests/test_ui_gradio.py`).
- 🟢 **Sprint 4 (Robustesse, Résilience & Modularité) :**
  - Gestion typée des pannes Ollama, timeouts et réponses JSON malformées (`ollama_client/base.py`).
  - Messages d'alerte clairs (`gr.Warning`) et désactivation du bouton pendant le traitement (`ui_gradio.py`).
  - Externalisation complète de la configuration via `pydantic-settings` et `.env` (avec URLs dédiées Embedding / LLM).
  - Tests d'intégration bout-en-bout (`tests/service/test_search.py`) portant la suite à **117 tests automatiques**.
- 🟡 **Sprint 5 (Partiel — limité par la deadline de l'IUT) :**
  - Jeu de données `data/demo/` finalisé et anonymisé (`maths/` et `informatique/`, 2 fichiers concrets par format sur les 8 formats supportés).
  - Prise en charge complète des formats `.nb`, `.xml` et `.xlsx` (US 1.5.7).
  - Filtrage combiné par extension et dossier de départ (US 1.5.2) et interface Gradio responsive via `responsive_css.py` (US 1.5.3).
  - Gestion directe dans l'interface des paramètres `.env` (sauvegarde, réinitialisation, alerte de reconstruction), reconstruction et suppression de la base + annulation de recherche/indexation, et vérification automatique de connexion aux serveurs Ollama (US 1.5.6).
  - Création automatique d'un `.env` local par défaut au démarrage s'il est absent, et génération d'un exécutable Windows autonome `.exe` allégé via `scripts/build_exe.py` (US 1.5.4).
  - **160 tests automatiques** au total et guide utilisateur (`docs/guide_utilisateur.md`).
  - ⚠️ **Fonctionnalités non ajoutées faute de temps (deadline de l'IUT) :** pour garantir une application stable pour la soutenance, nous n'avons pas pu ajouter davantage de fonctionnalités, notamment le **VLM** (analyse d'images / PDF scannés avec `qwen3-vl`) ni la **génération d'un fichier regroupant les documents par thème** (évoquée dans le cahier des charges).

---

## 🚀 Démarrage Rapide (En 3 étapes)

👉 Pour une utilisation pas à pas sans terminal, consultez le **[Guide Utilisateur](docs/guide_utilisateur.md)**.

### 1. Prérequis

> ⚠️ **Environnement testé :** Le projet a été développé et testé uniquement sous **Windows 11** (avec PowerShell). Nous n'avons pas testé sur d'autres systèmes (Linux, macOS, etc.).

- Système : **Windows 11**.
- Avoir **Python 3.11** installé.
- Avoir **[Ollama](https://ollama.com/)** installé et lancé.

Téléchargez les modèles d'IA nécessaires :

```bash
ollama pull embeddinggemma

ollama pull gemma2:2b
```

### 2. Installer les dépendances

Dans votre terminal PowerShell, lancez simplement :

```powershell
py -3.11 -m pip install -r requirements.txt
```

### 3. Lancer l'application

```powershell
# Attention, tout doit être effacé avant de lancer l'indexation
Remove-Item -Recurse -Force data/chroma, data/lexical.db
```

```powershell
# Étape A : Analyser les fichiers d'exemple (indexation simultanée ChromaDB & SQLite)
py -3.11 src/recherche_fichiers/service/core.py data/demo

# Étape B : Ouvrir l'application web
py -3.11 src/recherche_fichiers/ui_gradio.py
```

L'application s'ouvre dans votre navigateur à l'adresse : **http://127.0.0.1:7860**. Vous pouvez y sélectionner un ou plusieurs modes (**Hybride**, **Vectoriel** et/ou **Lexical**) pour comparer leurs résultats, avec surlignage des termes, descriptions LLM et annulation en direct. Un fichier `.env` local par défaut est créé automatiquement s'il n'existe pas encore.

### 📦 Télécharger ou générer la version exécutable (`.exe`)

- **Pour l'utilisateur final (sans Python ni terminal) :** téléchargez la dernière archive `.zip` depuis **[GitHub Releases](https://github.com/Osiris-Sio/sae-ia-groupe7/releases)**, décompressez-la puis double-cliquez sur `RechercheFichiers.exe`.
- **Pour les développeurs (recompiler depuis les sources) :**

```powershell
py -3.11 scripts/build_exe.py
```

Lancez ensuite `dist/RechercheFichiers/RechercheFichiers.exe` (en copiant le dossier complet `dist/RechercheFichiers/` pour le partager).

---

## 🧪 Lancer les Tests

Les tests vérifient automatiquement le code en quelques secondes, sans avoir besoin d'allumer Ollama (ils restent isolés du `.env` local) :

```powershell
# Lancer tous les tests (160 tests unitaires et d'intégration)
py -3.11 -m unittest discover tests
```

Pour tester une partie précise :

```powershell
# Module Interface Gradio (surlignage, formatage, recherche)
py -3.11 tests/test_ui_gradio.py

# Module Ollama (connexion, embeddings, LLM, synthèse)
py -3.11 tests/ollama/test_ollama.py
py -3.11 tests/ollama/test_embedding.py
py -3.11 tests/ollama/test_llm.py

# Module Stockage (ChromaDB vectoriel & SQLite FTS5 lexical)
py -3.11 tests/storage/test_vector_store.py
py -3.11 tests/storage/test_lexical_store.py

# Module Service & Intégration (Core, parsing multi-formats, recherche hybride, synthèse)
py -3.11 tests/service/test_core.py
py -3.11 tests/service/test_utils.py
py -3.11 tests/service/test_search.py
```

### 🔄 Intégration Continue (CI/CD)

Le projet intègre un pipeline CI/CD complet (automatique et manuel) :

- **Automatique sur GitHub Actions (`.github/workflows/ci.yml`) :**
  - Se déclenche automatiquement à chaque **Push** et **Pull Request** vers les branches `main` et `dev`.
  - Exécute les 160 tests, contrôle la syntaxe et s'assure qu'aucun fichier sensible (bases SQLite/Chroma) n'est commité, sous environnement officiel Windows (`windows-latest` avec PowerShell).
  - Déclenchable également manuellement depuis l'onglet **Actions** de GitHub (_Run workflow_).
- **Manuelle en local avant commit (`scripts/verify.ps1`) :**
  - Exécutez simplement avant de commiter pour tout valider en 1 seconde :
    ```powershell
    .\scripts\verify.ps1
    # ou : py -3.11 scripts/verify.py
    ```
  - _(Optionnel)_ Pour bloquer automatiquement tout commit en cas d'erreur de test, installez le hook Git :
    ```powershell
    .\scripts\install_hook.ps1
    ```

👉 Pour consulter le détail des normes de code, de la stratégie de test et de la CI/CD, voir le guide **[docs/development_quality.md](docs/development_quality.md)**.

---

## 📁 Architecture du Projet

👉 Pour voir le schéma complet et le fonctionnement détaillé du code, consultez le fichier **[architecture.md](architecture.md)** (et la **[fiche de décisions du projet](docs/decisions.md)** pour le détail des choix techniques).

```text
sae-ia-groupe7/
├── .github/
│   └── workflows/
│       └── ci.yml           # Pipeline CI/CD GitHub Actions (160 tests auto sur PR et push)
├── data/
│   ├── demo/                # 16 fichiers d'exemple (maths/ & informatique/, 2 par format)
│   ├── chroma/              # Base de données vectorielle ChromaDB
│   └── lexical.db           # Base de données lexicale SQLite FTS5 (BM25)
├── docs/
│   ├── decisions.md           # Fiche de décisions techniques et produit (choix vs alternatives)
│   ├── development_quality.md # Guide de qualité logicielle, normes de code et CI/CD
│   ├── guide_utilisateur.md   # Guide d'utilisation pas à pas pour l'utilisateur final
│   ├── monitoring/          # Suivi officiel des Sprints (sprint-00 à sprint-05)
│   └── troubleshooting.md   # Guide de dépannage et débogage
├── scripts/
│   ├── build_exe.py         # Génère l'exécutable Windows autonome (.exe) via PyInstaller
│   ├── verify.ps1           # Script PowerShell de vérification pré-commit locale
│   ├── verify.py            # Script Python multiplateforme de validation des tests
│   └── install_hook.ps1     # Installe le hook Git pre-commit automatique
├── src/
│   └── recherche_fichiers/
│       ├── config.py        # Réglages généraux (.env auto-créé, URLs, modèles, options)
│       ├── responsive_css.py # Mise en page adaptative et styles
│       ├── ui_gradio.py     # Interface web utilisateur (recherche, filtres, paramètres)
│       ├── service/         # Découpage des textes, parsing, synthèse et recherche
│       │   ├── core.py      # Programme principal (indexation, search_mixed, RRF, synthesize)
│       │   └── utils.py     # Parsers multi-formats, découpage (chunking)
│       ├── storage/         # Sauvegarde et indexation des données
│       │   └── base.py      # VectorStore (ChromaDB) et LexicalStore (SQLite FTS5)
│       └── ollama_client/   # Communication asynchrone avec Ollama
│           ├── base.py      # Client HTTP générique
│           ├── embedding.py # Création des vecteurs (EmbeddingGemma)
│           ├── llm.py       # Fonctions LLM (reformulation, synthèse, thèmes)
│           └── vlm.py       # Modèle vision (prévu pour plus tard)
├── tests/                   # 160 tests automatiques organisés par domaine
│   ├── test_ui_gradio.py    # Tests unitaires de l'interface Gradio et du surlignage
│   ├── ollama/              # Tests unitaires du client Ollama (base, embedding, llm)
│   ├── storage/             # Tests unitaires de VectorStore et LexicalStore
│   └── service/             # Tests unitaires du core, utils et validation de recherche
├── requirements.txt         # Liste des modules Python nécessaires
├── architecture.md          # Explication détaillée de l'architecture
└── README.md
```

---

## ⚙️ Réglages (`config.py`)

La configuration centralisée repose sur `Settings` (`pydantic-settings`) dans `src/recherche_fichiers/config.py`. Les paramètres peuvent être surchargés via des **variables d'environnement** ou un **fichier `.env`** (les chaînes vides `""` sont ignorées pour conserver les valeurs par défaut).

| Paramètre (`Settings`)   | Valeur par défaut                                                  | Description                                                                                   |
| :----------------------- | :----------------------------------------------------------------- | :-------------------------------------------------------------------------------------------- |
| `project_root`           | 3 niveaux au-dessus de `config.py`                                 | Racine du projet                                                                              |
| `data_dir`               | `<project_root>/data`                                              | Dossier de données                                                                            |
| `demo_dir`               | `<data_dir>/demo`                                                  | Dossier des fichiers de démonstration                                                         |
| `chroma_persist_path`    | `<data_dir>/chroma`                                                | Dossier de persistance ChromaDB                                                               |
| `chroma_collection_name` | `"documents"`                                                      | Nom de la collection ChromaDB                                                                 |
| `ollama_url`             | `"http://localhost:11434"`                                         | URL du serveur Ollama par défaut (accepte `OLLAMA_URL` ou `OLLAMA_HOST`)                      |
| `ollama_embedding_url`   | `None` (repli sur `ollama_url`)                                    | URL dédiée pour l'embedding (`OLLAMA_EMBEDDING_URL` ou `EMBEDDING_URL`)                       |
| `ollama_llm_url`         | `None` (repli sur `ollama_url`)                                    | URL dédiée pour le LLM (`OLLAMA_LLM_URL` ou `LLM_URL`)                                        |
| `ollama_timeout`         | `300.0`                                                            | Délai maximal d'attente HTTP Ollama (en secondes)                                             |
| `embedding_model`        | `"embeddinggemma"`                                                 | Modèle d'embeddings vectoriels                                                                |
| `embedding_dim`          | `768`                                                              | Dimension attendue des vecteurs                                                               |
| `llm_model`              | `"gemma2:2b"`                                                      | Modèle LLM pour reformulation, résumés et synthèse                                            |
| `vlm_model`              | `"qwen3-vl"`                                                       | Modèle vision configuré                                                                       |
| `top_k`                  | `5`                                                                | Nombre de résultats retournés par défaut                                                      |
| `similarity_threshold`   | `1.2`                                                              | Seuil de similarité configuré                                                                 |
| `chunk_size`             | `500`                                                              | Taille maximale d'un chunk (en caractères)                                                    |
| `chunk_overlap`          | `50`                                                               | Chevauchement entre deux chunks consécutifs                                                   |
| `supported_formats`      | `{".txt", ".nb", ".md", ".pdf", ".docx", ".csv", ".xml", ".xlsx"}` | Extensions prises en charge par défaut ; personnalisable avec `SUPPORTED_FORMATS` dans `.env` |

---

## 🤖 Comment changer de modèle d'IA ?

L'application utilise deux types d'intelligence artificielle :

1. **L'IA de recherche (Embedding)** : convertit le texte en vecteurs pour la recherche sémantique (par défaut : `embeddinggemma`).
2. **L'IA de texte (LLM)** : génère les descriptions unitaires et la synthèse globale RAG (par défaut : `gemma2:2b` ou `llama3.2:3b`).

Le changement de modèle se fait en **3 étapes simples** :

### 1. Télécharger le modèle dans Ollama

Dans votre terminal :

```bash
ollama pull gemma4:12b
# ou pour un autre modèle d'embedding :
ollama pull nomic-embed-text
```

### 2. Indiquer le nouveau modèle (au choix)

#### Option A (Recommandée : sans modifier le code)

Définissez la variable d'environnement ou ajoutez-la dans un fichier `.env` avant de lancer l'application :

- **PowerShell (Windows) :**
  ```powershell
  $env:LLM_MODEL = "gemma4:12b"
  ```
- **Bash (Linux / macOS) :**
  ```bash
  export LLM_MODEL="gemma4:12b"
  ```
- **Fichier `.env` :**
  ```bash
  LLM_MODEL=gemma4:12b
  EMBEDDING_MODEL=nomic-embed-text
  ```

#### Option B (Permanente dans le code)

Modifiez la valeur par défaut du champ correspondant dans la classe Settings de src/recherche_fichiers/config.py :

```python
llm_model: str = Field(default="gemma4:12b")
```

### 3. Lancer l'application

```powershell
py -3.11 -m recherche_fichiers.ui_gradio
```

Au démarrage, l'interface affiche instantanément dans le terminal et sous le titre web les modèles actifs réels.

---

### 🌐 Utiliser un serveur Ollama distant (autre machine / GPU / VM)

Pour déléguer l'inférence à un serveur Ollama distant, **ne mettez pas l'URL dans `LLM_MODEL`** (qui ne sert qu'au nom du modèle), mais utilisez **`OLLAMA_URL`** (ou séparez **`OLLAMA_EMBEDDING_URL`** et **`OLLAMA_LLM_URL`** pour par exemple garder l'embedding en local et déporter uniquement le LLM sur un GPU distant) :

- **En PowerShell :**
  ```powershell
  $env:OLLAMA_URL = "http://192.168.1.50:11434"
  $env:LLM_MODEL = "llama3.2:3b"
  ```
- **Dans un fichier `.env` (exemple mixte local + serveur distant) :**
  ```ini
  OLLAMA_EMBEDDING_URL=http://localhost:11434
  OLLAMA_LLM_URL=http://192.168.1.50:11434
  LLM_MODEL=gemma4:26b
  ```
- **Ou dans `src/recherche_fichiers/config.py` (`settings`):**
  ```python
  ollama_url: str = Field(
    default="http://192.168.1.50:11434",
    validation_alias=AliasChoices("OLLAMA_URL", "OLLAMA_HOST"),
  )
  llm_model: str = Field(default="llama3.2:3b")
  ```

> [!NOTE]
> **Et pour les API externes (OpenAI ChatGPT, Google Gemini, Mistral API) ?**
> Le projet utilise le protocole natif d'Ollama (`/api/generate` et `/api/embed`). Pour brancher directement une API tierce commerciale, il suffit d'utiliser une passerelle compatible Ollama (comme _LiteLLM_ ou _vLLM_) qui traduira les requêtes.

> [!IMPORTANT]
> **Cas particulier du modèle d'embedding (`EMBEDDING_MODEL`) :**
> Si vous changez le modèle d'embedding (ex. `nomic-embed-text`), la dimension vectorielle et les représentations changent. Vous devez vider et ré-indexer les documents :
>
> ```powershell
> Remove-Item -Recurse -Force data/chroma, data/lexical.db
> py -3.11 src/recherche_fichiers/service/core.py data/demo
> ```

---

## 🗄️ Moteur Lexical & Version SQLite

Le moteur de recherche par mots-clés s'appuie sur le moteur **SQLite FTS5** intégré à l'environnement Python 3.11 sous Windows 11 :

- **Version SQLite :** `3.45.1`
- **Extension FTS5 :** Compilée nativement dans la bibliothèque standard (`sqlite3`), activant la table virtuelle `chunks_fts`.
- **Scoring de pertinence :** Algorithme probabiliste **BM25** natif SQLite FTS5.
- **Résilience aux requêtes :** Assainissement automatique des caractères de ponctuation (`?`, `!`, `()`, `:`, etc.) pour garantir des recherches stables sans erreur de syntaxe.

---

## 💡 Démonstration Comparative : Lexical vs Vectoriel vs Hybride

Dans l'interface Gradio (`ui_gradio.py`), vous pouvez cocher les modes à comparer en direct :

### Cas 1 : Requête en langage naturel conceptuel (`"modalités d'absence aux examens"`)

- **Mode Lexical (BM25) :** Cherche strictement les termes exacts `"modalités"`, `"absence"` ou `"examens"`. Si un document administratif formule la consigne avec des synonymes (_"Procédure en cas d'empêchement médical lors des épreuves"_), la recherche lexicale peut passer à côté du document (score nul).
- **Mode Vectoriel (Sémantique) :** Analyse le sens profond. Grâce aux représentations vectorielles d'EmbeddingGemma, il retrouve immédiatement les passages traitant des justificatifs médicaux et dispenses d'épreuves, même sans aucun mot-clé identique.
- **Mode Hybride (RRF) :** Grâce à la fusion par rangs réciproques (**RRF** - _Reciprocal Rank Fusion_), les documents combinant pertinence sémantique et vocabulaire commun sont hissés au premier rang.

### Cas 2 : Requête sur un terme technique ou sigle précis (`"SQL"` ou `"TCP"`)

- **Mode Lexical (BM25) :** Redoutablement précis. Les documents `informatique/bdd_sql.txt` ou `informatique/reseaux_tcp_ip.md` remontent instantanément avec une certitude absolue.
- **Mode Vectoriel (Sémantique) :** Peut diluer la recherche en assimilant un sigle très court à des notions informatiques génériques voisines.
- **Mode Hybride (RRF) :** Empêche le "flou" sémantique d'éclipser les fichiers contenant le mot exact.

---

## 📋 Comprendre les Résultats Affichés

L'interface affiche les résultats sous forme de tableau clair sur ordinateur et
les transforme en cartes empilées lorsque la fenêtre devient étroite. Le champ
de recherche et les options s'empilent également pour éviter les débordements.

| Information           | Description                                                                                                                                                                                                                                                                                  |
| :-------------------- | :------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **`Source`**          | Le fichier d'origine (`data/demo/...`).                                                                                                                                                                                                                                                      |
| **`Score`**           | La note de pertinence :<br>• En **Vectoriel** : distance cosinus (plus c'est proche de `0`, plus le sens est proche).<br>• En **Lexical** : score BM25 (plus c'est élevé, plus le mot est important).<br>• En **Hybride** : score RRF combiné (plus c'est élevé, plus le résultat est fort). |
| **`Contenu`**         | L'extrait de texte trouvé, avec surlignage des termes clés de la recherche.                                                                                                                                                                                                                  |
| **`Description LLM`** | _(Optionnel)_ Synthèse unitaire générée par le modèle de langage pour résumer le passage.                                                                                                                                                                                                    |

---

## 🛠️ Dépannage Rapide

| Problème                           | Ce qui se passe                                  | Ce qu'il faut faire                                                |
| :--------------------------------- | :----------------------------------------------- | :----------------------------------------------------------------- |
| `OllamaConnectionError`            | Ollama n'est pas allumé                          | Lancer Ollama sur votre ordinateur ou taper `ollama serve`         |
| `model 'embeddinggemma' not found` | Le modèle n'est pas téléchargé                   | Taper `ollama pull embeddinggemma` dans votre terminal             |
| `ModuleNotFoundError`              | Python ne trouve pas le dossier `src`            | Lancer la commande avec `py -3.11 src/recherche_fichiers/...`      |
| Aucun résultat trouvé              | Les fichiers n'ont pas encore été analysés       | Lancer `py -3.11 src/recherche_fichiers/service/core.py data/demo` |
| Port `7860` déjà utilisé           | L'application tourne déjà dans un autre terminal | Fermer l'autre fenêtre ou changer le numéro de port                |

👉 Pour voir toutes les astuces et solutions détaillées, consultez le **[Guide de Dépannage](docs/troubleshooting.md)**.

---

## 📜 Licence

Ce projet est sous licence **[CC BY-SA 4.0 (Creative Commons Attribution - Partage dans les Mêmes Conditions)](https://creativecommons.org/licenses/by-sa/4.0/)**.
