"""F8 — tirage : graine publique, ronde postérieure à l'échéance, uniformité (statistique)."""
import math
import uuid
from collections import Counter

from hypothesis import given, strategies as st

from akandray.core import tirage
from akandray.core.registre import Registre

GENESE, PERIODE = 1_692_803_367, 3


@given(st.integers(GENESE, GENESE + 10**9))
def test_ronde_emise_strictement_apres_l_instant(t):
    r = tirage.ronde_balise(t, GENESE, PERIODE)
    assert tirage.instant_ronde(r, GENESE, PERIODE) > t                 # « jamais avant »
    assert tirage.instant_ronde(r - 1, GENESE, PERIODE) <= t            # et la première après


@given(st.text(min_size=1), st.integers(1, 10), st.integers(1), st.text("0123456789abcdef", min_size=64, max_size=64))
def test_graine_deterministe_et_verifiable(tid, k, r, alea):
    assert tirage.graine(tid, k, r, alea) == tirage.graine(tid, k, r, alea.upper())
    assert 0 <= tirage.graine(tid, k, r, alea) < 2**512


def test_uniformite_du_premier_tirage_khi2():
    """Test statistique (pas une preuve) : 10 membres, 20 000 tirages, khi² à 9 ddl.

    Seuil 27,88 = quantile 0,999 : un faux positif arrive une fois sur mille.
    """
    membres = [str(uuid.UUID(int=i + 1)) for i in range(10)]
    R = Registre(10, membres)
    c = Counter()
    N = 20_000
    for i in range(N):
        g = tirage.graine("t", 1, i, f"{i:064x}")
        _, v = R.verser(g)
        c[v.beneficiaire] += 1
    attendu = N / 10
    khi2 = sum((c[m] - attendu) ** 2 / attendu for m in membres)
    assert khi2 < 27.88, khi2


def test_changer_l_alea_change_le_beneficiaire_parfois():
    membres = [str(uuid.UUID(int=i + 1)) for i in range(5)]
    R = Registre(5, membres)
    vus = {R.verser(tirage.graine("t", 1, 1, f"{i:064x}"))[1].beneficiaire for i in range(200)}
    assert len(vus) == 5
    assert not math.isnan(len(vus))
