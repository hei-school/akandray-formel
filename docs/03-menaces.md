# Modèles d'attaquants et analyse des menaces (séance 10)

STRIDE est une démarche en langage naturel ; chaque menace retenue renvoie à la
formule qui la couvre, ou est déclarée **non couverte**.

## Attaquants

| Attaquant | Contrôle | Observe | Ne peut pas |
|---|---|---|---|
| Externe (non inscrit) | le réseau (Dolev–Yao) | tout le trafic chiffré | casser TLS, voir quoi que ce soit sans compte |
| Utilisateur non membre | son compte, ses requêtes | flux anonymisé, temps de réponse, messages d'erreur | identifier une tontine ou ses membres (F11) |
| Membre malhonnête | son compte, ses déclarations | tout ce que voit un membre, les références des autres s'il les voit | recevoir deux fois (F1). **Peut** se faire créditer le paiement d'un autre en déclarant sa référence avant lui (F7 faible) |
| Président malhonnête | admission des membres | comme un membre | modifier les paramètres, retirer un membre, toucher l'argent (F10, F14) |
| Compte volé | jeton d'un membre (12 h) | comme ce membre | signer de nouveaux jetons, agir sur d'autres tontines |
| Administrateur de la base | la base (superutilisateur) | tout | falsifier l'historique **sans être détecté** (F13 + ancrage S3) |
| Administrateur Akandray (applicatif) | ordres de versement | numéros et montants des ordres | voir les tontines en clair (F10), choisir le bénéficiaire (F8) |
| Fournisseur compromis (Vola) | réponses de Vola | les références | — : **non couvert**, H-VOLA-5 |

## STRIDE

| Catégorie | Menace | Couverture |
|---|---|---|
| Usurpation | déclarer la référence d'un autre membre **après** lui | F7 faible : TLC + `premieres_declarations` + e2e |
| Usurpation | déclarer la référence d'un autre membre **avant** lui | **non couvert**, risque accepté (limite 3 ci-dessous) |
| Usurpation | jeton forgé (`alg: none`, mauvaise clé) | F19 : algorithme imposé, clé publique seule dans authz |
| Falsification | modifier un montant dans la base | F12 (déclencheurs), F13 (chaîne), ancrage S3 ; pgTAP `02_falsification_admin` |
| Falsification | réponse de Vola malformée | F18 : lecteur strict, fuzzing |
| Répudiation | « je n'ai jamais reçu le versement » | référence Orange enregistrée + confirmation du bénéficiaire, dans la chaîne |
| Divulgation | sonder l'existence d'une tontine par les messages d'erreur | F11 : 404 identique (e2e) |
| Divulgation | relier une tontine d'une visite à l'autre dans le flux | pseudonymes recalculés (F11) ; **limite** : montants et dates restent visibles comme l'exige le cahier des charges |
| Divulgation | énumérer les comptes par la connexion | même réponse et même coût (un scrypt) que l'identifiant existe ou non |
| Déni de service | déclarer en masse des références fantaisistes | **non couvert** (limitation de débit API Gateway à configurer) |
| Déni de service | déclarer la référence d'un autre pour la bloquer | **non couvert** : c'est le même vol ; la référence reste attachée au premier déclarant dans Vola |
| Élévation | élargissement de droit dans les politiques | F10 : équivalence exigée en CI (`test_elargissement_de_droit_rejete`) |
| Élévation | une Lambda autre que l'API invoque authz | F20 (contrôle statique ; preuve Access Analyzer à faire sur un vrai compte) |

## Limites connues (dites honnêtement)

1. **Canaux auxiliaires temporels** : le temps de réponse de `GET /tontines/{id}` diffère probablement entre « inexistante » et « existante mais refusée » (lecture de la chaîne). Non mesuré ; correction possible : temps constant ou lecture factice.
2. **SMS au moins une fois** : une Lambda tuée entre l'envoi et l'enregistrement peut renvoyer un SMS.
3. **Vol de référence** (risque accepté le 1er janvier 2027) : Vola ne dit pas qui a payé. Le premier membre qui déclare une référence payée en est crédité ; le vrai payeur est rejeté (`deja_creditee`) et peut être signalé en retard. Aucune détection automatique : un litige se règle à la main, en consultant Orange. Consigne aux membres : ne montrer sa référence à personne avant de l'avoir déclarée.
   La clé d'API de Vola voyage aussi dans l'URL (imposé par son API) : elle peut apparaître dans des journaux d'accès.
4. **Horloge simulée** : en local, les Lambdas planifiées acceptent un champ `maintenant`. Il est ignoré sans `HORLOGE_SIMULEE=1` et inaccessible depuis l'API ; il ne doit pas exister en production.
5. **Linkage par la structure** : un observateur qui connaît le montant minimal et la date d'une tontine peut la reconnaître dans le flux. Le cahier des charges demande que ce soit « difficile », pas impossible.
