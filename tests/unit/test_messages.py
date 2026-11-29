"""SMS : exigence floue => exemples + revue humaine. On ne teste que le vérifiable."""
import string

import pytest

from akandray.core.messages import MODELES, TERMES_INTERDITS, rendre

PARAMS = {"nom": "Rasoa", "tontine": "Tontine des amis", "date": "2026-12-31", "montant_min": 10000,
          "montant": 10000, "manque": 10000, "net": 47500, "reference": "MP261129.0001", "nb_membres": 5,
          "motif": "non_confirme"}


def champs(modele):
    return {f for _, f, _, _ in string.Formatter().parse(modele) if f}


def test_memes_modeles_dans_les_deux_langues():
    assert MODELES["fr"].keys() == MODELES["mg"].keys()


@pytest.mark.parametrize("langue", ["fr", "mg"])
@pytest.mark.parametrize("modele", sorted(MODELES["fr"]))
def test_rendu_complet_poli_et_court(langue, modele):
    texte = rendre(modele, langue, PARAMS)
    assert "{" not in texte
    assert champs(MODELES[langue][modele]) == champs(MODELES["fr"][modele])
    bas = texte.lower()
    assert not any(t in bas for t in TERMES_INTERDITS)
    assert len(texte) <= 320   # au plus 5 segments UCS-2 ; à relire par un humain


def test_exemples_pour_revue_humaine(capsys):
    """Imprime tous les messages : sortie à relire (pytest -s tests/unit/test_messages.py)."""
    for langue in ("fr", "mg"):
        for m in MODELES[langue]:
            print(f"[{langue}] {m}: {rendre(m, langue, PARAMS)}")
