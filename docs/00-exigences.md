# Akandray — classement des exigences (grille du cours)

Pour chaque exigence du cahier des charges, on pose les trois questions dans l'ordre :
1. Peut-on l'écrire sans ambiguïté ? Sinon : langage naturel, exemples, revue humaine.
2. Est-ce un problème générique déjà résolu par une brique reconnue ? Si oui : la brique + la spécification de son usage.
3. Un échec coûterait-il de l'argent, des données ou la confiance ? Si oui : formel ; sinon : tests de propriétés.

Légende : **P** preuve (Dafny) · **MC** vérification de modèle (TLC, ProVerif) · **Éq** équivalence prouvée (Cedar) · **TP** tests de propriétés / fuzzing · **Ex** exemples + revue humaine · **B** brique éprouvée (+ contrat d'usage) · **C** contraintes de la base (pgTAP).

| # | Exigence (cahier des charges) | Q1 | Q2 | Q3 | Classement | Formule | Où c'est garanti |
|---|---|---|---|---|---|---|---|
| E1 | Chaque membre reçoit la cagnotte une fois et une seule | oui | non | argent, confiance | **P** + TP + C | F1 | `Akandray.dfy`, index `tirage_par_*` |
| E2 | L'argent n'est jamais perdu ni compté deux fois | oui | non | argent | **P** + MC + TP + C | F2, F5, F6 | `Akandray.dfy`, `VolaSync.tla`, `credit_reference_unique` |
| E3 | Frais = N % (3 à 10 % par défaut, prouvé de 2 à 20) à chaque versement | oui | non | argent | **P** + TP | F3 | `Fee`, `FeeBounds` |
| E4 | Retard : le versement a lieu quand même ; régularisation = minimum manqué + suivant | oui, après un **choix** (dette cumulative) | non | argent, confiance | **P** + TP | F4 | `Late`, `RegularizationClearsArrears` |
| E5 | Ordre de tous les tours tiré au sort une seule fois, au démarrage, et connu des membres | partiellement | oui (balise publique d'aléa) | confiance | **P** (appartenance) + **B** drand (imprévisibilité) + TP (uniformité) | F8 | `TryPayout`, `tirage.py`, H-BAL-* |
| E6 | Personne ne peut connaître ni choisir l'ordre avant le démarrage | oui comme hypothèse | oui (drand) | confiance | **B** + spécification d'usage (ronde = fonction publique du démarrage) | F8 | H-BAL-1/2 |
| E7 | Le membre déclare la référence Orange ; Akandray vérifie avec Vola (jusqu'à un jour) | oui | Vola = brique HEI | argent | **MC** (protocole) + TP (lecteur) | F5, F6, F7, F16, F18 | `VolaSync.tla`, ProVerif, `vola.py` |
| E8 | Un membre qui voit la référence d'un autre ne peut pas se la faire créditer | oui | non | argent | **MC** (TLC) + TP | F7 **faible** | **Partiel** : vrai seulement si le payeur déclare en premier (`decision_sync.py`) ; Vola ne dit pas qui a payé |
| E9 | Vola ne sert qu'à recevoir ; versement manuel avec enregistrement de la référence ; confirmation par le bénéficiaire | oui | non | argent | TP + **Éq** (qui peut enregistrer/confirmer) | F10 | `api.py`, `policies.cedar` |
| E10 | Nombre de membres 3..10 par défaut, réglable dans 2..20 ; nom, minimum, N définitifs | oui | non | confiance | **Éq** + **C** + TP | F14, F15 | `un_creation_par_chaine`, φ(modifier)=⊥ |
| E11 | Seul le président admet, tant qu'il reste des places ; démarrage à N ; personne ne rejoint ni ne quitte ensuite | oui | non | confiance | **Éq** + **C** + TP | F10, F15 | `policies.cedar`, `evenement_regles` |
| E12 | Le président n'a aucun autre droit, ne voit rien de plus | oui | non | confiance | **Éq** | F10 | équivalence Cedar (le président non membre ne voit rien) |
| E13 | Toutes les invitations à la création, aucune ensuite | oui | non | faible | TP | — | `creer_tontine` (aucune route d'invitation ultérieure) |
| E14 | Chaque membre voit membres, calendrier, bénéficiaires, chaque cotisation avec nom et montant, et peut vérifier la cagnotte | oui | non | confiance | TP + vérification **dans le navigateur** | F2, F3, F8, F13 | `vue_membre`, `web/app.js` |
| E15 | Les autres utilisateurs voient tous les événements, anonymisés, pseudonymes recalculés à chaque connexion | oui | non | données, confiance | **TP par paires** (non-interférence) | F11 | `pseudonymes.py` |
| E16 | Personne ne doit identifier une tontine dont il ne fait pas partie, ni ses membres | partiellement (« difficile ») | non | données | **TP par paires** + revue (canaux auxiliaires) | F11 | 404 uniforme, `flux_anonyme` ; limite : 03-menaces |
| E17 | Pas de page publique : il faut être inscrit | oui | non | données | **Éq** (toute action exige un principal authentifié) + e2e | F10, F19 | `authz.py` |
| E18 | Historique définitif ; erreurs corrigées par contre-opération | oui | PostgreSQL | argent, confiance | **C** (pgTAP) + chaîne d'empreintes + ancrage S3 | F12, F13 | `schema.sql`, `ancrage.py` |
| E19 | Inscription : nom, e-mail, numéro Orange Money, mot de passe | oui | OAuth/OIDC, scrypt, JWT | données | **B** + contrat d'usage | F19 | `connexion.py` |
| E20 | Données personnelles (loi 2014-038) | oui | non | données | table `personne` modifiable, à part ; événements avec identifiants opaques | F12 (exception) | `schema.sql` |
| E21 | Calendrier des dates limites : tous les 3 à 30 jours, ou tous les mois à la même date | oui | non | faible (visible de tous) | **TP** | F9 | `calendrier.py` |
| E22 | SMS : J-2, paiement confirmé, retard, tiré au sort | oui (quand) | SNS | faible | TP (déclenchement, idempotence par clé) | — | `traiter_echeances`, boîte d'envoi |
| E23 | Ton poli et bienveillant, surtout pour les retards ; personne ne doit se sentir humilié | **non** | non | confiance | **Ex + revue humaine** | — | `messages.py`, `test_messages.py -s` |
| E24 | Application mobile d'abord, rapide en connexion lente, malgache et français | **non** (« rapide ») | non | confiance | **TP** (navigateur réel) + **Ex + revue** ; SLO mesuré | F17, UI/UX (U1 à U11) | `web/` (34 Kio, sans dépendance), `test_mobile.py` |
| E25 | Inspirer confiance à des non-initiés | **non** | non | confiance | **revue humaine** | UI/UX | style clair, refus expliqués, recalcul par la page |

## Exigences ambiguës et choix faits (à valider par le commanditaire)

| Ambiguïté | Choix | Conséquence |
|---|---|---|
| Cotisations « mensuelles » | **Changement du cahier des charges** (2 janvier 2027, en rouge dans le PDF) : le président choisit 3 à 30 jours, ou un mois | Une tontine de 10 membres peut durer 10 mois ou un mois |
| « Il n'y a pas d'ordre de passage fixé à l'avance » | **Changement du cahier des charges** (2 janvier 2027, en rouge dans le PDF) : l'ordre est tiré au démarrage et connu de tous | Chacun peut s'organiser ; en contrepartie, un membre sait dès le départ s'il sera servi tôt ou tard |
| Frais « égaux à la durée en mois » si l'échéance n'est plus mensuelle ? | **N % pour N membres**, quelle que soit la durée (même décision) | 10 membres tous les 3 jours : 10 %, et non 1 % |
| « payer la cotisation manquée en plus de la suivante » : dette par mois ou cumulative ? | **Cumulative** : en retard au tour k ⇔ payé avant l'échéance k < k·min | Un paiement d'avance couvre les mois suivants |
| « tout ce qui a été versé pendant le mois » : date de paiement ou de confirmation ? | Cagnotte = crédits **confirmés** avant le calcul du versement ; retard = selon la **date de paiement Orange** | Un paiement fait la veille mais confirmé après l'échéance compte pour le tour suivant, sans retard |
| Que faire d'un paiement confirmé après le dernier versement ? | **Remboursé** au payeur (ordre de remboursement) | F2d : rien n'est perdu |
| Tontine pas complète à la première échéance ? | **Expirée** ; aucune cotisation n'a pu être faite (on ne cotise qu'une tontine démarrée) | Aucun argent en jeu |
| SMS J-2 à tous ou seulement à ceux qui n'ont pas payé ? | À tous, avec un texte différent pour ceux qui sont à jour | Pas de rappel culpabilisant |
| Les retards sont-ils visibles des autres membres ? | **Non** (le cahier des charges ne le demande pas ; risque d'humiliation) | Chacun voit ses propres retards |
| L'administrateur voit-il les tontines en clair ? | **Non** ; il voit les ordres de versement (numéro, montant, identifiant opaque) | φ(voir_tontine) = membre |
| Données personnelles vs « rien ne peut être effacé » | Table `personne` à part, modifiable ; le journal ne contient que des identifiants | Conforme à la loi 2014-038 ; l'historique financier reste définitif |
