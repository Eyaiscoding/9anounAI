# Démonstration en deux minutes

## Avant le chronomètre

- Démarrer Ollama et FastAPI puis ouvrir /app/. Préparer les deux questions intégrées et le PDF fictif depuis l’interface.
- Exécuter scripts/preflight.py. Contrôler que le résultat comporte un passage validé de l’article 6-4. Faire une répétition complète, en repérant les temps d’attente et les contrôles à atteindre.
- Créer un compte fictif dans la base de démonstration, se connecter puis revenir à Contrats. Vérifier que deux profils d’exemple Droit du Travail apparaissent à Tunis.
- Ouvrir le PDF d’exemple avant la présentation pour vérifier son texte. Remettre le navigateur au début du parcours. Garder le dossier de téléchargement accessible.

## 00:00 à 00:45 · Lire le contrat

Cliquer sur **Utiliser le contrat d’exemple**, puis **Analyser le contrat**.

> « Voici un contrat fictif de remplacement. L’analyse conserve le texte du PDF et me ramène au passage qui demande une vérification. »

Sélectionner **Période d’essai**. Sur téléphone, ouvrir **Voir dans le contrat** puis **Retour à la clause**. Ouvrir **Code du travail, article 6-4** et montrer la phrase sur l’essai.

> « La loi du 21 mai 2025 distingue les exceptions qui permettent un CDD. L’article 6-4 exclut l’essai dans un CDD. Le contrat et la règle sont lisibles côte à côte. »

## 00:45 à 01:20 · Poser la question du fondateur

Ouvrir **Questions**, choisir **Recruter en CDD pour un poste permanent**, relire puis cliquer sur **Envoyer la question**.

> « Cette question est indépendante du contrat. Nous cherchons si tester une recrue sur un poste permanent suffit pour recourir au CDD. »

Afficher la source de la réponse. Pointer **Loi du 21 mai 2025**, **Publication au JORT le 23 mai 2025** et **page 1296**. Montrer l’exception pertinente sans prédire une issue individuelle.

## 01:20 à 02:00 · Préparer le dossier et l’export

Choisir **Préparer un dossier après une rupture de CDD**, puis **Envoyer la question**. Ouvrir **Préparer mon dossier**. Ajuster une phrase dans **Votre déclaration**. Choisir un avocat, montrer les deux profils d’exemple de Tunis, sélectionner l’un des deux. Relire la demande, cocher la confirmation puis cliquer sur **Enregistrer la demande**.

> « La personne peut corriger sa déclaration et retirer un fait sensible. La demande est enregistrée avec le profil choisi et apparaît en attente. La fiche PDF contient les éléments relus et les sources. »

Cliquer sur **Télécharger la fiche PDF**.

## Répéter et réinitialiser

Avant le passage, chronométrer les étapes sur la machine du jury après le preflight. scripts/rehearse.py mesure les trois phases API et crée une vraie demande uniquement dans la base fictive. Le temps des clics et de la lecture doit être mesuré en plus. Pour repartir de zéro, arrêtez FastAPI, utilisez un nouveau nom de fichier SQLITE_PATH, réexécutez scripts/seed_lawyers.py et démarrez le serveur. Rechargez /app/ et ouvrez le compte de démonstration. Les bases des répétitions précédentes restent disponibles.

En cas de lenteur, annoncer la durée mesurée et montrer une capture d’une exécution réelle légendée « répétition enregistrée ». Si aucune prise validée n’est disponible, montrer le passage dans le PDF du JORT et les captures de vérification en les identifiant comme données de test. [JORT n° 61, p. 1296](https://lake.jort.tn/journal-officiel/fr/2025/061.pdf#page=2)


## Capturer une répétition réelle sous Windows

Lancer le serveur construit avec la base fictive, qwen3:1.7b et le preflight. La prise finale à chaud a atteint le téléchargement en 52,04 s hors commentaire oral. Le script passe par l’interface et les mêmes appels réseau que la démonstration. Il se connecte avec un compte fictif, mesure les étapes, sauvegarde le PDF et rejette une prise sans preuve 6-4 ou sans demande aboutie.

~~~powershell
Push-Location frontend
$env:PLAYWRIGHT_CHANNEL = 'msedge'
$env:JURY_URL = 'http://127.0.0.1:8000'
$env:JURY_RECORD = '1'
$env:JURY_OUT = '../.verification/jury-repetition'
node scripts/live-demo.mjs
Pop-Location
.\.venv\Scripts\python.exe -m pip install imageio-ffmpeg==0.6.0
.\.venv\Scripts\python.exe scripts/finish_recording.py .verification/jury-repetition
~~~

Le montage adapte la prise réelle à 45, 35 et 40 secondes. Les actions sont enregistrées. Chaque chapitre peut tenir une capture du résultat de cette même prise pour permettre sa lecture. Des sous-titres accompagnent la vidéo en français. Lorsqu’il faut réduire une attente réseau, un sous-titre le signale. Le fichier de mesures conserve les durées originales. Le fichier vidéo final est silencieux. Une prise interrompue reste un diagnostic de répétition et le montage vérifie qu’elle est complète avant de l’utiliser.

[Vidéo de la prise finale](../.verification/jury-delivery/demo-120s-final.mp4)
