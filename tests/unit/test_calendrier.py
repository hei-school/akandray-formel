"""F9 — calendrier des dates limites (tests de propriétés)."""
import calendar
from datetime import date, timedelta

from hypothesis import given, strategies as st

from akandray.core.calendrier import ajouter_mois, echeances, instant_limite, date_locale

dates = st.dates(min_value=date(2024, 1, 1), max_value=date(2035, 12, 31))


@given(dates, st.integers(5, 10))
def test_F9_premiere_et_nombre(d, n):
    e = echeances(d, n)
    assert len(e) == n and e[0] == d


@given(dates, st.integers(5, 10))
def test_F9_strictement_croissant_et_mensuel(d, n):
    e = echeances(d, n)
    for a, b in zip(e, e[1:]):
        assert 28 <= (b - a).days <= 31
        assert (b.year * 12 + b.month) - (a.year * 12 + a.month) == 1


@given(dates, st.integers(0, 9))
def test_F9_jour_conserve_ou_ramene_a_la_fin_du_mois(d, k):
    x = ajouter_mois(d, k)
    dernier = calendar.monthrange(x.year, x.month)[1]
    assert x.day == min(d.day, dernier)


def test_F9_pas_de_derive():
    # 31 janvier -> 29 février (2028 bissextile) -> 31 mars, et non 29 mars
    assert echeances(date(2028, 1, 31), 5)[:3] == [date(2028, 1, 31), date(2028, 2, 29), date(2028, 3, 31)]


@given(dates)
def test_instant_limite_est_fin_de_journee_a_madagascar(d):
    t = instant_limite(d)
    assert date_locale(t) == d and date_locale(t + 1) == d + timedelta(days=1)
