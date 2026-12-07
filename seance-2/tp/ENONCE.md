# Séance 2 — TP : tester à partir d'une spécification

**Durée** : 1 h 15 en salle, à terminer en travail personnel.
**Code** : `akandray-formel`, tel que construit par l'agent.
**Livrable** (note individuelle) : une fiche qui contient, pour chaque exercice, les formules
écrites, les propriétés obtenues, ce que la relecture a corrigé, et les chiffres mesurés.

**Version du code** : le TP se fait sur la version d'origine d'Akandray, celle que l'agent a livrée
(commit `b90f368`). Les défauts que l'exercice 2 fait chercher y sont encore présents :

```sh
# dans votre copie d'akandray-formel, qui contient seance-2/ :
git checkout b90f368 -- src tests scripts
```

Toutes les commandes se lancent depuis `akandray-formel/` :

```sh
export PYTHONPATH=src HYPOTHESIS_PROFILE=rapide
```

Règle du TP : **la formule s'écrit avant le test**. L'agent traduit la formule ; vous
relisez la traduction ; l'outil juge. Un test écrit sans formule ne compte pas.

---

## Exercice 1 — Ce que la couverture ne dit pas (15 min)

1. Mesurez la couverture de lignes de `vola.py` et `decision_sync.py` par les tests libres de
   l'agent, puis par les tests dérivés des formules :
   ```sh
   .venv/bin/python seance-2/outils/couverture.py --cible src/akandray/core/vola.py \
       --cible src/akandray/core/decision_sync.py -- tests/libres
   .venv/bin/python seance-2/outils/couverture.py --cible src/akandray/core/vola.py \
       --cible src/akandray/core/decision_sync.py -- tests/unit/test_vola.py tests/unit/test_decision_sync.py
   ```
2. Lisez `seance-2/demo/test_echelle_assertions.py` : quatre suites qui exécutent les mêmes
   lignes de `decider`, avec des assertions de plus en plus fortes. **Avant** de lancer,
   pariez sur le score de mutation de chaque niveau. Puis :
   ```sh
   seance-2/outils/echelle.sh
   ```
3. Le niveau 0 n'a **aucune** assertion et tue pourtant des mutants. Lesquels, et qui les
   a tués ? (Lisez `seance-2/resultats/survivants-niveau-0.txt` et `mutmut show <id>`.)

**À rendre** : le tableau couverture / score par niveau, et une phrase qui explique l'écart.

## Exercice 2 — Les erreurs que le langage ajoute à votre code (20 min)

1. Inventoriez les assertions implicites du code métier, puis mesurez lesquelles les tests
   existants exécutent :
   ```sh
   .venv/bin/python seance-2/outils/sites.py
   .venv/bin/python seance-2/outils/sites.py -- tests/unit tests/libres
   ```
   Pour chaque site jamais exécuté : à quelle **exigence** correspond la ligne ?
2. Complétez les TODO 2a à 2d de `seance-2/tp/test_a_completer.py`. Pour chaque fonction,
   écrivez d'abord, en logique :
   - `Dom(f)` : les entrées pour lesquelles la fonction doit marcher ;
   - `Déclarées(f)` : les exceptions qu'elle a le droit de lever ;
   - la propriété `∀x ∈ Dom(f). f(x)↓ ∧ (f(x) ∈ Img(f) ∨ exception ∈ Déclarées(f))`.
3. Deux de ces fonctions ont un défaut. Pour chacun : est-il **dans** le domaine (bug à
   corriger) ou **hors** du domaine (décision à prendre dans la spécification) ?
4. Relancez `sites.py` avec vos tests : atteignez-vous 100 % des sites ? Est-ce que 100 %
   des sites exécutés veut dire 100 % des préconditions vérifiées ?

**À rendre** : les quatre `Dom` / `Déclarées`, les défauts trouvés avec le contre-exemple
réduit par Hypothesis, et votre classement dans/hors domaine.

## Exercice 3 — Les formules de la séance 1 deviennent des propriétés (20 min)

1. Donnez à l'agent vos trois formules de la séance 1 (équité, conservation, impayé) et
   faites-les traduire en propriétés Hypothesis (TODO 3a à 3c). Consigne à lui donner :
   *l'oracle ne doit appeler aucune fonction du code testé*.
2. Relisez chaque propriété contre sa formule : quantificateurs (que génère-t-on ?),
   sens de l'implication (→ ou ↔ ?), bornes (5 ≤ N ≤ 10 ?), et ce que l'oracle importe.
3. Comparez par mutation les tests libres de l'agent et les tests dérivés des formules :
   ```sh
   seance-2/outils/mutation_libres_formules.sh
   ```
   Triez cinq survivants : **vrai trou** (écrire le test qui manque), **équivalent**
   (aucune formule ne le distingue), ou **hors spécification** (la formule manque).

**À rendre** : les trois propriétés, les corrections faites à la relecture, les deux scores,
et le triage des cinq survivants.

## Exercice 4 — Des scénarios en langage naturel aux formules (20 min)

1. Lisez `seance-2/corrige/akandray.feature` et `test_fonctionnel.py`. Le scénario
   B3 (« le dernier ami admis le soir de la première échéance ») échoue sur la version d'origine :
   quelle formule exprime-t-il, et quelle valeur de Δ faut-il demander
   au client ?
2. Complétez `seance-2/tp/a_completer.feature` (TODO 4a à 4c) et écrivez les définitions
   d'étapes. Faites-les écrire par l'agent, puis **vérifiez qu'un scénario faux échoue**
   (changez un chiffre) : une définition d'étape vide fait passer n'importe quel scénario.
3. Pour le plan de scénario du calendrier (4b) : écrivez la formule ∀ dont les lignes
   d'exemples sont des instances, puis la propriété Hypothesis. Qu'apporte chacun ?

**À rendre** : les scénarios, les définitions d'étapes relues, et la formule du 4b.

---

## Pour aller plus loin (travail personnel)

- Le test `tests/unit/test_non_interference.py::test_aucun_secret_dans_la_sortie` échoue.
  Lisez le contre-exemple réduit par Hypothesis comme un modèle de la négation : qui a tort,
  le code ou l'oracle ? Corrigez celui qui a tort.
- `scripts/mutation.sh` (le script d'origine de l'agent) compte-t-il correctement les mutants
  qui font planter l'import ? Comparez avec `seance-2/outils/pytest_pour_mutmut.sh`.
- Le module de calcul est prouvé en Dafny (séance 3). Quelles assertions implicites de
  l'exercice 2 Dafny vérifie-t-il à votre place ?
