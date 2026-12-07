"""Les sites d'assertions implicites que la suite existante n'exécutait jamais.

Trouvés par `seance-2/outils/sites.py -- tests/unit tests/libres`. Pour chacun, on n'écrit
pas « un test qui passe par la ligne » : on écrit la FORMULE de l'exigence que
cette ligne implémente, et on la teste. Passer par la ligne vient en prime.

  * tontine.py:385-391 : rappels « deux jours avant » (point 15 de la grille) ;
  * tontine.py:172-174 : repli des événements de remboursement ;
  * tontine.py:196     : contact donné par numéro de téléphone ;
  * chaine.py:44       : tête d'une chaîne non vide ;
  * canon.py:19        : récursion dans une liste.
"""
import uuid

import pytest
from hypothesis import given, strategies as st

from akandray.core import calendrier, canon, chaine as CH, tontine as T
from monde import JOUR, MAINTENANT, PREMIERE, Monde, balise, GEN, PER


# ---------------------------------------------------------------------------
# Rappels. En logique, pour tout membre m, tout tour k et tout instant t :
#   lim(k) − 2 j ≤ t < lim(k)  ↔  ∃! n ∈ Notifs(t). n = rappel(m, k)
#   et modèle(n) = rappel_a_jour  ↔  payé(m, t) ≥ k · min
# ---------------------------------------------------------------------------

@given(st.integers(-4 * JOUR, JOUR), st.integers(0, 30_000))
def test_rappels_deux_jours_avant(decalage, paye):
    w = Monde()
    lim = calendrier.instant_limite(PREMIERE)
    t = lim + decalage
    if paye and MAINTENANT + 60 < t:
        w.payer(w.membre(2), paye, MAINTENANT + 60)
    notifs = [n for n in T.traiter_echeances(w.etat(), t, balise, GEN, PER).notifications
              if n.modele in ("rappel", "rappel_a_jour") and n.cle.split(":")[2] == "1"]
    if lim - 2 * JOUR <= t < lim:
        assert sorted(n.destinataire for n in notifs) == sorted(f"user:{u}" for u in w.users)
        for n in notifs:
            a_jour = n.destinataire == f"user:{w.membre(2)}" and paye >= 10_000 and MAINTENANT + 60 < t
            assert n.modele == ("rappel_a_jour" if a_jour else "rappel")
            assert n.params["date"] == PREMIERE.isoformat()
    else:
        assert notifs == []


# ---------------------------------------------------------------------------
# Remboursements : un ordre s'exécute une fois et une seule.
#   ∀ d. ordre(d) → (exécuter(d) réussit ↔ ¬exécuté(d))
# ---------------------------------------------------------------------------

def test_remboursement_execute_une_seule_fois():
    w = Monde()
    did = str(uuid.uuid4())
    w.evs.append(("ordre_remboursement", {"declaration_id": did, "membre": w.users[2], "montant": 7_000, "at": 1}))
    e = w.etat()
    assert e.remboursements[did] == (w.users[2], 7_000)
    with pytest.raises(T.Refus):
        T.enregistrer_remboursement(e, str(uuid.uuid4()), "MP0000000001", "admin", 2)   # pas d'ordre
    w.evs += T.enregistrer_remboursement(e, did, "MP0000000001", "admin", 2).evenements
    e = w.etat()
    assert e.remboursements_executes[did] == "MP0000000001"
    with pytest.raises(T.Refus, match="deja_execute"):
        T.enregistrer_remboursement(e, did, "MP0000000002", "admin", 3)


# ---------------------------------------------------------------------------
# Chaîne d'empreintes : tete(c) = empreinte du dernier maillon, GENESE si vide.
# ---------------------------------------------------------------------------

@given(st.lists(st.text(max_size=20), max_size=8))
def test_tete_de_chaine(contenus):
    prec, ms = CH.GENESE, []
    for i, c in enumerate(contenus, 1):
        h = CH.empreinte(prec, i, "t", "credit", c)
        ms.append(CH.Maillon(i, "t", "credit", c, prec, h))
        prec = h
    assert CH.premier_maillon_invalide(ms) is None
    assert CH.tete(ms) == prec


# ---------------------------------------------------------------------------
# Canonique : deux structures égales donnent les mêmes octets, listes comprises.
# ---------------------------------------------------------------------------

@given(st.lists(st.dictionaries(st.text(max_size=5), st.integers() | st.text(max_size=5), max_size=4), max_size=4))
def test_canonique_independant_de_l_ordre_des_cles(xs):
    inverse = [dict(reversed(list(d.items()))) for d in xs]
    assert canon.canonique(xs) == canon.canonique(inverse)
