# Alignement avec le rapport et le pitch

| Axe | Produit et preuve | Périmètre |
| --- | --- | --- |
| Compréhension du droit | Réponse, passage exact, article, distinction loi/publication, lien identifié | Corpus français sélectionné, pas de revue systématique par un avocat |
| Lecture de contrat | PDF de remplacement fictif, indication d’essai, avec position et passage original | PDF avec texte sélectionnable. Un résultat incomplet reste signalé |
| Orientation | Brouillon éditable, spécialité, ville, choix du profil, authentification à l’enregistrement | Profils préchargés fictifs. Demandes locales en attente |
| Continuité | Même espace pour les pages publiques et protégées, fiche PDF Unicode | Export français testé, arabe non évalué |
| Coûts | Inférence Ollama locale et index Chroma sur l’ordinateur | Électricité, temps et entretien du poste non mesurés. API hébergée éventuelle à budgéter à part |

## Texte de remplacement pour les chapitres

### Chapitre 1 · Besoin

Une personne confrontée à une question de droit du travail doit pouvoir retrouver la règle pertinente, repérer ses limites et rassembler les éléments utiles pour une relecture. 9anounAI expérimente ce parcours sur un ensemble identifié de textes tunisiens en français. L’expérimentation porte sur la lisibilité du passage et la continuité entre l’analyse et la préparation du dossier.

### Chapitre 2 · Approche

L’application conserve les clauses dans l’ordre extrait du PDF et relie chaque constat étayé à un passage juridique vérifié dans le corpus local. La réforme de mai 2025 permet de démontrer la différence entre le principe du CDI et les exceptions autorisant le CDD, avec une indication distincte de l’interdiction de l’essai dans ce dernier. La personne peut relire sa déclaration, choisir un profil par ville et spécialité et enregistrer une demande locale avant d’exporter la fiche. [JORT n° 61, p. 1296](https://lake.jort.tn/journal-officiel/fr/2025/061.pdf#page=2)

### Chapitre 3 · Mise en œuvre et évaluation

FastAPI gère le corpus, la génération Ollama, l’authentification et la persistance du dossier. React rend les pages et les passages dans un espace commun. Le pipeline construit une collection Chroma versionnée et vérifie les identifiants, le contenu et les métadonnées. Les tests couvrent la segmentation, les réponses sans preuve suffisante, les flux d’erreur, la propriété des dossiers et le PDF. Les lois indexées, les cas effectivement joués et les limites de validation sont détaillés dans le dossier de vérification. Les profils d’avocats sont des exemples et la relecture professionnelle du corpus reste à organiser.

## Texte court pour les slides

| Slide | Texte |
| --- | --- |
| 02 · Problème | Retrouver la bonne disposition, comprendre son contexte et préparer les pièces d’un dossier de travail. |
| 03 · Produit | Relire un contrat, poser une question sourcée, transmettre une déclaration relue lors d’une demande locale. |
| 04 · Démonstration | CDD de remplacement, article 6-4 du Code du travail, question d’un fondateur, dossier d’une salariée. |
| 06 · Technique | FastAPI, Ollama local, Chroma versionné, React. Citations reliées à des passages du corpus. |
| 07 · Prochain jalon | Étendre le corpus avec provenance et revue juridique. Tester le parcours avec des personnes et des professionnels consentants. |

Les OKR, le CAC, la LTV, les taux de conversion et les partenariats du plan restent des hypothèses tant qu’ils n’ont pas été mesurés. Les chiffres de valorisation relèvent du document financier d’origine.

## Remise Figma

Utiliser les captures de la page Contrats aux deux formats approuvés et les captures des autres pages en exemple. Les fichiers utilisent des données fictives. Reprendre le canevas ivoire #FBF9F6, le bordeaux #741D35, la couleur d’action #811F36, le vin #501225, la sélection rose claire, le papier blanc, l’encre #241D20 et le texte secondaire #62565B. Les interfaces utilisent Georgia et Segoe UI, avec Source Serif 4 et Source Sans 3 dans l’export PDF sous OFL.

Dans Figma, définir une grille à deux colonnes sur bureau et une lecture à une colonne sur téléphone. Garder un seul composant pour chaque rôle récurrent, notamment barre de navigation, page, papier, bloc de preuve, champ et action. Les passages longs, contrôles dépliés, erreurs et écrans chargés sont des variantes en flux naturel.

