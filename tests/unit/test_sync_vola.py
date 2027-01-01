"""Le client de Vola (sync_vola.interroger_vola) contre le faux Vola, par HTTP simulé.

Le faux Vola suit docs/vola-api.yml ; ces tests vérifient l'enchaînement
GET /payment puis POST /payment, et à qui Vola attache une référence.
"""
import importlib.util
import os

import pytest

from akandray.core.vola import VolaIndisponible, VolaInvalide
from akandray.lambdas import sync_vola

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
REF, SOA, RABE = "MP261129.0001", "soa+tontine@exemple.mg", "rabe@exemple.mg"


@pytest.fixture
def vola(monkeypatch):
    spec = importlib.util.spec_from_file_location("faux_vola", os.path.join(RACINE, "fake_services", "app.py"))
    faux = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(faux)
    client = faux.app.test_client()
    client.journal = []

    def requete(methode, url, delai=5.0):
        client.journal.append(methode)
        r = client.open(url, method=methode)
        return r.status_code, r.data
    monkeypatch.setattr(sync_vola, "http_requete", requete)
    monkeypatch.setattr(sync_vola, "secret", lambda _: {"url": "/vola", "cle": faux.CLE_API})
    return client


def orange(client, **champs):
    client.post("/_sim/orange/paiement", json={"reference": REF, "amount": 10000, "payer_msisdn": "+261321234567",
                                               "status": "SUCCEEDED", **champs})


def test_enregistre_puis_lit_la_confirmation(vola):
    orange(vola, transaction_date="2026-11-29T10:00:00+03:00")
    assert sync_vola.interroger_vola(REF, SOA).statut == "VERIFYING"
    assert vola.journal == ["GET", "POST"]
    t = sync_vola.interroger_vola(REF, SOA)
    assert vola.journal == ["GET", "POST", "GET"]           # enregistrée une seule fois
    assert (t.statut, t.montant, t.email, t.paye_le) == ("SUCCEEDED", 10000, SOA, 1795935600)


def test_reference_jamais_payee_reste_en_verification(vola):
    for _ in range(3):
        assert sync_vola.interroger_vola(REF, SOA).statut == "VERIFYING"


def test_failed_peut_redevenir_succeeded(vola):
    orange(vola, status="FAILED")
    sync_vola.interroger_vola(REF, SOA)
    assert sync_vola.interroger_vola(REF, SOA).statut == "FAILED"
    vola.post(f"/_sim/vola/{REF}/statut", json={"status": "SUCCEEDED"})
    assert sync_vola.interroger_vola(REF, SOA).statut == "SUCCEEDED"


def test_F7_la_reference_reste_au_premier_email(vola):
    orange(vola)
    sync_vola.interroger_vola(REF, RABE)
    with pytest.raises(VolaIndisponible):                   # aucun effet : Soa attend
        sync_vola.interroger_vola(REF, SOA)
    assert sync_vola.interroger_vola(REF, RABE).statut == "SUCCEEDED"


@pytest.mark.parametrize("mode,erreur", [("500", VolaIndisponible), ("429", VolaIndisponible),
                                         ("tronque", VolaInvalide), ("montant_texte", VolaInvalide),
                                         ("autre_reference", VolaInvalide)])
def test_pannes(vola, mode, erreur):
    orange(vola)
    sync_vola.interroger_vola(REF, SOA)
    vola.post("/_sim/pannes", json={"mode": mode})
    with pytest.raises(erreur):
        sync_vola.interroger_vola(REF, SOA)


def test_mauvaise_cle(vola, monkeypatch):
    monkeypatch.setattr(sync_vola, "secret", lambda _: {"url": "/vola", "cle": "fausse"})
    with pytest.raises(VolaIndisponible):
        sync_vola.interroger_vola(REF, SOA)
