"""TP séance 2 — squelette à compléter. Voir seance-2/tp/ENONCE.md.

Pour chaque TODO :
  1. écrire la formule (en commentaire, en logique du premier ordre) AVANT le code ;
  2. faire traduire la formule en propriété Hypothesis par l'agent ;
  3. relire : la propriété dit-elle la formule, toute la formule, rien que la formule ?
  4. lancer, et lire tout contre-exemple comme un modèle de la négation.

  HYPOTHESIS_PROFILE=rapide .venv/bin/python -m pytest -q seance-2/tp
"""
import uuid
from datetime import date

import pytest
from hypothesis import given, strategies as st

from akandray.core import tirage
from akandray.core.pseudonymes import flux_anonyme
from akandray.core.registre import Registre
from akandray.core.tontine import EtatTontine, Refus, normaliser_contact

# =============================================================================
# Exercice 2 — Erreurs intrinsèques au langage
#   ∀x ∈ Dom(f). f(x) termine ∧ (f(x) ∈ Img(f) ∨ f(x) lève E ∈ Déclarées(f))
# =============================================================================

# TODO 2a — tirage.ronde_balise(instant, genese, periode)
#   Dom = ?          (lire vola._instant : quelles dates Akandray accepte-t-il ?)
#   Spec = r ≥ 1 ∧ émise(r) > instant ∧ (r = 1 ∨ émise(r−1) ≤ instant)
#   Puis : que se passe-t-il si l'on élargit Dom à tous les entiers ? Pourquoi ?
def test_ronde_balise():
    pytest.skip("TODO 2a")


# TODO 2b — EtatTontine.limite(tour), avec EtatTontine("t", "T", 1000, date(2027, 1, 31), n, "u0", 0)
#   Dom = 1 ≤ tour ≤ n. Que DOIT faire limite(0) ? Que fait-elle ?
def test_limite():
    pytest.skip("TODO 2b")


# TODO 2c — flux_anonyme(evenements, cle) termine-t-il pour tout nombre de membres ?
#   Indice : combien de pseudonymes de membre différents Pseudonymiseur peut-il produire ?
#   Un test qui ne termine pas ne rend rien : prévoir un délai (signal.alarm).
def test_flux_anonyme_termine():
    pytest.skip("TODO 2c")


# TODO 2d — normaliser_contact(s) est totale sur les textes : valeur ou Refus, jamais autre chose.
#   Ajouter une propriété sur la valeur rendue (idempotence ?).
def test_normaliser_contact_total():
    pytest.skip("TODO 2d")


# =============================================================================
# Exercice 3 — Les formules de la séance 1, en propriétés
#   Registre(n, membres) ; R.crediter(ref, membre, montant, t) ; R.verser(graine) ; R.versements
# =============================================================================

membres_st = st.integers(5, 10).map(lambda n: [str(uuid.UUID(int=i + 1)) for i in range(n)])


# TODO 3a — F1 équité : ∀m ∈ Membres. |{t ∈ Tours : bénéficiaire(t) = m}| = 1
#   (après N versements, quelles que soient les graines du tirage)
def test_F1_equite():
    pytest.skip("TODO 3a")


# TODO 3b — F2 conservation : Σ crédits = Σ (net + frais) des versements + Σ crédits du tour ouvert
#   Attention : l'oracle ne doit PAS appeler les fonctions testées (R.cagnotte, R.frais...).
def test_F2_conservation():
    pytest.skip("TODO 3b")


# TODO 3c — F4 impayé : retard(m, k) ↔ payé(m, échéance(k)) < k · min
#   Écrire l'équivalence, pas l'implication. Combien de mutants l'implication laisse-t-elle survivre ?
def test_F4_impaye():
    pytest.skip("TODO 3c")
