"""Fuzzing guidé par la couverture du lecteur Vola (séance 4, Atheris).

Propriété F18 vérifiée à chaque entrée : soit la lecture réussit et renvoie une
TransactionVola cohérente, soit elle lève VolaInvalide / VolaIndisponible.
Toute autre exception est un bogue (crash = effet partiel possible).

Atheris ne s'installe pas sur macOS : scripts/fuzz.sh le lance dans un
conteneur Linux. Usage direct : python fuzz/fuzz_vola.py -atheris_runs=200000
"""
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import atheris  # noqa: E402

with atheris.instrument_imports():
    from akandray.core.vola import (Inconnue, TransactionVola, VolaIndisponible, VolaInvalide,  # noqa: E402
                                    lire_reponse_vola)

EMAIL = "soa@exemple.mg"


def test_un(data: bytes):
    # Tout l'octet d'entrée est le corps : le corpus initial (une réponse valide) reste du JSON valide.
    # (Première version : le premier octet choisissait le code HTTP, ce qui cassait le JSON du corpus
    #  et bloquait la couverture à 44 branches.)
    code, corps = 200, data
    try:
        r = lire_reponse_vola(code, corps, "MP261129.0001", EMAIL)
    except (VolaInvalide, VolaIndisponible):
        return
    assert isinstance(r, (TransactionVola, Inconnue))
    if isinstance(r, TransactionVola):
        assert r.reference == "MP261129.0001" and r.email == EMAIL
        assert (r.statut == "SUCCEEDED") == (r.montant is not None) == (r.paye_le is not None)


if __name__ == "__main__":
    atheris.Setup(sys.argv, test_un)
    atheris.Fuzz()
