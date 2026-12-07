"""Mini-exécuteur Gherkin en français, branché sur pytest (≈ 100 lignes).

Pour la séance seulement : en projet, utiliser pytest-bdd ou behave, qui lisent
la même syntaxe. Ce fichier montre qu'il n'y a pas de magie : un scénario est
une suite de phrases, chaque phrase est reconnue par une expression régulière
et exécute une fonction Python. Le sens des phrases est entièrement dans ces
fonctions (les « définitions d'étapes ») : c'est là qu'il faut relire.

Mots-clés reconnus (Gherkin, langue fr) :
  Fonctionnalité, Scénario, Plan du scénario, Exemples,
  Soit / Étant donné / Etant donné, Quand, Alors, Et, Mais.
Étiquette @bogue-XX : le scénario documente un défaut connu (xfail strict).
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field

import pytest

MOTS_ETAPE = ("Étant donné ", "Etant donné ", "Soit ", "Quand ", "Alors ", "Et ", "Mais ")
ETAPES: list[tuple[re.Pattern, object]] = []


def etape(motif: str):
    """Décorateur : @etape(r"le membre (\\d+) paie (\\d+) Ar") associe une phrase à une fonction."""
    def deco(f):
        ETAPES.append((re.compile(f"^{motif}$"), f))
        return f
    return deco


@dataclass
class Scenario:
    titre: str
    etapes: list[str]
    etiquettes: list[str] = field(default_factory=list)


def lire(chemin: str) -> list[Scenario]:
    scenarios: list[Scenario] = []
    etiquettes: list[str] = []
    plan: Scenario | None = None
    entetes: list[str] | None = None
    for brute in open(chemin, encoding="utf-8"):
        l = brute.strip()
        if not l or l.startswith("#"):
            continue
        if l.startswith("@"):
            etiquettes = l.split()
        elif l.startswith(("Scénario:", "Scénario :", "Plan du scénario")):
            titre = l.split(":", 1)[1].strip()
            s = Scenario(titre, [], etiquettes)
            etiquettes, entetes = [], None
            if l.startswith("Plan du scénario"):
                plan = s
            else:
                plan = None
                scenarios.append(s)
        elif l.startswith("Exemples"):
            entetes = None
        elif l.startswith("|") and plan is not None:
            cellules = [c.strip() for c in l.strip("|").split("|")]
            if entetes is None:
                entetes = cellules
            else:
                valeurs = dict(zip(entetes, cellules))
                etapes = [re.sub(r"<(\w+)>", lambda m: valeurs[m.group(1)], e) for e in plan.etapes]
                scenarios.append(Scenario(f"{plan.titre} {cellules}", etapes, plan.etiquettes))
        elif l.startswith(MOTS_ETAPE):
            (plan or scenarios[-1]).etapes.append(l)
    return scenarios


def executer(s: Scenario) -> None:
    ctx: dict = {}
    for phrase in s.etapes:
        texte = next(phrase[len(m):] for m in MOTS_ETAPE if phrase.startswith(m))
        for motif, f in ETAPES:
            m = motif.match(texte)
            if m:
                f(ctx, *m.groups())
                break
        else:
            raise AssertionError(f"aucune définition d'étape pour : « {texte} »")


def parametres(chemin: str):
    """À utiliser avec @pytest.mark.parametrize("scenario", parametres(...))."""
    ps = []
    for s in lire(chemin):
        marques = [pytest.mark.xfail(strict=True, reason=e[1:]) for e in s.etiquettes if e.startswith("@bogue")]
        ps.append(pytest.param(s, id=s.titre, marks=marques))
    return ps
