"""Décision de synchronisation : F7 (correspondance) et F16 (contrat Vola), au niveau du code.

Le modèle TLA+ vérifie la CONCEPTION (tous les entrelacements). Ces tests
vérifient que le CODE de la décision est celui du modèle.
"""
from hypothesis import given, strategies as st

from akandray.core.decision_sync import (DELAI_ABANDON, DELAI_REJET_PROVISOIRE, Attendre, Crediter, Rejeter,
                                         Terminer, decider, premieres_declarations)
from akandray.core.vola import Inconnue, TransactionVola

MOI = "soa@exemple.mg"       # identité du déclarant : son email, celui transmis à Vola
AUTRE = "rabe@exemple.mg"

obs_st = st.one_of(
    st.none(),
    st.builds(Inconnue, st.just("MP000001")),
    st.builds(TransactionVola, st.just("MP000001"), st.sampled_from(["VERIFYING", "SUCCEEDED", "FAILED"]),
              st.integers(1, 10**6), st.sampled_from([MOI, AUTRE]),
              st.integers(0, 10**9), st.integers(0, 10**9)))


@given(st.integers(0, 60 * 86400), obs_st, st.sampled_from([None, "autre", "cette_declaration"]), st.booleans())
def test_F7_credit_seulement_si_vola_confirme_pour_le_declarant(age, obs, existant, rp):
    d = decider(age, obs, MOI, existant, rp)
    if isinstance(d, Crediter):
        assert isinstance(obs, TransactionVola) and obs.statut == "SUCCEEDED" and obs.email == MOI
        assert existant is None                         # F5 : jamais si la référence est déjà créditée
        assert d.montant == obs.montant


@given(st.integers(0, DELAI_ABANDON - 1), st.sampled_from(["FAILED", "VERIFYING"]), st.booleans())
def test_F16_failed_n_est_jamais_definitif_avant_le_delai(age, statut, rp):
    obs = TransactionVola("MP000001", statut, 1000, MOI, 0, 0)
    d = decider(age, obs, MOI, None, rp)
    assert not (isinstance(d, Rejeter) and not d.provisoire)


@given(obs_st, st.booleans())
def test_F6_apres_le_delai_toujours_une_issue(obs, rp):
    d = decider(DELAI_ABANDON, obs, MOI, None, rp)
    assert isinstance(d, (Crediter, Rejeter))


def test_rejet_provisoire_puis_credit_possible():
    obs_failed = TransactionVola("MP000001", "FAILED", 1000, MOI, 0, 0)
    assert decider(DELAI_REJET_PROVISOIRE, obs_failed, MOI, None, False) == Rejeter("non_confirme", True)
    assert decider(DELAI_REJET_PROVISOIRE + 1, obs_failed, MOI, None, True) == Attendre()
    obs_ok = obs_failed.__class__(*(list(obs_failed.__dict__.values())[:1] + ["SUCCEEDED"] +
                                    list(obs_failed.__dict__.values())[2:]))
    assert decider(DELAI_REJET_PROVISOIRE + 2, obs_ok, MOI, None, True) == Crediter(1000, 0)


def test_deja_creditee_par_cette_declaration():
    assert decider(0, None, MOI, "cette_declaration", False) == Terminer()


# ---------------------------------------------------------------------------
# Ajoutés après le test de mutation (docs/04-rapport.md) : 8 mutants survivaient,
# dont « rejet définitif -> provisoire », qui recrée la faille de vivacité que TLC
# avait trouvée dans le modèle (déclaration relue et rejetée sans fin).
# ---------------------------------------------------------------------------

@given(st.integers(0, 60 * 86400), obs_st, st.sampled_from([None, "autre"]), st.booleans())
def test_F16_rejet_definitif_exactement_dans_les_cas_prevus(age, obs, existant, rp):
    """rejet_définitif ↔ créditée_ailleurs ∨ (SUCCEEDED ∧ payeur ≠ déclarant) ∨ (âge ≥ 30 j ∧ ¬SUCCEEDED-ok)."""
    d = decider(age, obs, MOI, existant, rp)
    succes = isinstance(obs, TransactionVola) and obs.statut == "SUCCEEDED"
    attendu = None
    if existant == "autre":
        attendu = "deja_creditee"
    elif succes and obs.email != MOI:
        attendu = "payeur_different"
    elif not succes and age >= 30 * 86400:
        attendu = "non_confirme"
    if attendu:
        assert d == Rejeter(attendu, provisoire=False)
    else:
        assert not (isinstance(d, Rejeter) and not d.provisoire)


@given(st.integers(0, 86400 - 1), obs_st, st.booleans())
def test_pas_de_rejet_avant_un_jour(age, obs, rp):
    """« Vola confirme jusqu'à un jour » : aucun rejet pour simple absence de confirmation avant 1 jour."""
    d = decider(age, obs, MOI, None, rp)
    assert not (isinstance(d, Rejeter) and d.motif == "non_confirme")


def test_valeurs_des_delais():
    obs = TransactionVola("MP000001", "FAILED", 1000, MOI, 0, 0)
    assert decider(3 * 86400 - 1, obs, MOI, None, False) == Attendre()
    assert decider(3 * 86400, obs, MOI, None, False) == Rejeter("non_confirme", True)
    assert decider(30 * 86400 - 1, obs, MOI, None, True) == Attendre()
    assert decider(30 * 86400, obs, MOI, None, True) == Rejeter("non_confirme", False)


@given(st.lists(st.sampled_from(["MP000001", "MP000002", "MP000003"]), max_size=12))
def test_F7_une_seule_declaration_par_reference_la_plus_ancienne(refs):
    en_cours = [("tontine:x", f"d{i}", r) for i, r in enumerate(refs)]
    assert premieres_declarations(en_cours) == {f"d{refs.index(r)}" for r in set(refs)}
