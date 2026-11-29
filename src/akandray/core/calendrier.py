"""Calendrier des dates limites (formule F9).

Classement (grille) : règle précise mais l'arithmétique des mois en Dafny
coûterait cher pour un échec peu coûteux et visible de tous => tests de propriétés
(tests/unit/test_calendrier.py).

Règle : échéance(k) = première échéance + (k-1) mois, en partant TOUJOURS de la
première date (pas de dérive : 31 janv -> 28/29 févr -> 31 mars), le jour étant
ramené au dernier jour du mois si besoin. Une échéance est l'instant 23:59:59,
heure de Madagascar (UTC+3, pas d'heure d'été), du jour de l'échéance.
"""
from __future__ import annotations

import calendar
from datetime import date, datetime, timedelta, timezone

TZ_MADAGASCAR = timezone(timedelta(hours=3), "EAT")
JOUR = 86400


def ajouter_mois(d: date, k: int) -> date:
    mois0 = d.month - 1 + k
    annee = d.year + mois0 // 12
    mois = mois0 % 12 + 1
    jour = min(d.day, calendar.monthrange(annee, mois)[1])
    return date(annee, mois, jour)


def echeances(premiere: date, nb_membres: int) -> list[date]:
    """Dates limites des tours 1..N."""
    return [ajouter_mois(premiere, k) for k in range(nb_membres)]


def instant_limite(d: date) -> int:
    return int(datetime(d.year, d.month, d.day, 23, 59, 59, tzinfo=TZ_MADAGASCAR).timestamp())


def instants_limites(premiere: date, nb_membres: int) -> list[int]:
    return [instant_limite(d) for d in echeances(premiere, nb_membres)]


def date_locale(instant: int) -> date:
    return datetime.fromtimestamp(instant, TZ_MADAGASCAR).date()
