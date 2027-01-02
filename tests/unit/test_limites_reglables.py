"""Limites réglées par variables d'environnement : première échéance (F15b), nombre de membres (F3, E10)."""
import os
import re
import subprocess
import sys
import uuid
from datetime import date, timedelta
from pathlib import Path

import pytest

from akandray.core.registre import _F, Registre

SRC = Path(__file__).resolve().parents[2] / "src"
MIN = "PREMIERE_ECHEANCE_MIN_JOURS"
NMIN, NMAX = "NB_MEMBRES_MIN", "NB_MEMBRES_MAX"
ESSAI = """
import sys
from datetime import date
from akandray.core import calendrier, tontine as T
maintenant = calendrier.instant_limite(date(2027, 1, 2)) - 43200
for a in sys.argv[1:]:
    duree = "mois"
    if "/" in a:
        a, duree = a.split("/")
        duree = duree if duree == "mois" else int(duree)
    n, d = (int(a), "2027-02-10") if a.isdigit() else (5, a)
    try:
        T.creer_tontine("t", "u", set(), "x", 1000, date.fromisoformat(d), n,
                        [(str(i), f"a{i}@exemple.mg") for i in range(n - 1)], maintenant, duree)
        print("ok")
    except T.Refus as e:
        print(e.code)
"""


def essayer(env, *essais):
    """Processus neuf : les limites sont lues une fois, au chargement, comme dans une Lambda."""
    propre = {k: v for k, v in os.environ.items() if k not in (MIN, NMIN, NMAX)}
    return subprocess.run([sys.executable, "-c", ESSAI, *map(str, essais)], capture_output=True, text=True,
                          env={**propre, "PYTHONPATH": str(SRC), **env})


@pytest.mark.parametrize("env, jours, duree, derniere", [
    ({}, 14, "mois", date(2027, 2, 16)),
    ({}, 14, 3, date(2027, 1, 19)),
    ({}, 14, 30, date(2027, 2, 15)),
    ({MIN: "1"}, 1, "mois", date(2027, 2, 3)),
    ({MIN: "29"}, 29, "mois", date(2027, 2, 28)),       # 31 janvier + 1 mois
    ({MIN: "90"}, 90, 7, date(2027, 4, 9)),
])
def test_bornes_exactes(env, jours, duree, derniere):
    premiere, un = date(2027, 1, 2) + timedelta(days=jours), timedelta(days=1)
    r = essayer(env, *(f"{d}/{duree}" for d in (premiere - un, premiere, derniere, derniere + un)))
    assert r.stdout.split() == ["echeance_invalide", "ok", "ok", "echeance_invalide"], r.stderr


@pytest.mark.parametrize("env", [{MIN: "0"}, {MIN: "-3"}, {MIN: ""}, {MIN: "14 jours"}, {MIN: "1.5"}, {MIN: "91"},
                                 {NMIN: "1"}, {NMAX: "21"}, {NMAX: ""}, {NMIN: "11"}, {NMAX: "2"}])
def test_valeur_incorrecte_refusee_au_chargement(env):
    r = essayer(env)
    assert r.returncode != 0 and re.search("ValueError: (PREMIERE_ECHEANCE|NB_MEMBRES)_", r.stderr)


@pytest.mark.parametrize("env, mini, maxi", [({}, 3, 10), ({NMIN: "2", NMAX: "20"}, 2, 20), ({NMIN: "7", NMAX: "7"}, 7, 7)])
def test_nombre_de_membres(env, mini, maxi):
    r = essayer(env, mini - 1, mini, maxi, maxi + 1)
    assert r.stdout.split() == ["nb_membres_invalide", "ok", "ok", "nb_membres_invalide"], r.stderr


def test_domaine_reglable_egal_au_domaine_prouve_et_a_celui_de_la_base():
    assert [n for n in range(-1, 200) if _F.ValidN(n)] == list(range(2, 21))
    sql = (SRC.parent / "db" / "schema.sql").read_text("utf-8")
    assert re.search(r"'nb_membres'\)::int NOT BETWEEN (\d+) AND (\d+)", sql).groups() == ("2", "20")


@pytest.mark.parametrize("n", [2, 20])
def test_cycle_complet_aux_extremes(n):
    """F1, F2, F3 aux deux bouts du domaine prouvé, sur le module extrait."""
    membres = [str(uuid.UUID(int=i + 1)) for i in range(n)]
    reg = Registre(n, membres)
    for k in range(1, n + 1):
        reg, _ = reg.crediter(f"MP{k:04}.A", membres[k % n], 999 + k, k)
        reg, v = reg.verser(12345 * k)
        assert (v.brut, v.frais, v.net + v.frais) == (999 + k, (999 + k) * n // 100, v.brut)
    assert sorted(v.beneficiaire for v in reg.versements) == sorted(membres)
