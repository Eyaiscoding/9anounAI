# Vérification et parité

## Parcours

| Fonction | Bureau | Téléphone | Vérification |
| --- | --- | --- | --- |
| Sélection, remplacement, retrait, document fictif | Contrats, zone PDF | Même zone, choix natif du fichier | Playwright et PDF réel traité par pypdf |
| Clause, sévérité, texte original, proposition | Papier et colonne d’analyse | Constat, extrait, « Voir dans le contrat », « Retour à la clause » | Plages exactes, occurrences répétées, capture de référence, multi-clauses |
| Preuve juridique | Référence soulignée, texte et provenance dépliables | Source sous l’explication, même preuve | Extraction JORT p. 1296, phrase 6-4, références internes, absence de preuve |
| Questions | Tours de lecture, champ, sources latérales | Tours et sources dépliables dans l’ordre de lecture | Exemples indépendants, classification simulée, abstention, erreur et brouillon |
| Avocats | Spécialité, ville, choix du profil | Filtres et liste dans le flux | Deux profils d’exemple à Tunis, ville vide, extension explicite |
| Brouillon et compte | Dossier, déclaration, connexion en contexte | Même formulaire, confirmation après relecture | Restauration du brouillon, expiration, identifiants invalides, déconnexion |
| Demande et export | Confirmation, statut, téléchargement | Même consentement et même téléchargement | Écriture transactionnelle, réessai idempotent, accès intercomptes refusé, PDF lisible |

Les contrôles Playwright à API simulée exploitent des jeux de données isolés de la production. Les tests Python utilisent FastAPI, SQLite, Chroma et pypdf avec un modèle injecté. La vérification réelle utilise l’Ollama local, les PDF de travail livrés et une autre base SQLite.

## Captures

Les fichiers PNG se trouvent dans .verification/screens. Les comparaisons côte à côte se trouvent dans .verification/review.

- reference-1568.png et reference-420.png reproduisent les dimensions de revue. Le second PNG correspond à 420 × 936 CSS et DPR 2.
- contract-1440.png, contract-1366.png, contract-768.png, contract-390.png et contract-360.png couvrent les résolutions de test. multi-360.png montre un contrat simulé contenant plusieurs constats et un état incomplet.
- Les couples en -1440.png et -390.png couvrent les écrans upload, questions, avocats, dossier, confirmation, fiche, compte, connexion et inscription. Des captures supplémentaires montrent une liste vide, une question en erreur et l’expiration de session.
- Les comparaisons ont guidé l’ajustement de la largeur du papier, du libellé mobile, de la taille de la citation et du placement de l’action principale. La navigation passe à « Menu » sur tablette pour éviter le chevauchement détecté.
- Le risque, l’incertitude, l’avertissement juridique et la date sont visibles dans les résultats. Ils ajoutent du texte après les actions sur bureau et une ligne de date dans la composition mobile. La typographie système et les couleurs de rendu peuvent différer légèrement du visuel approuvé.

## Vérification des sources

- 6-2 contient le principe du CDI. 6-4 contient le passage sur l’essai en CDD. La citation interne de 6-4 reste dans l’article 17. Le texte de la loi de modification et les dispositions du Code du travail ont des identifiants distincts. [JORT n° 61, p. 1296](https://lake.jort.tn/journal-officiel/fr/2025/061.pdf#page=2)
- Corpus d’essai jury_v3, 155 enregistrements, dont 24 sur la réforme du travail, 110 sur les finances, 20 sur le Startup Act et un extrait historique COC. Le second chargement a trouvé les mêmes identifiants, textes et métadonnées, avec 155 entrées conservées et zéro ajout.
- Empreinte des deux instantanés jury_v3, 36b6a6732692bc92d166fde58316e086f82c00cd56752ba2c8e79546df979a01. Construction 36,64 s, relecture du même corpus 24,15 s. La construction a utilisé l’encodeur déjà téléchargé.
- Le statut courant de 154 textes reste à confirmer. Le 155e est identifié comme extrait historique. L’index exclut les statuts connus abrogés et remplacés. La date de relecture et la date d’entrée en vigueur restent inconnues en l’absence de preuve. [COC, édition ministérielle de 2005, article 244](https://www.wipo.int/wipolex/en/text/201900)
- L’index historique et ses 298 entrées ne sont pas présents dans le checkout. Son journal est archivé sous data/processed. La nouvelle exécution écrit dans .verification/processed-v3 et refuse de modifier un instantané dont le corpus change.

## Commandes de recette

~~~powershell
.\.venv\Scripts\python.exe -m pytest -q --basetemp=.verification/pytest-verified
npm.cmd --prefix frontend run typecheck
npm.cmd --prefix frontend run lint
npm.cmd --prefix frontend test
npm.cmd --prefix frontend run build
$env:PLAYWRIGHT_CHANNEL = 'msedge'
npm.cmd --prefix frontend run test:browser
.\.venv\Scripts\python.exe scripts/preflight.py --url http://127.0.0.1:8004 --runs 1
~~~

Résultats de référence avant modification, 4 tests Python réussis. Résultats après correction, 21 tests Python, 4 tests de composants et 11 parcours ou contrôles Playwright réussis, ainsi que le typage strict, le lint et le build de production. Les dépréciations remontées par Starlette et la configuration du faux encodeur Chroma n’interrompent pas les tests.


La vérification de contraste des couleurs sRGB donne 10,14:1 pour le bordeaux sur ivoire, 15,71:1 pour l’encre sur ivoire, 6,66:1 pour le texte secondaire sur ivoire, 9,62:1 pour le blanc sur le bouton d’action et 3,51:1 pour le contour de champ sur blanc. Le contrôle à 720 pixels CSS vérifie la largeur équivalente à un repli bureau à 200 %. Il couvre aussi le focus, le lien d’évitement, Tab, Entrée et Échap.

Le PDF fictif réel est traité par la même API que tout autre PDF. Le contrôle direct de 6-4 s’applique à une clause affirmative dans un CDD d’une période explicitement postérieure à 2025 et n’examine pas les autres clauses à la place du modèle. Le résultat conserve le constat sourcé et signale les passages qui restent sans revue lorsque le modèle dépasse le délai. Le test couvre aussi la forme négative.

Le corpus du travail a été comparé au PDF et testé avec des réponses réelles. L’extrait historique du COC fait l’objet de tests de provenance et de filtrage. Les textes financiers et Startup Act ont été indexés et vérifiés du point de vue structurel. Leur applicabilité à des situations individuelles reste hors de la recette.

Dans le code de départ, l’extraction du PDF du travail avec pypdf rendait 33 fragments. Trois intitulés apparaissaient comme « Article 6 », et la référence dans l’article 17 devenait elle-même un fragment. Le fichier articles.jsonl de l’historique conserve cette anomalie à des fins de comparaison. Les corrections se trouvent dans l’extracteur, le transformateur et le manifeste, et le serveur lit la collection reconstruite.

## Répétition réelle sur le portable

La première réponse du fondateur avec qwen3:4b a pris 85,57 s, avec une preuve 6-4 validée. Une version du contrôle contractuel encore entièrement dépendante du modèle a dépassé 100 s et est revenue incomplète. Le moteur a été ajusté pour passer par l’interface de chat structurée d’Ollama, consacrer moins de contexte à des passages non pertinents et vérifier directement la clause de CDD lorsque l’extrait et la date satisfont les conditions du contrôle.

Le modèle qwen3:1.7b a mis 31,00 s à répondre à un message court après changement de modèle, dont 28,64 s de chargement. Le même message a pris 1,02 s à chaud. La première répétition complète, après connexion et préchauffage, a atteint le téléchargement en 55,25 s. L’étape contrat a pris 13,78 s, la question du fondateur 18,31 s et le dossier 23,16 s. Ollama a classé le litige au niveau modéré et a recommandé la consultation d’un avocat avec un bref. Le parcours a utilisé deux profils fictifs à Tunis et enregistré une demande en attente dans SQLite.

La prise finale, avec la déclaration corrigée et l’interface de revue définitive, a atteint le téléchargement en **52,04 s** hors commentaire oral.

| Étape réelle | Durée |
| --- | ---: |
| Contrat, constat 6-4 et ouverture du passage | 13,85 s |
| Question du fondateur et source datée | 19,20 s |
| Litige, choix, confirmation et téléchargement | 18,99 s |
| Enregistrement et lecture du dossier, compris dans la dernière étape | 0,26 s |

Les trois réponses utilisent l’index réel sous jury_v3 et le modèle qwen3:1.7b. La fiche a été téléchargée depuis le navigateur avec le jeton de l’utilisateur fictif. Le texte copiable, les accents, la mise en page des deux pages, l’identifiant, les faits rapportés, le statut et la publication du 23 mai 2025 ont été contrôlés. La vérification intercomptes et la reprise après expiration sont couvertes séparément par les tests.

[Mesures brutes](../.verification/jury-delivery/mesures.json) · [Fiche exportée](../.verification/jury-delivery/fiche-service-reel.pdf) · [Démonstration légendée](../.verification/jury-delivery/demo-120s-final.mp4)

[Comparaison bureau](../.verification/review/comparaison-desktop.png) · [Comparaison téléphone](../.verification/review/comparaison-mobile.png)

Le preflight sur le build retenu a retrouvé un passage 6-4 avec le modèle chaud en 22,32 s. La vidéo finale dure 120 secondes et ne contient aucune piste audio. Les légendes et les vues de lecture proviennent de la même prise que la demande et le PDF.
