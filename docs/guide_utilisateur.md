# Guide utilisateur

Cette documentation explique comment utiliser l'application pour rechercher des informations dans des documents.

## 1. Télécharger et lancer l'application (`.exe`)

Aucune installation de Python ni utilisation du terminal n'est nécessaire :

1. Téléchargez la dernière archive `.zip` depuis la page **[GitHub Releases du projet](https://github.com/Osiris-Sio/sae-ia-groupe7/releases)**.
2. **Décompressez** tout le dossier sur votre ordinateur _(conservez `RechercheFichiers.exe` dans le même dossier que `_internal`)_.
3. Assurez-vous qu'**[Ollama](https://ollama.com/)** est installé et lancé avec les modèles téléchargés (`embeddinggemma` et `gemma2:2b`).
4. Double-cliquez sur **`RechercheFichiers.exe`**.
5. Au premier lancement, un fichier `.env` avec les réglages locaux par défaut est créé automatiquement s'il est absent, et votre navigateur s'ouvre sur l'interface.
6. Si un serveur Ollama configuré n'est pas joignable, une alerte s'affiche en haut de l'écran.

> **Installer les modèles IA (une seule fois)** : dans un terminal, exécutez `ollama pull embeddinggemma` puis `ollama pull gemma2:2b`.

> **Si Windows 11 bloque `.exe` (Contrôle intelligent des applications)** : ouvrez **Sécurité Windows** → **Contrôle des applications et du navigateur** → **Paramètres de Contrôle intelligent des applications**, passez sur **Désactivé** (réactivable ensuite sur Windows 11 à jour), puis relancez `RechercheFichiers.exe`.

![Interface générale au lancement](images/01_accueil_interface.png)

## 2. Préparer les documents

L'interface complète reste toujours accessible. Si aucun document n'est encore indexé, **Dossier de départ** affiche **Aucun dossier indexé** :

1. Cliquez sur **Ouvrir un dossier**.
2. Sélectionnez le dossier qui contient vos documents.
3. Répondez **Oui** lorsque l'application demande si elle doit indexer le dossier.
4. Attendez la fin de la préparation (une fenêtre bloquante affiche le temps écoulé. Vous pouvez cliquer sur **Annuler** à tout moment). Une notification indique le nombre de fragments ajoutés et la durée en secondes.

![Sélection d'un dossier et fenêtre d'indexation](images/02_indexation_dossier.png)

Les formats suivants peuvent être utilisés :

- `.txt`
- `.nb`
- `.md`
- `.pdf`
- `.docx`
- `.csv`
- `.xml`
- `.xlsx`

Les fichiers doivent être lisibles. Un fichier vide, corrompu ou protégé peut être ignoré.

## 3. Effectuer une recherche

1. Saisissez votre question ou vos mots-clés dans **Votre recherche**.
2. Choisissez un ou plusieurs modes :
   - **Hybride** : conseillé pour une recherche générale.
   - **Vectoriel** : conseillé pour une question formulée avec des synonymes.
   - **Lexical** : conseillé pour un mot, un sigle ou un terme exact.
3. Cliquez sur **Rechercher**. Pendant le traitement, un bouton **Annuler** apparaît pour interrompre la recherche à tout moment.

Vous pouvez sélectionner plusieurs modes pour comparer les résultats.

### Lire les résultats

Chaque résultat affiche :

- **Source** : le fichier d'origine ;
- **Score brut** : niveau de correspondance donné par le mode choisi ;
- **Contenu** : passage trouvé dans le document.

Les mots de la recherche sont surlignés dans le contenu.

Les scores ne sont pas directement comparables entre les différents modes.

![Résultats de recherche comparative avec surlignage](images/03_recherche_resultats.png)

## 4. Recherche avec aide automatique

L'option **Activer les descriptions et la synthèse IA** peut être cochée avant la recherche.

Elle permet d'obtenir :

- une description courte pour chaque passage ;
- une synthèse générale des meilleurs passages.

Cette option peut rendre la recherche plus longue. Elle peut être laissée décochée pour obtenir les résultats plus rapidement.

![Descriptions et synthèse IA générées par le LLM](images/04_synthese_llm.png)

## 5. Filtrer les résultats

### Filtrer par format

Dans **Extensions**, sélectionnez les formats que vous souhaitez rechercher.

Tous les formats sont sélectionnés par défaut (au moins une extension doit rester cochée pour lancer la recherche).

### Rechercher dans un dossier précis

Cliquez sur **Ouvrir un dossier**, puis répondez **Non** lorsque l'application demande si elle doit indexer le dossier.

Le dossier sera utilisé comme filtre :

- les anciens documents restent disponibles ;
- aucun nouveau document n'est ajouté ;
- seuls les résultats provenant de ce dossier sont affichés.

Pour remplacer les documents préparés par ceux d'un autre dossier, répondez **Oui** à la question d'indexation.

![Filtres par extensions et par dossier de départ](images/05_filtres_extensions_dossier.png)

## 6. Modifier les paramètres

Les paramètres sont disponibles dans **Paramètres (.env) & Base de données**.

Vous pouvez modifier :

- l'adresse du service de traitement ;
- les modèles utilisés ;
- le nombre de résultats ;
- la taille des passages ;
- les formats pris en compte.

Cliquez sur **Enregistrer dans .env** pour conserver les changements (ou sur **Réinitialiser par défaut** pour revenir aux valeurs locales d'origine). Les serveurs Ollama configurés sont aussitôt vérifiés et les formats (`SUPPORTED_FORMATS`) ne peuvent pas être laissés vides.

Après une modification de `EMBEDDING_MODEL`, `EMBEDDING_DIM`, `CHUNK_SIZE`, `CHUNK_OVERLAP` ou `SUPPORTED_FORMATS`, l'application affiche un avertissement rappelant de reconstruire la base de données.

## 7. Reconstruire ou supprimer la base de données

Cette action peut être utile après :

- un changement de modèle ou de découpage (`CHUNK_SIZE` / `CHUNK_OVERLAP`) ;
- un changement de formats pris en charge (`SUPPORTED_FORMATS`) ;
- une modification importante des documents ;
- une erreur de préparation ou une base devenue incohérente.

Dans **Paramètres (.env) & Base de données** :

- **Reconstruire la base de données** : vide puis réindexe le dossier actif sous fenêtre bloquante (chronomètre en direct et bouton **Annuler**).
- **Supprimer l'indexation** : affiche une fenêtre de confirmation (**Confirmer** / **Annuler**) puis vide complètement la base et réinitialise **Dossier de départ** à **Aucun dossier indexé** sans quitter la page.

![Panneau Paramètres (.env) et gestion de la base de données](images/06_parametres_bdd.png)

## 8. Problèmes fréquents

### Aucun résultat n'apparaît

Vérifiez :

- que le dossier a bien été préparé ;
- que les formats souhaités sont cochés ;
- que le dossier de recherche est le bon ;
- que la recherche contient des mots assez précis.

Essayez aussi le mode **Lexical** pour rechercher un mot exact.

### Aucun fichier n'est trouvé

Vérifiez que le dossier contient au moins un format pris en charge et que les fichiers ne sont pas vides.

### La recherche est lente

Essayez de :

- désactiver les descriptions et la synthèse automatique ;
- réduire le nombre de résultats ;
- utiliser une recherche plus courte ;
- sélectionner moins de modes.

### Une erreur apparaît après un changement de modèle

Reconstruisez la base de données depuis l'application.

### La fenêtre ne s'ouvre pas

Vérifiez que :

- le fichier `.exe` est bien présent ;
- les fichiers du programme sont au même endroit ;
- le dossier `_internal` est présent à côté du `.exe` ;
- aucune ancienne fenêtre de l'application n'est encore ouverte.
