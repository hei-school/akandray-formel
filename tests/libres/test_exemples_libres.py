"""Tests « libres » : ceux qu'un agent écrit spontanément, par l'exemple, sans formule.

Ils servent de POINT DE COMPARAISON pour le test de mutation (séance 2) :
scripts/mutation.sh mesure le score de ces tests et celui des tests dérivés des
formules (tests/unit/test_vola.py, test_decision_sync.py) sur le même code.
"""
import json

from akandray.core.decision_sync import Attendre, Crediter, decider
from akandray.core.vola import TransactionVola, lire_reponse_vola

MOI = "soa@exemple.mg"
OK = {"id": "1", "pspPayment": {"pspType": "ORANGE_MONEY", "id": "MP261129.0001", "amount": 10000,
                                "creationInstant": "2026-11-29T07:00:00Z"},
      "payer": {"email": MOI}, "verificationStatus": "SUCCEEDED"}


def test_lecture_reponse_normale():
    t = lire_reponse_vola(200, json.dumps(OK).encode(), "MP261129.0001", MOI)
    assert t.statut == "SUCCEEDED" and t.montant == 10000


def test_lecture_json_casse():
    try:
        lire_reponse_vola(200, b"{", "MP261129.0001", MOI)
        assert False
    except ValueError:
        pass


def test_decision_credit():
    obs = TransactionVola("MP261129.0001", "SUCCEEDED", 10000, MOI, 0, 0)
    assert decider(0, obs, MOI, None, False) == Crediter(10000, 0)


def test_decision_attente():
    obs = TransactionVola("MP261129.0001", "VERIFYING", 10000, MOI, 0, 0)
    assert decider(0, obs, MOI, None, False) == Attendre()
