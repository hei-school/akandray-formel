# Quoi lire pour juger le niveau de confiance

Le principe du cours : **l'humain relit la spécification et la traduction ; les outils
vérifient le reste.** Inutile de relire tout le code. Il faut lire les fichiers ci-dessous,
dans cet ordre, et vérifier à chaque fois que **la traduction dit bien ce que dit la
formule**. Si une traduction est fausse ou trop faible, la preuve ne garantit rien.

Durée estimée : 2 à 3 heures pour l'ensemble, 45 minutes pour la partie ★.

## 1. Les exigences et leur classement (15 min) ★

- [docs/00-exigences.md](docs/00-exigences.md) : chaque exigence, sa place dans la grille, et **les 8 choix faits sur des points ambigus**. Ces choix sont à valider en premier : une preuve d'une mauvaise règle ne vaut rien.
- [docs/02-hypotheses.md](docs/02-hypotheses.md) : les axiomes sous lesquels tout est prouvé. Les lignes marquées *(supposé)* sont les plus fragiles, en particulier H-VOLA-7 (l'heure de paiement rapportée par Vola est peut-être décalée de 3 h) et H-VOLA-8.

## 2. La spécification (20 min) ★

- [docs/01-specification.md](docs/01-specification.md) : les formules F1 à F20, chacune avec sa traduction et ce qui la vérifie.

## 3. Les traductions à relire, par niveau de garantie

### Prouvé (Dafny) : l'argent ★
| Lire | Pour vérifier que… |
|---|---|
| [core/dafny/Akandray.dfy](core/dafny/Akandray.dfy) : `Valid`, `Conservation`, `FairnessAtEnd`, `Fee`/`FeeBounds`, `Late`/`RegularizationClearsArrears`, `TryCreditIdempotent` | chaque `ensures` est bien F1, F2, F3, F4 ou F5. **Les corps des lemmes n'ont pas besoin d'être relus** : Dafny les vérifie (63 obligations, 0 hypothèse contradictoire) |
| [core/dafny/vacuite/SpecVide.dfy](core/dafny/vacuite/SpecVide.dfy) | la démonstration qu'une précondition contradictoire « prouve » n'importe quoi, et que la CI le détecte |
| [src/akandray/core/registre.py](src/akandray/core/registre.py) | l'adaptateur entre Python et le code extrait. Il **n'est pas prouvé**, pas plus que le compilateur Dafny→Python |
| [tests/unit/test_registre_proprietes.py](tests/unit/test_registre_proprietes.py) | les oracles sont écrits **à partir des formules**, sans appeler Dafny. Ils testent le code réellement exécuté |

### Vérifié par modèle (TLC) : la synchronisation avec Vola ★
| Lire | Pour vérifier que… |
|---|---|
| [models/tla/VolaSync.tla](models/tla/VolaSync.tla) : `PasDeDoubleCredit`, `Correspondance`, `ContratVola`, `Vivacite`, `ArgentJamaisPerdu`, et surtout `Fairness` | les propriétés sont F5, F6, F7 et F16, et les hypothèses d'équité (H-AWS-2) sont **acceptables** : elles ont été ajoutées après deux contre-exemples |
| [src/akandray/lambdas/sync_vola.py](src/akandray/lambdas/sync_vola.py) + [src/akandray/core/decision_sync.py](src/akandray/core/decision_sync.py) | le code fait bien « lire hors verrou, puis décider dans une seule transaction », comme l'action `Decider` du modèle. **C'est l'écart entre modèle et code** : il est couvert par des tests, pas par une preuve |
| [tests/integration/test_concurrence.py](tests/integration/test_concurrence.py) | 16 Lambdas concurrentes sur le vrai PostgreSQL : un seul crédit |

Portée du modèle : 2 membres, 1 référence (vivacité) ; 2 Lambdas concurrentes (sûreté). Deux variantes bogguées **doivent** échouer, et échouent. Une troisième configuration (`sans_payeur`) montre que la F7 d'origine est **fausse** : ★ un membre peut se faire créditer le paiement d'un autre s'il le déclare avant lui ([docs/03-menaces.md](docs/03-menaces.md), limite 3).

### Équivalence prouvée par exhaustion : les droits d'accès ★
| Lire | Pour vérifier que… |
|---|---|
| [models/cedar/reference.cedar](models/cedar/reference.cedar) | c'est la transcription **littérale** du tableau F10 |
| la fonction `phi` de [models/cedar/equivalence.py](models/cedar/equivalence.py) | idem, en Python |
| le commentaire d'en-tête du même fichier | l'argument qui fait de l'exhaustion une preuve (fragment sans quantificateur, contrôlé syntaxiquement). **Ce n'est pas l'outil SMT du cours**, que je n'ai pas pu installer |
| [tests/unit/test_cedar.py](tests/unit/test_cedar.py) | la CI rejette les élargissements de droits et la politique qui refuse tout |

La politique de production ([src/akandray/authz/policies.cedar](src/akandray/authz/policies.cedar)) n'a **pas besoin d'être relue** : elle est prouvée équivalente.

### Testé par paires : la confidentialité (non-interférence)
- [src/akandray/core/pseudonymes.py](src/akandray/core/pseudonymes.py) : `CHAMPS_PUBLICS` **est** la définition de `pub(s)`. C'est la ligne à relire : tout champ ajouté ici devient public.
- [tests/unit/test_non_interference.py](tests/unit/test_non_interference.py) et la partie « non-interférence des erreurs » de [tests/e2e/test_scenario.py](tests/e2e/test_scenario.py).
- Limites : [docs/03-menaces.md](docs/03-menaces.md), section « Limites connues ». Le temps de réponse n'est **pas** couvert.

### Contraintes de la base : l'historique définitif
- [db/tests/01_immutabilite.sql](db/tests/01_immutabilite.sql) : 32 assertions pgTAP.
- [db/tests/02_falsification_admin.sql](db/tests/02_falsification_admin.sql) : un administrateur réécrit l'historique, y compris toutes les empreintes ; seule l'ancre S3 le trahit.

### Tests et fuzzing : le lecteur Vola
- [tests/unit/test_vola.py](tests/unit/test_vola.py) (F18) et [fuzz/fuzz_vola.py](fuzz/fuzz_vola.py) : aucun crash. Le lecteur suit un extrait de la vraie API ([docs/vola-api.yml](docs/vola-api.yml)), mais n'a jamais parlé au vrai serveur.

### Exemples et revue humaine : à relire vous-même
- `.venv/bin/python -m pytest -s tests/unit/test_messages.py::test_exemples_pour_revue_humaine` affiche tous les SMS en malgache et en français. **Le malgache n'a été relu par personne.**
- L'application : http://localhost:4566/akandray-web/index.html après `make deployer`.

## 4. Ce que l'agent a raté, et ce qui ne marche pas (15 min) ★

- [docs/04-rapport.md](docs/04-rapport.md) : 17 erreurs de l'agent et l'outil qui a attrapé chacune, puis **ce qui n'a pas pu être fait** (ProVerif non exécuté, outils Cedar SMT et IAM Access Analyzer indisponibles, objectif de latence faux en parallèle sur LocalStack).

## Résumé des résultats (29 nov. 2026 ; lignes marquées † refaites le 1er janv. 2027 avec la vraie API de Vola)

| Vérification | Résultat |
|---|---|
| Dafny 4.11 : F1–F5 | 63/63 obligations, 0 hypothèse contradictoire |
| Dafny : spécification vide de sens | signalée (attendu) |
| Tests de propriétés et exemples † | 130 réussis |
| TLC : sûreté (2 Lambdas concurrentes, pannes) † | aucune erreur, 24 952 états |
| TLC : vivacité + argent jamais perdu † | aucune erreur (1 référence) |
| TLC : double crédit / crédit au second déclarant réintroduits † | trouvés (attendu) |
| TLC : F7 forte (« seul le payeur est crédité ») † | **fausse**, risque accepté |
| Cedar : production ≡ référence ≡ φ | équivalent sur 934 requêtes abstraites ; 7 élargissements rejetés |
| pgTAP | 36/36 |
| Concurrence réelle (PostgreSQL + PgBouncer) | 4/4 |
| `scripts/verify.sh --complet` | toutes les étapes OK sauf ProVerif (non exécuté) |
| Bout en bout LocalStack 4.14.0 (sans compte) | réussi : 5 mois, retard, régularisation, vol de référence, Lambda tuée, non-membre, administrateur |
| Formules sur la trace réelle (F1 F2 F3 F5 F7 F13 F16) † | vraies, sur une base neuve (la pile de test est éphémère) |
| Fuzzing Atheris † | 50 000 entrées, 0 crash |
| Mutation : tests libres / tests des formules | 43,8 % / 71,2 % (mesure refaite en séance 2, mutmut corrigé) ; `decision_sync` : 100 % des mutants non équivalents |
| SLO F17 (p99 ≤ 300 ms) | vrai à 1 requête à la fois, **faux** à 2 |
| ProVerif | **non exécuté** (installation impossible ici) |
