"""Quatre suites de tests de `decider` (decision_sync.py), qui couvrent TOUTES 100 % des lignes.

Elles ne diffèrent que par leurs assertions. Le test de mutation les départage :
  seance-2/outils/echelle.sh

  niveau 0 : on appelle, on ne vérifie rien            (« ça ne plante pas »)
  niveau 1 : on vérifie le TYPE de la décision         (« ça rend une décision »)
  niveau 2 : on vérifie la décision EXACTE sur 7 exemples choisis
  niveau 3 : on vérifie la FORMULE F16 dans les deux sens, sur des entrées générées
"""
import os

from hypothesis import given, strategies as st

from akandray.core.decision_sync import Attendre, Crediter, Rejeter, Terminer, decider
from akandray.core.vola import Inconnue, TransactionVola

NIVEAU = int(os.environ.get("NIVEAU", "3"))
JOUR = 86400  # valeurs de la SPÉCIFICATION, pas importées du code testé
TEL = "soa@exemple.mg"          # identité du déclarant : son email, celui transmis à Vola
AUTRE = "rabe@exemple.mg"


def tx(statut, payeur=TEL, montant=10_000, paye_le=7):
    return TransactionVola("MP261129.0001", statut, montant, payeur, paye_le, paye_le)


# Les 7 appels qui exécutent chaque ligne de decider (100 % de couverture).
CAS = [
    ((0, tx("SUCCEEDED"), TEL, "cette_declaration", False), Terminer()),
    ((0, tx("SUCCEEDED"), TEL, "autre", False), Rejeter("deja_creditee", False)),
    ((0, tx("SUCCEEDED", payeur=AUTRE), TEL, None, False), Rejeter("payeur_different", False)),
    ((0, tx("SUCCEEDED"), TEL, None, False), Crediter(10_000, 7)),
    ((30 * JOUR, tx("FAILED"), TEL, None, True), Rejeter("non_confirme", False)),
    ((3 * JOUR, tx("VERIFYING"), TEL, None, False), Rejeter("non_confirme", True)),
    ((0, None, TEL, None, False), Attendre()),
]


def test_niveau_0_appeler_sans_verifier():
    for args, _ in CAS:
        decider(*args)


def test_niveau_1_type_de_la_decision():
    if NIVEAU < 1:
        return
    for args, _ in CAS:
        assert isinstance(decider(*args), (Crediter, Rejeter, Attendre, Terminer))


def test_niveau_2_decision_exacte_sur_exemples():
    if NIVEAU < 2:
        return
    for args, attendu in CAS:
        assert decider(*args) == attendu


# ---- niveau 3 : la formule, générée -----------------------------------------
# F16 (contrat d'usage de Vola) et sa réciproque, écrites en logique :
#   définitif(d) ↔ crédit_existant = autre
#                 ∨ (SUCCEEDED ∧ payeur ≠ déclarant)
#                 ∨ (¬crédit ∧ ¬(SUCCEEDED ∧ payeur = déclarant) ∧ âge ≥ 30 j)
#   provisoire(d) ↔ ¬définitif ∧ ¬crédit ∧ âge ≥ 3 j ∧ ¬déjà_provisoire ∧ …
# On teste l'équivalence, pas l'implication : un seul sens laisse survivre
# les mutants qui changent provisoire=False en provisoire=True.

observations = st.one_of(
    st.none(),
    st.builds(Inconnue, st.just("MP261129.0001")),
    st.builds(tx, st.sampled_from(["VERIFYING", "SUCCEEDED", "FAILED"]), st.sampled_from([TEL, AUTRE]),
              st.integers(1, 10**10), st.integers(0, 10**10)),
)
# Valeurs limites de la spécification (3 j et 30 j), écrites EN DUR : si on importait
# DELAI_ABANDON du code, un mutant qui le change déplacerait aussi nos limites.
ages = st.one_of(st.integers(0, 60 * JOUR),
                 st.sampled_from([3 * JOUR - 1, 3 * JOUR, 30 * JOUR - 1, 30 * JOUR]))


@given(ages, observations, st.sampled_from([None, "cette_declaration", "autre"]), st.booleans())
def test_niveau_3_formule_F16_dans_les_deux_sens(age, obs, credit, deja):
    if NIVEAU < 3:
        return
    d = decider(age, obs, TEL, credit, deja)
    reussi = isinstance(obs, TransactionVola) and obs.statut == "SUCCEEDED"
    bon_payeur = reussi and obs.email == TEL
    if credit == "cette_declaration":
        assert d == Terminer()
    elif credit == "autre":
        assert d == Rejeter("deja_creditee", False)
    elif reussi and not bon_payeur:
        assert d == Rejeter("payeur_different", False)
    elif bon_payeur:
        assert d == Crediter(obs.montant, obs.paye_le)
    elif age >= 30 * 86400:
        assert d == Rejeter("non_confirme", False)
    elif age >= 3 * 86400 and not deja:
        assert d == Rejeter("non_confirme", True)
    else:
        assert d == Attendre()
