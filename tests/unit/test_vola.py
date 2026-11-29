"""F18 — lecteur Vola : toute réponse invalide est rejetée, sans effet (séance 4).

Les tests dérivés de la formule vérifient :
  (a) toute réponse valide générée est lue exactement (aller-retour) ;
  (b) toute réponse altérée est soit rejetée par VolaInvalide, soit lue à
      l'identique d'une réponse valide — jamais une autre exception ;
  (c) aucune réponse, même aberrante, ne fait lever autre chose que
      VolaInvalide / VolaIndisponible (pas de crash = pas d'effet partiel).
"""
import json
from datetime import datetime, timedelta, timezone

import pytest
from hypothesis import given, strategies as st

from akandray.core.vola import (Inconnue, TransactionVola, VolaIndisponible, VolaInvalide, est_numero_orange,
                                lire_reponse_vola, normaliser_msisdn)

AKANDRAY = "+261320000001"
ref_st = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-", min_size=6, max_size=40)
msisdn_st = st.builds(lambda p, n: f"+261{p}{n:07d}", st.sampled_from(["32", "33", "34", "37", "38"]),
                      st.integers(0, 9_999_999))
dates_st = st.datetimes(min_value=datetime(2021, 1, 1), max_value=datetime(2099, 1, 1),
                        timezones=st.just(timezone(timedelta(hours=3))))


@st.composite
def reponses_valides(draw):
    d = {
        "reference": draw(ref_st),
        "status": draw(st.sampled_from(["PENDING", "SUCCEEDED", "FAILED"])),
        "amount": draw(st.integers(1, 10_000_000_000)),
        "currency": "MGA",
        "payer_msisdn": draw(msisdn_st),
        "payee_msisdn": AKANDRAY,
        "transaction_date": draw(dates_st).isoformat(),
        "updated_at": draw(dates_st).isoformat(),
    }
    return d


@given(reponses_valides())
def test_aller_retour(d):
    t = lire_reponse_vola(200, json.dumps(d).encode(), d["reference"], AKANDRAY)
    assert isinstance(t, TransactionVola)
    assert (t.reference, t.statut, t.montant, t.payeur) == (d["reference"], d["status"], d["amount"],
                                                           normaliser_msisdn(d["payer_msisdn"]))
    assert t.paye_le == int(datetime.fromisoformat(d["transaction_date"]).timestamp())


ALTERATIONS = {
    "reference": ["AUTRE-REF-1", "", None, 12, "x" * 41],
    "status": ["succeeded", "DONE", None, 1, True],
    "amount": [0, -5, 1.5, "1000", True, None, 10**12, 1e3],
    "currency": ["EUR", None, "mga"],
    "payer_msisdn": ["", "123", None, 261341234567, "+33612345678"],
    "payee_msisdn": ["+261340000002", None],
    "transaction_date": ["2026-11-29", "hier", None, "2026-11-29T10:00:00", "1900-01-01T00:00:00+03:00"],
    "updated_at": [None, "x"],
}


@given(reponses_valides(), st.sampled_from(sorted(ALTERATIONS)), st.data())
def test_toute_alteration_est_rejetee(d, champ, data):
    d2 = dict(d)
    d2[champ] = data.draw(st.sampled_from(ALTERATIONS[champ]))
    with pytest.raises(VolaInvalide):
        lire_reponse_vola(200, json.dumps(d2).encode(), d["reference"], AKANDRAY)


@given(reponses_valides(), st.sampled_from(sorted(ALTERATIONS)))
def test_champ_manquant_rejete(d, champ):
    d2 = {k: v for k, v in d.items() if k != champ}
    with pytest.raises(VolaInvalide):
        lire_reponse_vola(200, json.dumps(d2).encode(), d["reference"], AKANDRAY)


@given(st.binary(max_size=2000), st.integers(100, 599))
def test_octets_quelconques_jamais_de_crash(corps, code):
    try:
        r = lire_reponse_vola(code, corps, "MP261129.0001", AKANDRAY)
        assert isinstance(r, (TransactionVola, Inconnue))
    except (VolaInvalide, VolaIndisponible):
        pass


@given(st.recursive(st.none() | st.booleans() | st.integers() | st.floats() | st.text(),
                    lambda c: st.lists(c, max_size=4) | st.dictionaries(st.text(max_size=8), c, max_size=4),
                    max_leaves=30))
def test_json_quelconque_jamais_de_crash(doc):
    try:
        lire_reponse_vola(200, json.dumps(doc).encode(), "MP261129.0001", AKANDRAY)
    except VolaInvalide:
        pass


def test_cles_dupliquees_rejetees():
    corps = b'{"reference":"MP261129.0001","reference":"MP261129.0001"}'
    with pytest.raises(VolaInvalide):
        lire_reponse_vola(200, corps, "MP261129.0001", AKANDRAY)


def test_404_signifie_inconnue_pas_rejet():
    assert isinstance(lire_reponse_vola(404, b"{}", "MP261129.0001", AKANDRAY), Inconnue)


def test_corps_trop_grand():
    with pytest.raises(VolaInvalide):
        lire_reponse_vola(200, b" " * 20000, "MP261129.0001", AKANDRAY)


@pytest.mark.parametrize("brut,attendu", [("0321234567", "+261321234567"), ("+261 37 12 345 67", "+261371234567"),
                                          ("261341234567", "+261341234567")])
def test_normalisation(brut, attendu):
    assert normaliser_msisdn(brut) == attendu


def test_numero_orange():
    assert est_numero_orange("0321234567") and est_numero_orange("0371234567")
    assert not est_numero_orange("0341234567") and not est_numero_orange("bonjour")
