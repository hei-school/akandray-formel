# Rapport : ce que l'agent a produit, ce qu'il a raté, ce qui l'a détecté

Tout le code, les traductions et les tests de ce dépôt ont été écrits par un agent IA
(Claude). Conformément au cours, l'agent est traité comme un **composant non fiable** :
cette section recense les erreurs qu'il a commises pendant la réalisation et **l'outil
qui les a attrapées**. Aucune n'a été corrigée « à l'œil » : chaque correction a été
suivie d'une nouvelle vérification.

## Erreurs de l'agent attrapées par la vérification

| # | Erreur de l'agent | Détectée par | Lecture du contre-exemple | Correction |
|---|---|---|---|---|
| 1 | Preuves Dafny incomplètes (cardinal d'un sous-ensemble, somme filtrée) | Dafny : 4 obligations non prouvées | — | lemme `SubsetCard`, assertions intermédiaires |
| 2 | Preuves par l'absurde laissant des branches « prouvées par hypothèses contradictoires » | `--warn-contradictory-assumptions` (20 avertissements) | branches mortes, pas de précondition vide | preuves réécrites de façon constructive : 0 avertissement |
| 3 | Modèle TLA+ : `Naturals` sans `-1` | analyse sémantique de TLC | — | `Integers` |
| 4 | **Vivacité** : une Lambda peut lire puis être tuée indéfiniment | TLC, trace `Lire → Panne → Lire → …` | l'équité faible ne suffit pas : l'action est désactivée à chaque panne | hypothèse **H-AWS-2** explicitée (équité forte) |
| 5 | **Vivacité, artefact de modèle** : temps borné, déclaration faite trop tard | TLC, le temps s'arrête à `MaxTime` avant le délai | limite du modèle, pas du système | déclarations restreintes à l'horizon du modèle (documenté) |
| 6 | **Vraie faille de conception** : une déclaration d'une référence déjà créditée à un AUTRE membre n'est plus jamais relue, donc ni créditée ni rejetée | TLC, propriété `Vivacite` | `Fini(d)` considérait « référence créditée » comme terminal | seuls un crédit ou un rejet **définitif** terminent une déclaration ; même règle dans `declarations_en_cours` (SQL) |
| 7 | Équité forte « par Lambda » insuffisante : la Lambda décide pour m2 mais meurt toujours en traitant m1 | TLC | l'équité doit porter sur chaque déclaration | H-AWS-2 affinée (`DeciderPour(w, d)`) |
| 8 | Déclencheur BEFORE lisant une colonne générée (interdit par PostgreSQL) | relecture de la documentation lors de l'écriture des tests pgTAP | — | lecture de `contenu::jsonb` + verrou pris dès le premier déclencheur |
| 9 | Abstraction Cedar incomplète (`resource.tresorier` oublié) | **contrôle du fragment** : l'outil a refusé de conclure | sans ce contrôle, l'exhaustion aurait pu être une fausse preuve | chemin ajouté à l'abstraction |
| 10 | Test e2e : paiements simulés laissés en `PENDING` | le test e2e lui-même (rejet provisoire observé) | le système a eu raison : pas de crédit sans `SUCCEEDED` | test corrigé |
| 11 | **Boîte d'envoi** : `SELECT … FOR UPDATE` exige le droit UPDATE, refusé au rôle applicatif (tables en ajout seul) | test de bout en bout sur LocalStack (Lambda en erreur) | les droits F12 ont attrapé une erreur de conception | verrou consultatif de transaction |
| 12 | API Gateway transmet le corps en base64 selon le type de contenu | essai manuel sur LocalStack | — | décodage de `isBase64Encoded` |
| 13 | Vérificateur de traces trié par `id` au lieu de `seq` | évaluation de F13 sur la trace réelle (fausse alarme) | sous concurrence, l'identité est attribuée avant le verrou de chaîne | tri par `(chaîne, seq)` |
| 14 | Harnais de fuzzing qui cassait le corpus JSON (couverture bloquée à 44) | lecture des statistiques de couverture d'Atheris | le fuzzer n'atteignait jamais l'analyse du JSON | tout l'octet d'entrée sert de corps : couverture 80 |
| 15 | `cryptography` 50 et `psycopg-binary` 3.3 sans roue compatible | exécution | — | versions épinglées / plateforme `manylinux_2_28` |
| 16 | La rétrogradation de `cryptography` (46.0.3) réintroduisait des CVE | **pip-audit** | — | dépendances des Lambdas séparées (`requirements-lambda.txt`, cryptography 50.0.2 sous Linux : 0 vulnérabilité) ; l'outillage local (macOS 12) garde 46.0.7 et `filelock` 4.1.0, vulnérables mais non déployés |
| 17 | Tests de `decision_sync` qui ne vérifiaient qu'un sens de F16 | **test de mutation** | voir ci-dessous | 3 tests ajoutés |

## Ce qui n'a pas pu être fait, ou pas comme le cours le demande

| Point | Situation | Ce qu'il faudrait |
|---|---|---|
| **ProVerif** | modèles écrits ([models/proverif](../models/proverif)), **non exécutés** : le paquet opam exige `lablgtk` (gtk) et la compilation depuis les sources a été refusée par le garde-fou de l'environnement | `brew install gtk+ pkg-config && opam install proverif`, puis `make verifier` (les deux résultats attendus sont vérifiés par le script) |
| **Cedar Analysis CLI** (SMT) | non installée (Rust et cvc5 absents) ; remplacée par une **preuve par exhaustion** avec contrôle syntaxique du fragment | installer `cedar-policy-symcc` + cvc5 et ajouter la comparaison en CI |
| **Test différentiel cedarpy ↔ CLI Cedar** | remplacé par cedarpy ↔ φ sur entités concrètes aléatoires | idem |
| **IAM Access Analyzer** | impossible sans vrai compte AWS ; remplacé par un contrôle statique | exécuter `aws accessanalyzer validate-policy` / `check-no-new-access` sur un compte |
| **Terraform** | non installé ; l'infrastructure est déployée par un script boto3 | traduire `infra/deploy.py` en Terraform pour Access Analyzer |
| **Cognito** | absent de LocalStack sans compte ; remplacé par des jetons EdDSA émis par une Lambda dédiée (brique PyJWT + scrypt) | Cognito/OIDC en production |
| **Vrai Vola** | API confrontée à `doc/api.yml` le 1er janvier 2027 : l'API supposée était **fausse** (ni numéro du payeur, ni bénéficiaire, ni devise). Client et faux Vola réécrits, F7 affaiblie. Jamais exécuté contre le vrai serveur | un essai avec une clé de test et un vrai paiement (en particulier H-VOLA-7) |
| **Vivacité TLA+ à 2 références** | vérifiée à 1 référence (CI) ; à 2 références, l'exploration a été arrêtée après plus d'une heure, **sans résultat** | Apalache / TLAPS, ou plus de puissance de calcul |
| **SLO F17** | vrai à 1 requête à la fois (p99 ≈ 240 ms), **faux** à 2 en parallèle (p99 ≈ 1 s) sur LocalStack | mesure sur AWS réel ; LocalStack démarre un conteneur par requête concurrente |
| **Traduction malgache** | écrite par l'agent, **non relue** | relecture par un locuteur natif (exigence floue => revue humaine) |

## Test de mutation (séance 2) : tests libres vs tests dérivés des formules

*Mesures antérieures au passage à la vraie API de Vola (1er janvier 2027), non refaites depuis.*

Même code (`vola.py` + `decision_sync.py`, 153 mutants), deux suites :

| Suite | Tués | Score |
|---|---|---|
| Tests « libres » écrits par l'agent, par l'exemple ([tests/libres](../tests/libres)) | 63 | **41 %** |
| Tests dérivés des formules F7, F16, F18 | 93 | **61 %** |

(« Suspect » dans mutmut 2 = tué lentement : compté comme tué.)

### Analyse ciblée de `decision_sync.py` (40 mutants)

Avec les tests des formules, 14 mutants survivaient. Triage :

| Survivant | Verdict | Conséquence si c'était le vrai code |
|---|---|---|
| `Rejeter("deja_creditee", provisoire=True)` | **vrai trou** | déclaration relue et « rejetée provisoirement » sans fin : la faille de vivacité trouvée par TLC dans le modèle, non couverte par les tests du code |
| `Rejeter("payeur_different", provisoire=True)` | **vrai trou** | idem pour l'attaque de la séance 11 |
| `Rejeter("non_confirme", provisoire=True)` à 30 j | **vrai trou** | jamais d'issue définitive |
| motifs `"XX…XX"` (2) | **vrai trou** | message et vue du membre faux |
| `DELAI_REJET_PROVISOIRE = 3 / JOUR` | **vrai trou** | rejet provisoire (et SMS « non confirmé ») immédiatement après la déclaration |
| délais `4 * JOUR`, `31 * JOUR`, `JOUR = 86401` | trou mineur | les tests n'utilisaient les délais que symboliquement |
| `@dataclass(frozen=False)` (4), `Decision = None` | **équivalent** | aucune formule ne porte dessus |

Trois tests ont été ajoutés (`test_F16_rejet_definitif_exactement_dans_les_cas_prevus`,
`test_pas_de_rejet_avant_un_jour`, `test_valeurs_des_delais`). Résultat : **35/40 tués,
les 5 survivants sont équivalents**. Leçon : les tests dérivés de F16 n'en traduisaient
qu'un sens (« FAILED n'est jamais définitif ») ; l'autre sens (« dans tel cas, le rejet
EST définitif ») manquait. C'est le même défaut que l'implication au lieu de
l'équivalence en séance 10.

## Séance 2 : défauts trouvés par les tests de totalité, et corrigés

Détail, tests et mesures : [seance-2/README.md](../seance-2/README.md) (diapos 20–21 de `seance-2/cours.html`).

| Défaut | Trouvé par | Correction |
|---|---|---|
| `Pseudonymiseur._nom` : boucle sans fin au 2 701e membre, `GET /flux` indisponible pour tous | propriété de terminaison | sondage borné (`core/pseudonymes.py`) |
| `EtatTontine.limite(0)` rend l'échéance du dernier tour (`x[-1]`) | totalité sur 1..N | précondition, `IndexError` (`core/tontine.py`) |
| `ronde_balise` : division flottante, fausse au-delà de 2^53 s ; période 0 | totalité sur ℤ | `//`, précondition `periode > 0` (`core/tirage.py`) |
| `canonique` : `RecursionError` non déclarée | totalité | profondeur ≤ 64, `TypeError` (`core/canon.py`) |
| `test_aucun_secret_dans_la_sortie` : oracle trop fort (« mavo ») | lecture du contre-exemple | secrets marqués « § » |
| `scripts/mutation.sh` : mutant qui casse l'import compté survivant (mutmut 2) | application d'un survivant à la main | `scripts/pytest_pour_mutmut.sh` |
| B4 : réponse à une invitation acceptée après la clôture, tant que l'échéancier n'est pas passé | comparaison avec `../akandray` | `repondre_invitation` vérifie la date (`admissions_closes`), comme `admettre` |

Mesure de mutation refaite avec ce correctif : tests libres 67/153 (43,8 %), tests des formules 109/153 (71,2 %).
