# Séance 2 — Tester à partir d'une spécification

Un cours, puis un TP. Tout est mesuré sur le code d'`akandray-formel`, sans rien
installer de plus que `requirements.txt` (pytest, Hypothesis, mutmut).

| Fichier | Contenu |
|---|---|
| [cours.html](cours.html) | Diapos (22, dont 3 de bilan ; la 22 compare akandray et akandray-formel). Ouvrir dans un navigateur ; flèches pour avancer ; **Imprimer → PDF** donne une diapo par page. |
| [tp/ENONCE.md](tp/ENONCE.md) | Énoncé du TP (4 exercices) et livrable |
| [tp/test_a_completer.py](tp/test_a_completer.py), [tp/a_completer.feature](tp/a_completer.feature) | Squelettes donnés aux étudiants |
| [corrige/](corrige) | Corrigé enseignant : propriétés de totalité, sites manquants, scénarios Gherkin et leurs étapes |
| [demo/test_echelle_assertions.py](demo/test_echelle_assertions.py) | Quatre suites, toutes à 100 % de couverture, d'assertions croissantes |
| [outils/](outils) | `couverture.py` (couverture de lignes avec `sys.settrace`), `sites.py` (assertions implicites du langage), `gherkin.py` (mini-exécuteur Gherkin en français), `echelle.sh`, `mutation_libres_formules.sh`, `pytest_pour_mutmut.sh` |
| [resultats/](resultats) | Sorties des mesures citées dans les diapos |

## Commandes (depuis `akandray-formel/`)

```sh
export PYTHONPATH=src HYPOTHESIS_PROFILE=rapide
.venv/bin/python -m pytest -q seance-2/corrige seance-2/demo     # corrigé : vert
seance-2/outils/echelle.sh                                       # diapo 4  (≈ 1 min)
.venv/bin/python seance-2/outils/sites.py -- tests/unit tests/libres seance-2/corrige   # diapo 8 (≈ 4 min)
seance-2/outils/mutation_libres_formules.sh                      # diapo 12 (≈ 15 min)
```

`mutmut` modifie les fichiers de `src/` pendant la mesure, puis les restaure : ne pas
l'interrompre, et vérifier ensuite `git status src` (doit être vide).

## Mesures citées dans les diapos

Ces mesures et `resultats/` datent d'avant le passage à la vraie API de Vola (1er janvier 2027) ; elles n'ont pas été refaites.

| Mesure | Résultat |
|---|---|
| Échelle d'assertions sur `decider` (40 mutants), couverture 100 % à chaque niveau | niveaux 0 et 1 : 9 tués ; niveau 2 : 34 ; niveau 3 : 35 (5 survivants équivalents) |
| Couverture de lignes `vola.py` + `decision_sync.py` | tests libres 77,9 % ; tests des formules 97,1 % |
| Assertions implicites du code métier (`src/akandray/core`) | 120 sites ; tests existants 111 (92,5 %) ; avec le corrigé 120 (100 %) |
| Mutation, tests libres / tests des formules (153 mutants) | tests libres 67 tués (43,8 %) ; tests des formules 109 tués (71,2 %), dont 40 « suspects » et 2 en délai, comptés comme tués. Le rapport d'origine donnait 41 % / 61 %. |

## Défauts et pièges trouvés en préparant la séance, et leur correction

Les corrections sont dans `src/`, `tests/unit/`, `scripts/` et `.venv/bin/` (ce dernier hors dépôt).
Le TP se fait sur la **version d'origine** (commit `b90f368`), où les défauts sont encore présents :
sur cette version, les tests du corrigé qui les concernent échouent, et c'est ce que les étudiants doivent trouver.
Suite complète après corrections : 147 réussis, 7 ignorés (squelette du TP).


1. **`Pseudonymiseur._nom` ne termine pas** au-delà de 2 700 membres sur la plateforme (30 noms × 90 numéros).
   `GET /flux` pseudonymise les membres de toutes les tontines : le flux public devient indisponible pour tous.
   **Corrigé** : quelques tirages pseudo-aléatoires, puis un sondage borné sur un nombre à d chiffres avec
   9·10^(d−1) > noms déjà pris (un nom libre existe par les tiroirs). F11 conservée.
   Test : `corrige/test_erreurs_implicites.py::test_flux_anonyme_termine_au_dela_de_2700_membres` (6 000 membres).
2. **`EtatTontine.limite(0)`** rend l'échéance du dernier tour (`x[-1]` est valide en Python). Aucun appelant
   actuel ne passe 0 : défaut latent. **Corrigé** : précondition 1 ≤ tour ≤ N, sinon `IndexError`.
3. **`tirage.ronde_balise`** divise en flottant (`/`) : faux au-delà de 2⁵³ s. Hors du domaine actuel (≤ 2100) ;
   **Corrigé** : `//`, et précondition `periode` entier > 0 (`ValueError`).
4. **`canon.canonique`** lève `RecursionError` (non déclarée) sur une imbrication très profonde. **Corrigé** (décision prise) : profondeur ≤ 64, au-delà `TypeError` (l'erreur déclarée).
5. Les **rappels « deux jours avant »** (`tontine.py:387-392`, `traiter_echeances`, étape 3) n'étaient exécutés par aucun test existant. **Testé** : `test_rappels_deux_jours_avant` (le code était juste).
6. **`tests/unit/test_non_interference.py::test_aucun_secret_dans_la_sortie` échoue** : l'oracle est trop fort
   (un nom secret « mavo » est aussi une couleur de pseudonyme). C'est l'oracle qui a tort, pas le code. **Corrigé** : les secrets générés sont marqués « § ».
7. **mutmut 2 compte comme survivant un mutant qui fait planter l'import** (code de sortie 2) :
   `scripts/mutation.sh` sous-estimait donc les deux scores. **Corrigé** : `scripts/pytest_pour_mutmut.sh`, appelé par `scripts/mutation.sh`.
8. Le venv a été créé dans `~/Desktop/akandray-formel` puis déplacé : `.venv/bin/mutmut` a un shebang cassé.
   **Corrigé** : les 19 lanceurs de `.venv/bin` pointent vers `~/secu1/akandray-formel/.venv`.
9. **Mesurer la couverture pendant qu'un test Hypothesis échoue fausse la mesure** : la phase « explain »
   d'Hypothesis installe son propre `sys.settrace` et ne rend pas la main au traceur de couverture.
   `outils/couverture.py` le réinstalle avant chaque test.
10. **Bug B3 (dernier ami admis le soir de la première échéance)**. **Corrigé** avec la formule
    `∀T. Démarrée(T) → démarrage(T) ≤ échéance(T, 1) − Δ` (F15b) : création refusée si la 1re échéance est trop proche,
    admissions closes et expiration à `échéance(1) − Δ`. **Δ = 14 jours est un choix humain, fait manuellement** :
    aucun outil ne peut le fixer, il doit être validé par le client (`DELAI_DEMARRAGE` dans `tontine.py`).
    Le test e2e crée maintenant sa tontine à 30 jours au lieu de 10 (non relancé : il demande Docker et LocalStack).
11. **Bug B4 (réponse à une invitation après la clôture)** : `repondre_invitation` ne vérifiait que le statut,
    qui ne passe à « expirée » qu'au passage horaire de l'échéancier. Sans conséquence sur l'argent (`admettre`
    refuse), mais l'invité voyait sa réponse enregistrée. **Corrigé** : la date est vérifiée, refus `admissions_closes`.
    Test : `tests/unit/test_tontine.py::test_B4_pas_de_reponse_apres_la_cloture_des_admissions`.

## Comparaison akandray / akandray-formel (diapo 22)

Les nouveaux défauts N1 à N5 sont rejoués sur le vrai code des deux projets, à côté de B1–B4 et K1–K7 :

```sh
../akandray/.venv/bin/python comparaison/demo_django.py           # Django (base SQLite de test temporaire)
PYTHONPATH=src .venv/bin/python comparaison/demo_formel.py        # formel corrigé
```
Pour la colonne « formel, d'origine » : extraire `src/` du commit `b90f368` et lancer `demo_formel.py` dessus.
Détail dans [comparaison/RAPPORT.md](../comparaison/RAPPORT.md).
