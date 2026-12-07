"""Erreurs intrinsèques au langage : une propriété par fonction, sur TOUT son domaine.

Forme commune, en logique du premier ordre :

    ∀x ∈ Dom(f).  f(x) termine  ∧  ( f(x) rend une valeur de Img(f)  ∨  f(x) lève E ∈ Déclarées(f) )

Dom(f) et Déclarées(f) font partie de la SPÉCIFICATION : on les écrit avant de
tester. Une exception qui n'est pas déclarée (ZeroDivisionError, IndexError,
KeyError, AttributeError sur None, OverflowError, RecursionError) est une
violation, même si « le programme ne plante pas en production ».

Les défauts trouvés en préparant la séance ont d'abord été gardés en
`xfail(strict=True)`, puis corrigés dans src/ : ces tests sont maintenant des
tests de non-régression (voir le bilan, dernière diapo).
"""
import json
import signal
from datetime import date

import pytest
from hypothesis import assume, given, strategies as st

from akandray.core import calendrier, canon, tirage
from akandray.core.pseudonymes import Pseudonymiseur, flux_anonyme
from akandray.core.registre import nat_vers_ref, ref_vers_nat
from akandray.core.tontine import EtatTontine, Refus, normaliser_contact, valider_nom
from akandray.core.vola import (Inconnue, TransactionVola, VolaIndisponible, VolaInvalide,
                                lire_reponse_vola, normaliser_msisdn)

AN_2100 = 4_102_444_800          # 1er janvier 2100 : borne du domaine des instants (cf. vola._instant)
AKA = "+261320000001"


class Delai(Exception):
    pass


def termine_en(secondes, f, *args):
    """Exécute f(*args) ; lève Delai si f ne termine pas à temps (Unix : SIGALRM)."""
    def stop(*_):
        raise Delai()
    ancien = signal.signal(signal.SIGALRM, stop)
    signal.alarm(secondes)
    try:
        return f(*args)
    finally:
        signal.alarm(0)
        signal.signal(signal.SIGALRM, ancien)


# ---------------------------------------------------------------------------
# Division : ronde_balise(instant, genese, periode) = ⌊(instant − genese) / periode⌋ + 2
# Dom : 0 ≤ instant ≤ 2100, genese réaliste, periode ∈ {3, 30} (drand)
# Spec : r ≥ 1 ∧ émise(r) > instant ∧ (r = 1 ∨ émise(r − 1) ≤ instant)
# ---------------------------------------------------------------------------

def _premiere_ronde_apres(instant, genese, periode):
    r = tirage.ronde_balise(instant, genese, periode)
    assert r >= 1
    assert tirage.instant_ronde(r, genese, periode) > instant
    assert r == 1 or tirage.instant_ronde(r - 1, genese, periode) <= instant


@given(st.integers(0, AN_2100), st.integers(1_500_000_000, 1_800_000_000), st.sampled_from([3, 30]))
def test_ronde_balise_sur_son_domaine(instant, genese, periode):
    _premiere_ronde_apres(instant, genese, periode)


# Corrigé : `/` passait par un flottant et devenait faux au-delà de 2^53 s ; `//` est exact.
@given(st.integers(0, 2**62), st.integers(0, 2**20), st.integers(1, 2**10))
def test_ronde_balise_sur_tous_les_entiers(instant, genese, periode):
    _premiere_ronde_apres(instant, genese, periode)


@pytest.mark.parametrize("periode", [0, -3, 3.0])
def test_ronde_balise_periode_hors_domaine(periode):
    # Corrigé : periode = 0 levait ZeroDivisionError (non déclarée). La précondition periode > 0
    # est maintenant écrite dans le code, avec une erreur déclarée.
    with pytest.raises(ValueError):
        tirage.ronde_balise(10, 0, periode)


# ---------------------------------------------------------------------------
# Indexation : EtatTontine.limite(tour) = instant_limite(echeances()[tour − 1])
# Dom : 1 ≤ tour ≤ N. Hors domaine, on attend une erreur, pas une valeur.
# ---------------------------------------------------------------------------

def _etat(n=5):
    return EtatTontine("t", "Tontine", 1000, date(2027, 1, 31), n, "u0", 0)


@given(st.integers(5, 10), st.data())
def test_limite_sur_son_domaine(n, data):
    e = _etat(n)
    k = data.draw(st.integers(1, n))
    assert e.limite(k) == calendrier.instant_limite(calendrier.ajouter_mois(date(2027, 1, 31), k - 1))


# Corrigé : x[-1] est valide en Python, et limite(0) rendait SILENCIEUSEMENT l'échéance du dernier tour.
@pytest.mark.parametrize("tour", [0, -1, -5])
def test_limite_hors_domaine_echoue(tour):
    with pytest.raises(IndexError):
        _etat(5).limite(tour)


def test_limite_au_dela_de_N_echoue():
    with pytest.raises(IndexError):
        _etat(5).limite(6)


# ---------------------------------------------------------------------------
# Terminaison : Pseudonymiseur._nom contient un `while True`.
# Spec : ∀ n. flux_anonyme(événements de n membres) termine.
# Il n'existe que |NOMS| × 90 = 2 700 pseudonymes de membre par session, et /flux
# pseudonymise les membres de TOUTES les tontines (api.py) : au 2 701e, la boucle
# ne trouve plus de nom libre.
# ---------------------------------------------------------------------------

def test_pseudonymes_2700_membres_termine():
    p = Pseudonymiseur(b"k" * 16)
    noms = termine_en(20, lambda: [p.membre(1 + j // 10, 1 + j % 10) for j in range(2700)])
    assert len(set(noms)) == 2700


# Corrigé : le 2 701e membre de la plateforme bloquait GET /flux pour tout le monde (boucle sans fin).
def test_flux_anonyme_termine_au_dela_de_2700_membres():
    evs = [(f"t{j // 10}", "admission", {"membre": f"u{j}"}, 1_780_000_000) for j in range(6000)]
    sortie = termine_en(20, flux_anonyme, evs, b"k" * 16)
    assert len({e["membre"] for e in sortie}) == 6000           # toujours un pseudonyme par membre


# ---------------------------------------------------------------------------
# Fonctions totales sur leur domaine : valeur, ou exception DÉCLARÉE.
# ---------------------------------------------------------------------------

@given(st.text(max_size=300))
def test_normaliser_contact_total(s):
    try:
        c = normaliser_contact(s)
    except Refus:
        return
    assert c == normaliser_contact(c)              # idempotente


@given(st.one_of(st.text(max_size=80), st.none(), st.integers()))
def test_valider_nom_total(s):
    try:
        n = valider_nom(s)
    except Refus:
        return
    assert 1 <= len(n) <= 60 and valider_nom(n) == n


@given(st.one_of(st.text(max_size=20), st.none(), st.integers(), st.binary(max_size=10)))
def test_normaliser_msisdn_total(s):
    try:
        t = normaliser_msisdn(s)
    except ValueError:
        return
    assert t.startswith("+2613") and len(t) == 13


json_valeurs = st.recursive(
    st.none() | st.booleans() | st.integers(-2**70, 2**70) | st.floats(allow_nan=True) | st.text(max_size=20),
    lambda f: st.lists(f, max_size=4) | st.dictionaries(st.text(max_size=12), f, max_size=6), max_leaves=20)
champs = st.fixed_dictionaries({}, optional={
    "reference": st.sampled_from(["MP261129.0001", "AUTRE.0001"]) | st.text(max_size=8) | st.none(),
    "status": st.sampled_from(["PENDING", "SUCCEEDED", "FAILED", "succeeded", ""]) | json_valeurs,
    "amount": st.integers(-10, 2 * 10**10) | json_valeurs,
    "currency": st.sampled_from(["MGA", "EUR"]) | json_valeurs,
    "payer_msisdn": st.sampled_from(["0321234567", "+261 34 12 345 67", "12"]) | json_valeurs,
    "payee_msisdn": st.sampled_from([AKA, "0320000001", "0330000001"]) | json_valeurs,
    "transaction_date": st.sampled_from(["2026-11-29T10:00:00+03:00", "2026-11-29T10:00:00", "1999-01-01T00:00:00Z",
                                         "x", "9999-12-31T23:59:59-23:59"]) | json_valeurs,
    "updated_at": st.sampled_from(["2026-11-29T10:05:00Z", ""]) | json_valeurs,
})


@given(st.sampled_from([200, 200, 200, 404, 429, 500]),
       st.one_of(st.binary(max_size=64), champs.map(lambda d: json.dumps(d).encode()),
                 json_valeurs.map(lambda d: json.dumps(d).encode())))
def test_lire_reponse_vola_total(code, corps):
    try:
        r = lire_reponse_vola(code, corps, "MP261129.0001", AKA)
    except (VolaInvalide, VolaIndisponible):
        return
    assert isinstance(r, (TransactionVola, Inconnue))


@given(json_valeurs)
def test_canonique_total(x):
    try:
        s = canon.canonique(x)
    except TypeError:                               # flottants : refusés, c'est déclaré
        return
    assert canon.canonique(json.loads(s)) == s      # point fixe


# Corrigé : RecursionError (non déclarée). Décision : profondeur bornée à 64, au-delà TypeError (déclarée).
def test_canonique_imbrication_profonde():
    x = []
    for _ in range(5000):
        x = [x]
    with pytest.raises(TypeError):
        canon.canonique(x)


@given(st.integers(min_value=0, max_value=2**400))
def test_nat_vers_ref_total_sur_les_naturels(n):
    try:
        r = nat_vers_ref(n)
    except ValueError:                              # UnicodeDecodeError en est une sous-classe
        return
    assert ref_vers_nat(r) == n


@given(st.dates(date(2020, 1, 1), date(2100, 12, 31)), st.integers(0, 11))
def test_ajouter_mois_total_sur_son_domaine(d, k):
    r = calendrier.ajouter_mois(d, k)
    assert (r.year - d.year) * 12 + r.month - d.month == k and r.day <= d.day


@given(st.integers(0, AN_2100))
def test_date_locale_totale(t):
    assert calendrier.date_locale(t) <= date(2100, 1, 1)
