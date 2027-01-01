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

EMAIL = "soa@exemple.mg"
ref_st = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-", min_size=6, max_size=40)
email_st = st.integers(0, 9999).map(lambda i: f"membre{i}@exemple.mg")
dates_st = st.datetimes(min_value=datetime(2021, 1, 1), max_value=datetime(2099, 1, 1),
                        timezones=st.just(timezone(timedelta(hours=3))))


@st.composite
def reponses_valides(draw, statuts=("VERIFYING", "SUCCEEDED", "FAILED")):
    statut = draw(st.sampled_from(statuts))
    paye = statut == "SUCCEEDED"
    return {
        "id": "7b0c", "creationInstant": "2026-11-29T07:00:00Z", "verificationAttemptNb": 1,
        "pspPayment": {"pspType": "ORANGE_MONEY", "id": draw(ref_st),
                       "amount": draw(st.integers(1, 2**31 - 1)) if paye else None,
                       "creationInstant": draw(dates_st).isoformat() if paye else None},
        "lastPspVerificationInstant": draw(st.none() | dates_st.map(datetime.isoformat)),
        "payer": {"email": draw(email_st)},
        "application": {"name": "akandray", "apiKey": "cle-secrete"},
        "verificationStatus": statut,
    }


def lire(d, ref=None, email=None):
    return lire_reponse_vola(200, json.dumps(d).encode(), ref or d["pspPayment"]["id"], email or d["payer"]["email"])


def modifier(d, chemin, valeur):
    """Copie de d où le champ `chemin` (« a.b ») vaut `valeur` ; absent si valeur est ABSENT."""
    d = json.loads(json.dumps(d))
    *parents, cle = chemin.split(".")
    cible = d
    for p in parents:
        cible = cible[p]
    if valeur is ABSENT:
        cible.pop(cle)
    else:
        cible[cle] = valeur
    return d


ABSENT = object()


@given(reponses_valides())
def test_aller_retour(d):
    t = lire(d)
    psp = d["pspPayment"]
    assert isinstance(t, TransactionVola)
    assert (t.reference, t.statut, t.montant, t.email) == (psp["id"], d["verificationStatus"], psp["amount"],
                                                          d["payer"]["email"])
    attendu = psp["creationInstant"] and int(datetime.fromisoformat(psp["creationInstant"]).timestamp())
    assert t.paye_le == attendu


# Champs dont dépend un crédit : altérés ou absents, la réponse SUCCEEDED est rejetée.
ALTERATIONS = {
    "pspPayment": [None, [], "x"],
    "pspPayment.pspType": ["MVOLA", None, 1],
    "pspPayment.id": ["AUTRE-REF-1", "", None, 12, "x" * 41],
    "pspPayment.amount": [0, -5, 1.5, "1000", True, None, 2**31, 1e3],
    "pspPayment.creationInstant": ["2026-11-29", "hier", None, "2026-11-29T10:00:00", "1900-01-01T00:00:00+03:00"],
    "payer": [None, "soa@exemple.mg"],
    "payer.email": ["autre@exemple.mg", "", None, 3],
    "verificationStatus": ["succeeded", "PENDING", None, 1, True, []],
}


@given(reponses_valides(statuts=("SUCCEEDED",)), st.sampled_from(sorted(ALTERATIONS)), st.data())
def test_toute_alteration_est_rejetee(d, champ, data):
    d2 = modifier(d, champ, data.draw(st.sampled_from(ALTERATIONS[champ] + [ABSENT])))
    with pytest.raises(VolaInvalide):
        lire(d2, d["pspPayment"]["id"], d["payer"]["email"])


@given(reponses_valides(statuts=("VERIFYING", "FAILED")))
def test_sans_succes_ni_montant_ni_date(d):
    """Vola omet le montant tant qu'il n'a pas retrouvé le paiement ; s'il en donnait un, on l'ignorerait."""
    for d2 in (d, modifier(d, "pspPayment.amount", 5000), modifier(d, "pspPayment.amount", ABSENT)):
        t = lire(d2)
        assert t.montant is None and t.paye_le is None


@pytest.mark.parametrize("fraction", ["", ".5", ".123", ".123456", ".123456789"])
def test_precision_des_instants_de_java(fraction):
    d = {"pspPayment": {"pspType": "ORANGE_MONEY", "id": "MP261129.0001", "amount": 10,
                        "creationInstant": f"2026-11-29T07:00:00{fraction}Z"},
         "payer": {"email": EMAIL}, "verificationStatus": "SUCCEEDED"}
    assert lire(d).paye_le == int(datetime(2026, 11, 29, 7, tzinfo=timezone.utc).timestamp())


@given(reponses_valides(statuts=("SUCCEEDED",)), st.sampled_from(sorted(ALTERATIONS)))
def test_la_cle_d_api_n_est_jamais_dans_l_erreur(d, champ):
    with pytest.raises(VolaInvalide) as e:
        lire(modifier(d, champ, ABSENT), d["pspPayment"]["id"], d["payer"]["email"])
    assert "cle-secrete" not in str(e.value)


@given(st.binary(max_size=2000), st.integers(100, 599))
def test_octets_quelconques_jamais_de_crash(corps, code):
    try:
        r = lire_reponse_vola(code, corps, "MP261129.0001", EMAIL)
        assert isinstance(r, (TransactionVola, Inconnue))
    except (VolaInvalide, VolaIndisponible):
        pass


@given(st.recursive(st.none() | st.booleans() | st.integers() | st.floats() | st.text(),
                    lambda c: st.lists(c, max_size=4) | st.dictionaries(st.text(max_size=8), c, max_size=4),
                    max_leaves=30))
def test_json_quelconque_jamais_de_crash(doc):
    try:
        lire_reponse_vola(200, json.dumps(doc).encode(), "MP261129.0001", EMAIL)
    except VolaInvalide:
        pass


def test_cles_dupliquees_rejetees():
    corps = b'{"verificationStatus":"FAILED","verificationStatus":"SUCCEEDED"}'
    with pytest.raises(VolaInvalide):
        lire_reponse_vola(200, corps, "MP261129.0001", EMAIL)


def test_404_signifie_inconnue_pas_rejet():
    assert isinstance(lire_reponse_vola(404, b"{}", "MP261129.0001", EMAIL), Inconnue)


def test_corps_trop_grand():
    with pytest.raises(VolaInvalide):
        lire_reponse_vola(200, b" " * 20000, "MP261129.0001", EMAIL)


@pytest.mark.parametrize("brut,attendu", [("0321234567", "+261321234567"), ("+261 37 12 345 67", "+261371234567"),
                                          ("261341234567", "+261341234567")])
def test_normalisation(brut, attendu):
    assert normaliser_msisdn(brut) == attendu


def test_numero_orange():
    assert est_numero_orange("0321234567") and est_numero_orange("0371234567")
    assert not est_numero_orange("0341234567") and not est_numero_orange("bonjour")
