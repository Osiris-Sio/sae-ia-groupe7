# 🧭 Fiche de Décisions du Projet (Architecture & Choix Techniques)

> **Projet SAE S5 - Application IA** | BUT Informatique (3ᵉ année)  
> **Groupe 7** : Louis AMEDRO, Noé COLIN, Valentin MINNEBO

Ce document synthétise les choix techniques, produit et organisationnels retenus tout au long du développement, face aux alternatives envisagées.

---

## 1. Intelligence Artificielle & Modèles Ollama

| Sujet                        | Choix retenu                                                                  | Alternative envisagée                                                           | Pourquoi ce choix ?                                                                                                                                                                                                                                                                                                                      |
| :--------------------------- | :---------------------------------------------------------------------------- | :------------------------------------------------------------------------------ | :--------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Modèle LLM par défaut**    | `gemma2:2b` (`config.py`, `.env`)                                             | `gemma4:12b` (cahier des charges) ou `gemma4:26b` / `llama3.2:3b` (serveur IUT) | Sur un PC standard CPU, `gemma2:2b` (~1,6 Go) tient en mémoire et génère une réponse fiable sans dépasser les délais (`~68 s` avec la recherche hybride sur `data/demo/`), alors que des modèles beaucoup plus lourds provoquent des timeouts ou nécessitent une grosse VRAM. Le changement de modèle reste immédiat via `.env` ou l'UI. |
| **Modèle d'embedding**       | `embeddinggemma` (`EMBEDDING_DIM=768`)                                        | Modèles plus lourds (ex. `1024` dimensions)                                     | Rapide en local (~622 Mo) pour indexer un corpus multi-formats (`~74 s` pour 107 fragments sur `data/demo/`) tout en conservant une bonne qualité sémantique. Comme ChromaDB impose une dimension fixe par collection, modifier `EMBEDDING_MODEL` ou `EMBEDDING_DIM` déclenche une alerte demandant la reconstruction de la base.        |
| **URLs Ollama séparées**     | `OLLAMA_URL` + `OLLAMA_EMBEDDING_URL` / `OLLAMA_LLM_URL` optionnelles         | Une seule URL Ollama globale                                                    | Permet de faire tourner les embeddings rapidement en local (`http://localhost:11434`) tout en déportant uniquement l'inférence LLM vers un serveur plus puissant (ex. serveur de l'IUT), ou inversement.                                                                                                                                 |
| **Synthèse LLM optionnelle** | Case **Activer les descriptions et la synthèse IA (LLM)** décochée par défaut | Génération LLM systématique à chaque recherche                                  | La recherche pure (lexicale / vectorielle / hybride) répond en ~0,5 s (ou < 2 ms en lexical pur), alors que la synthèse LLM prend plusieurs dizaines de secondes sur CPU. L'utilisateur garde une recherche instantanée par défaut et active l'IA générative à la demande.                                                               |

---

## 2. Moteur de Recherche, Découpage & Stockage

| Sujet | Choix retenu | Alternative envisagée | Pourquoi ce choix ? |
| :--- | :--- | :--- | :--- |
| **Recherche hybride (RRF)** | **SQLite FTS5 (BM25)** + **ChromaDB** fusionnés par **Reciprocal Rank Fusion** (`rrf_k = 60`, `1 / (60 + rang)`) | Recherche uniquement vectorielle, uniquement mots-clés, ou somme pondérée des scores bruts | Le lexical excelle sur les mots exacts et le code mais échoue sur les synonymes ; le vectoriel comprend le sens mais peut être imprécis sur des termes techniques exacts. RRF combine leurs classements sans avoir à normaliser deux échelles incompatibles (score BM25 négatif vs distance cosinus ChromaDB). |
| **Affichage comparatif 3 modes** | **Hybride**, **Vectoriel** et **Lexical** sélectionnables et affichés en parallèle | Mode hybride unique caché derrière une barre de recherche simple | Répond directement au besoin pédagogique et métier de la SAE : comparer concrètement les limites de chaque approche sur la même requête et les mêmes documents. |
| **Granularité par passage (`chunk`)** | Découpage (`CHUNK_SIZE=500`, `CHUNK_OVERLAP=50`) et affichage par fragment avec `<mark>` | Indexer un document complet sans découpage, ou n'afficher qu'une ligne par fichier | Permet de pointer exactement vers le paragraphe utile sans obliger l'utilisateur à ouvrir un long document, tout en conservant le contexte aux coupures grâce au recouvrement de 50 caractères. |
| **Synchronisation inter-moteurs** | `chunk_id` identique (`{document_id}_{chunk_index}`) dans ChromaDB et SQLite FTS5 | Identifiants indépendants par base | Permet de dédupliquer et fusionner instantanément les passages retournés par les deux moteurs en mode hybride, et de remplacer proprement un document dans les deux bases lors d'une réindexation. |
| **Un dossier actif à la fois** | `index_directory_exclusive()` vide les deux bases avant de réindexer un nouveau dossier (sauf si l'utilisateur répond **Non** pour filtrer un sous-dossier) | Accumulation infinie de dossiers successifs dans les mêmes bases | Évite les résultats fantômes provenant d'anciens tests, garantit la cohérence de **Dossier de départ** et simplifie l'action **Reconstruire la base de données**. |

---

## 3. Formats Documentaires & Parsing

| Sujet | Choix retenu | Alternative envisagée | Pourquoi ce choix ? |
| :--- | :--- | :--- | :--- |
| **8 formats pris en charge** | `.txt`, `.nb`, `.md`, `.pdf`, `.docx`, `.csv`, `.xml`, `.xlsx` | Limiter au texte/PDF ou ajouter des dépendances propriétaires | Couvre les documents bureautiques, de cours et scientifiques utilisés à l'IUT avec des bibliothèques Python autonomes (`pdfplumber`, `python-docx`, `pandas`, `xml.etree.ElementTree`, `openpyxl`). |
| **Lecture des `.nb` en UTF-8** | Lecture texte directe (`read_text_file`) | Dépendre d'un noyau ou parseur Wolfram Mathematica | Les notebooks `.nb` peuvent être lus en texte brut UTF-8 sans installer de logiciel tiers payant ni dépendance lourde, tout en ignorant proprement les caractères invalides (`errors="ignore"`). |
| **Tolérance aux fichiers cassés** | Journalisation + saut du fichier vide/corrompu sans bloquer le lot | Interrompre toute l'indexation à la première erreur de fichier | Un PDF corrompu ou un fichier vide dans un dossier réel ne doit pas empêcher l'indexation des autres fichiers valides. |

---

## 4. Interface Web, Ergonomie & Configuration

| Sujet | Choix retenu | Alternative envisagée | Pourquoi ce choix ? |
| :--- | :--- | :--- | :--- |
| **UI Gradio + CSS dédié (`responsive_css.py`)** | Interface Python complète sous **Gradio** | Backend FastAPI + frontend React/Vue séparé | Évite de maintenir deux piles techniques (JS + Python) pendant une SAE courte, facilite l'empaquetage `.exe` en un seul processus et gère nativement la mise en page responsive ainsi que les modales bloquantes à voile sombre. |
| **Configuration centralisée (`pydantic-settings`)** | Fichier `.env` auto-créé au lancement (hors tests) + panneau **Paramètres (.env)** dans l'UI | Constantes en dur dans le code ou édition manuelle obligatoire d'un `.env` | Évite toute fuite d'IP interne dans le dépôt, permet à un utilisateur non technique de régler les paramètres sans terminal (avec réinitialisation par défaut et ping Ollama automatique), et isole les 160 tests du `.env` local (`Settings(_env_file=None)`). |
| **Sécurité UX des filtres & actions longues** | Bouton **Annuler** pendant recherche/indexation, modale de confirmation de suppression, blocage si 0 extension cochée ou `SUPPORTED_FORMATS` vide | Laisser les traitements tourner sans interruption ou réinitialiser silencieusement | Évite les doubles clics, les suppressions accidentelles de base et les comportements trompeurs en démonstration. |

---

## 5. Packaging, Tests & Périmètre Soutenance

| Sujet                                                        | Choix retenu                                                                                                                                 | Alternative envisagée                                                                  | Pourquoi ce choix ?                                                                                                                                                                                                                                   |
| :----------------------------------------------------------- | :------------------------------------------------------------------------------------------------------------------------------------------- | :------------------------------------------------------------------------------------- | :---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Build `.exe` en `--onedir` + exclusions (`build_exe.py`)** | Dossier `dist/RechercheFichiers/` distribué en `.zip` via **GitHub Releases** avec `EXCLUDED_MODULES` (`torch`, `scipy`, `matplotlib`, etc.) | Imposer Python + `pip install` à l'utilisateur, ou générer un `--onefile` monolithique | `--onedir` démarre rapidement sans décompresser toute l'archive dans un dossier temporaire à chaque lancement ; l'exclusion des paquets inutilisés allège nettement `_internal/` ; **GitHub Releases** évite de pousser ~240 Mo de binaires dans Git. |
| **CI `windows-latest` & tests sans Ollama**                  | 160 tests unitaires/intégration mockés + scripts `verify.py` / `verify.ps1` + tests live dédiés                                              | Dépendre d'un serveur Ollama actif sur GitHub Actions                                  | Les runners GitHub gratuits n'ont ni Ollama ni GPU : la CI valide syntaxe, anti-fuite de bases locales et non-régression en ~4 s sur l'OS cible réel (Windows), complétée par des tests manuels/Chrome avec Ollama réel.                              |
| **Gel fonctionnel avant soutenance (Sprint 5)**              | Arrêt sur une base stable sans **VLM (`qwen3-vl`)** ni **export d'un fichier regroupant les thèmes**                                         | Ajouter le VLM et l'export thématique à la dernière minute au risque de régressions    | Compte tenu de l'échéance de l'IUT, le choix a été de fiabiliser l'existant (160 tests au vert, `.exe` autonome, vérification Chrome en direct et documentation à jour) plutôt que d'introduire des fonctionnalités non stabilisées pour le jour J.   |
