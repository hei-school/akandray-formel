"""F13 — la chaîne d'empreintes détecte toute falsification d'un maillon (séance 10)."""
import dataclasses

from hypothesis import given, strategies as st

from akandray.core.chaine import GENESE, Maillon, empreinte, premier_maillon_invalide


def construire(contenus, chaine="tontine:x"):
    prec, ms = GENESE, []
    for i, (t, c) in enumerate(contenus):
        h = empreinte(prec, i + 1, chaine, t, c)
        ms.append(Maillon(i + 1, chaine, t, c, prec, h))
        prec = h
    return ms


contenus_st = st.lists(st.tuples(st.sampled_from(["credit", "tirage", "frais"]), st.text(max_size=30)),
                       min_size=1, max_size=15)


@given(contenus_st)
def test_chaine_intacte_valide(cs):
    assert premier_maillon_invalide(construire(cs)) is None


@given(contenus_st, st.data())
def test_toute_modification_est_detectee(cs, data):
    ms = construire(cs)
    i = data.draw(st.integers(0, len(ms) - 1))
    champ = data.draw(st.sampled_from(["type", "contenu", "seq", "chaine"]))
    m = ms[i]
    nouveau = {"type": m.type + "x", "contenu": m.contenu + " ", "seq": m.seq + 1, "chaine": m.chaine + "y"}[champ]
    ms[i] = dataclasses.replace(m, **{champ: nouveau})
    assert premier_maillon_invalide(ms) == i


@given(contenus_st, st.data())
def test_suppression_ou_reordonnancement_detecte(cs, data):
    ms = construire(cs)
    if len(ms) >= 2:
        i = data.draw(st.integers(0, len(ms) - 2))
        assert premier_maillon_invalide(ms[:i] + ms[i + 1:]) is not None
        ms2 = list(ms)
        ms2[i], ms2[i + 1] = ms2[i + 1], ms2[i]
        assert premier_maillon_invalide(ms2) is not None


@given(contenus_st, st.data())
def test_recalcul_complet_change_la_tete(cs, data):
    """Un administrateur qui réécrit un maillon ET recalcule toute la suite obtient une chaîne valide,
    mais sa tête change : c'est pourquoi la tête est ancrée dans S3 (Object Lock) et montrée aux membres."""
    ms = construire(cs)
    i = data.draw(st.integers(0, len(ms) - 1))
    falsifie = list(cs)
    falsifie[i] = (cs[i][0], cs[i][1] + "!")
    ms2 = construire(falsifie)
    assert premier_maillon_invalide(ms2) is None
    assert ms2[-1].empreinte != ms[-1].empreinte
