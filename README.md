# 9anounAI

Espace de travail juridique tunisien en français. Il permet de relire un contrat de travail, de poser des questions à partir de textes identifiés, puis de préparer un dossier et d’en télécharger la fiche PDF.

## Installation locale sous Windows

Prévoir Python 3.12 ou 3.13 (64 bits), Node.js 22, npm, et Ollama. Exécuter les commandes depuis le dossier qui contient app et frontend. Pour éviter d’écraser une installation existante, le bloc ci-dessous crée une base et un index de démonstration dans .verification.

~~~powershell
git clone https://github.com/Eyaiscoding/9anounAI.git
Set-Location 9anounAI
py -3.13 -m venv .venv
$py = '.\.venv\Scripts\python.exe'
& $py -m pip install -r requirements.txt
$env:PYTHONUTF8 = '1'
$env:OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:OLLAMA_CHAT_MODEL_OVERRIDE = 'qwen3:1.7b'
$env:CHROMADB_PERSIST_DIR = '.verification/chroma'
$env:CHROMA_COLLECTION = 'jury_v2'
$env:PROCESSED_DATA_DIR = '.verification/processed'
$env:SQLITE_PATH = '.verification/jury.db'
$env:API_HOST = '127.0.0.1'
$env:API_PORT = '8000'
$env:API_RELOAD = 'false'
ollama pull qwen3:1.7b
& $py scripts/run_etl.py
& $py scripts/seed_lawyers.py
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run build
& $py run_server.py
~~~

Utilisez les sources locales livrées avec le changement pour tester la version en cours de revue. En Python 3.12, remplacez py -3.13 par py -3.12. Pour personnaliser une installation, copiez .env.example vers .env uniquement si le fichier cible est absent. Les variables de la session PowerShell ont priorité sur .env. Définissez JWT_SECRET_KEY avec une valeur privée propre à l’installation si les sessions doivent survivre au redémarrage. Le serveur local peut utiliser une clé éphémère.

Le premier ETL télécharge l’encodeur ONNX dans %USERPROFILE%\.cache\chroma\onnx_models. Les documents et les requêtes utilisent Chroma DefaultEmbeddingFunction (all-MiniLM-L6-v2) avec distance cosinus. Le classement combine les termes français et la proximité vectorielle. qwen3:1.7b génère les réponses via Ollama dans la configuration de démonstration. qwen3:4b reste configurable, avec des temps d’attente supérieurs sur le portable testé. L’encodeur dense et le modèle de génération sont distincts. L’ancien README attribuait les embeddings à un modèle multilingue SentenceTransformers qui ne servait pas aux appels collection.add et collection.query.

Sur un portable à mémoire limitée, utilisez OLLAMA_MAX_LOADED_MODELS=1 et OLLAMA_NUM_PARALLEL=1 dans le processus Ollama, puis redémarrez-le. La fenêtre du modèle est de 3 072 tokens sur les entrées courtes et peut augmenter pour les textes plus longs. Fermez les applications gourmandes. L’interface peut arrêter l’attente, tandis que l’inférence déjà lancée peut continuer jusqu’à la fin ou jusqu’au délai serveur.

| Destination | URL |
| --- | --- |
| Contrats, questions, avocats, dossier et compte | http://127.0.0.1:8000/app/ |
| Métadonnées API | http://127.0.0.1:8000/ |
| Santé | http://127.0.0.1:8000/api/health |
| Swagger, ReDoc et schéma | http://127.0.0.1:8000/docs · /redoc · /openapi.json |

Développement avec le même serveur FastAPI dans un terminal. Dans un second terminal, exécutez npm.cmd --prefix frontend run dev et ouvrez http://127.0.0.1:5173/app/. API_PROXY_TARGET permet de changer l’adresse locale du serveur. Les requêtes du navigateur utilisent /api. Le build sert les routes imbriquées et permet leur actualisation sous /app/.

## Corpus et mise à jour sûre

Le manifeste app/etl/transform_paths.py identifie les plages exactes. Les dispositions 6-2, 6-3, 6-4 et les autres articles modifiés du Code du travail sont attribués au Code et reliés à la loi du 21 mai 2025, publiée au JORT le 23 mai 2025. La version française du JORT porte la mention « traduction française pour information ». Les dates non établies et l’absence de relecture professionnelle restent explicites. [JORT n° 61, p. 1296](https://lake.jort.tn/journal-officiel/fr/2025/061.pdf#page=2)

Le corpus inclut la loi n° 2018-20 relative aux startups et la loi de finances pour 2026. Le PDF fourni du JORT n° 96 de 2024 ne contient pas la loi n° 2024-41 sur les chèques. Un extrait officiel du Code des obligations et des contrats couvre l’article 244 dans l’édition issue de la réorganisation de 2005. Il est réservé aux questions qui identifient cet article et cette édition. Les questions sur le COC actuel ou d’autres dispositions restent hors couverture. [Édition ministérielle diffusée par WIPO Lex](https://www.wipo.int/wipolex/en/text/201900)

L’historique livré documente 274 articles transformés et 298 présents dans l’ancien index. L’ancienne clé incluait l’empreinte du contenu et aucun nettoyage ne supprimait la version précédente. L’index original est absent du checkout, donc l’identité et la composition des 24 entrées d’écart ne peuvent pas être établies. La nouvelle collection compare tous les identifiants, textes et métadonnées à chaque chargement.

~~~powershell
.\.venv\Scripts\python.exe scripts/run_etl.py --collection jury_v3 --processed-dir .verification/processed-v3
.\.venv\Scripts\python.exe scripts/run_etl.py --collection jury_v3 --processed-dir .verification/processed-v3
# Comparer snapshot_hash et vérifier que le second lancement n’ajoute rien.
$env:CHROMA_COLLECTION = 'jury_v3'
$env:PROCESSED_DATA_DIR = '.verification/processed-v3'
# Redémarrer le serveur puis lancer le preflight.
.\.venv\Scripts\python.exe scripts/preflight.py --runs 2
~~~

Conservez les collections et leurs journaux. Pour revenir au précédent instantané compatible, rétablissez les anciennes valeurs CHROMA_COLLECTION et PROCESSED_DATA_DIR et redémarrez. Pour retrouver l’index historique 0.4, utilisez son environnement et son dossier d’origine. Une réindexation administrative avec reset est remplacée par la préparation d’un nouveau nom côté serveur.

## Vérifications

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp=.verification/pytest
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend test
Push-Location frontend
npx.cmd playwright install chromium
npm.cmd run test:browser
Pop-Location
.\.venv\Scripts\python.exe scripts/preflight.py --runs 2
~~~

Pour Microsoft Edge déjà installé, utilisez $env:PLAYWRIGHT_CHANNEL = 'msedge' avant le test navigateur. Les données simulées des tests n’entrent pas dans le produit. Le preflight sollicite réellement Ollama et vérifie un passage de l’article 6-4. Il faut relancer FastAPI si Ollama ou l’index est devenu disponible après le démarrage. Un PDF scanné nécessite une version avec du texte sélectionnable. L’export est testé pour le français. Les fichiers, sessions, bases, modèles et captures locales restent hors du dépôt.

## Contrats API

| Accès | Endpoints |
| --- | --- |
| Public | GET /api/health, POST /api/chat, POST /api/analyze-contract, GET /api/lawyers, POST /api/auth/signup et /login |
| Bearer | GET /api/auth/me, POST /api/matchmaking/request, GET /api/matchmaking/cases/{case_id} et /export-pdf |
| Jeton de partage | GET /api/matchmaking/share/{share_token}, métadonnées d’état uniquement |
| Clé admin | GET /api/etl/status, POST /api/ingest |

L’accès aux dossiers est limité au propriétaire, à l’administrateur et à l’avocat explicitement affecté si son compte est relié au profil choisi. Les profils préchargés sont fictifs et la demande persistée est en attente. Le navigateur conserve le jeton Bearer et le brouillon en mémoire. Un identifiant de demande permet de retrouver une écriture après une réponse réseau incertaine.

## Dossiers de remise

- [Déroulé de la démonstration](docs/DEMO-FR.md)
- [Alignement, éléments pour le rapport et les slides](docs/ALIGNEMENT-FR.md)
- [Vérifications, parité et captures](docs/VERIFICATION-FR.md)
