"""Couverture de lignes minimale, avec la seule bibliothèque standard (sys.settrace).

But pédagogique : montrer que la couverture n'est QUE l'ensemble des lignes
exécutées. Elle ne dit rien de ce qui a été vérifié sur ces lignes.

  python seance-2/outils/couverture.py --cible src/akandray/core/vola.py \
         --cible src/akandray/core/decision_sync.py -- tests/libres

Tout ce qui suit « -- » est passé à pytest. Lignes exécutables = lignes qui
portent une instruction dans le bytecode (co_lines), docstrings et
définitions de classe/fonction exécutées à l'import comprises.
"""
from __future__ import annotations

import argparse
import os
import sys
import threading
import types


def lignes_executables(chemin: str) -> set[int]:
    with open(chemin, encoding="utf-8") as f:
        code = compile(f.read(), chemin, "exec")
    lignes: set[int] = set()
    pile = [code]
    while pile:
        c = pile.pop()
        for _, _, ligne in c.co_lines():
            if ligne is not None:
                lignes.add(ligne)
        pile.extend(k for k in c.co_consts if isinstance(k, types.CodeType))
    return lignes


def mesurer(cibles: list[str], args_pytest: list[str]) -> dict[str, tuple[set[int], set[int]]]:
    cibles = [os.path.abspath(c) for c in cibles]
    vues: dict[str, set[int]] = {c: set() for c in cibles}

    def local(frame, event, arg):
        if event == "line":
            vues[frame.f_code.co_filename].add(frame.f_lineno)
        return local

    def globale(frame, event, arg):
        if frame.f_code.co_filename in vues:
            vues[frame.f_code.co_filename].add(frame.f_lineno)
            return local
        return None

    import pytest

    class Reinstaller:
        # Hypothesis installe son propre traceur pour expliquer un échec (phase « explain »)
        # et ne remet pas le nôtre : sans ce garde-fou, tout ce qui suit un test en échec
        # ne serait plus mesuré.
        @pytest.hookimpl(tryfirst=True)
        def pytest_runtest_setup(self, item):
            if sys.gettrace() is not globale:
                sys.settrace(globale)

    sys.settrace(globale)
    threading.settrace(globale)
    try:
        code = pytest.main(["-q", "-p", "no:cacheprovider", *args_pytest], plugins=[Reinstaller()])
    finally:
        sys.settrace(None)
        threading.settrace(None)
    print(f"(pytest a rendu le code {int(code)})")
    return {c: (lignes_executables(c), vues[c]) for c in cibles}


def rapport(resultats, racine: str) -> None:
    tot_e = tot_v = 0
    print(f"\n{'fichier':45} {'lignes':>7} {'vues':>6} {'couv.':>7}  lignes jamais exécutées")
    for c, (exe, vues) in resultats.items():
        vues = vues & exe
        manque = sorted(exe - vues)
        tot_e += len(exe)
        tot_v += len(vues)
        print(f"{os.path.relpath(c, racine):45} {len(exe):7} {len(vues):6} {100 * len(vues) / len(exe):6.1f} %  "
              f"{compacter(manque)}")
    print(f"{'TOTAL':45} {tot_e:7} {tot_v:6} {100 * tot_v / tot_e:6.1f} %")


def compacter(xs: list[int]) -> str:
    morceaux, i = [], 0
    while i < len(xs):
        j = i
        while j + 1 < len(xs) and xs[j + 1] == xs[j] + 1:
            j += 1
        morceaux.append(str(xs[i]) if i == j else f"{xs[i]}-{xs[j]}")
        i = j + 1
    return ", ".join(morceaux)


if __name__ == "__main__":
    if "--" in sys.argv:
        k = sys.argv.index("--")
        nos_args, args_pytest = sys.argv[1:k], sys.argv[k + 1:]
    else:
        nos_args, args_pytest = sys.argv[1:], []
    p = argparse.ArgumentParser()
    p.add_argument("--cible", action="append", required=True)
    a = p.parse_args(nos_args)
    racine = os.getcwd()
    rapport(mesurer(a.cible, args_pytest), racine)
