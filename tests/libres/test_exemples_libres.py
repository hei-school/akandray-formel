"""Tests « libres » : ceux qu'un agent écrit spontanément, par l'exemple, sans formule.

Ils servent de POINT DE COMPARAISON pour le test de mutation (séance 2) :
scripts/mutation.sh mesure le score de ces tests et celui des tests dérivés des
formules (tests/unit/test_vola.py, test_decision_sync.py) sur le même code.
"""
import json

from akandray.core.decision_sync import Attendre, Crediter, decider
from akandray.core.vola import TransactionVola, lire_reponse_vola

AKA = "+261320000001"
OK = {"reference": "MP261129.0001", "status": "SUCCEEDED", "amount": 10000, "currency": "MGA",
      "payer_msisdn": "0321234567", "payee_msisdn": AKA, "transaction_date": "2026-11-29T10:00:00+03:00",
      "updated_at": "2026-11-29T10:05:00+03:00"}


def test_lecture_reponse_normale():
    t = lire_reponse_vola(200, json.dumps(OK).encode(), "MP261129.0001", AKA)
    assert t.statut == "SUCCEEDED" and t.montant == 10000


def test_lecture_json_casse():
    try:
        lire_reponse_vola(200, b"{", "MP261129.0001", AKA)
        assert False
    except ValueError:
        pass


def test_decision_credit():
    obs = TransactionVola("MP261129.0001", "SUCCEEDED", 10000, "+261321234567", AKA, 0, 0)
    assert decider(0, obs, "+261321234567", None, False) == Crediter(10000, 0)


def test_decision_attente():
    obs = TransactionVola("MP261129.0001", "PENDING", 10000, "+261321234567", AKA, 0, 0)
    assert decider(0, obs, "+261321234567", None, False) == Attendre()
