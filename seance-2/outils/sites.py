"""Inventaire des ASSERTIONS IMPLICITES du langage dans le code métier d'Akandray.

Chaque opération ci-dessous porte une précondition que Python vérifie à
l'exécution, et dont la violation lève une exception que le programmeur n'a
pas écrite :

  a / b, a // b, a % b      b ≠ 0                       ZeroDivisionError
  a / b  (a, b entiers)     |a/b| < 2^1024, et exact si < 2^53   OverflowError, perte de précision
  x[i]                      0 ≤ i < len(x) (ou -len(x) ≤ i : piège !)  IndexError
  d[k]                      k ∈ d                        KeyError
  int(), date(), UUID()...  valeur dans le domaine       ValueError, OverflowError
  x.attr, x annoté « | None »   x ≠ None   (le « NullPointerException » de Python)  AttributeError
  while True                la boucle termine            (non-terminaison : aucune exception)
  f appelle f               profondeur < 1000            RecursionError

  python seance-2/outils/sites.py                     # inventaire
  python seance-2/outils/sites.py -- <tests pytest>   # + couverture de chaque site

Un site « couvert » a été exécuté par au moins un test. Ce n'est PAS dire que
sa précondition a été vérifiée : seule une propriété (« aucune exception hors
de celles déclarées, pour toute entrée du domaine ») le dit.
"""
from __future__ import annotations

import ast
import glob
import os
import sys
from dataclasses import dataclass

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(os.path.dirname(ICI))
CODE = os.path.join(RACINE, "src", "akandray", "core")

CONVERSIONS = {"int", "float", "date", "datetime", "UUID", "fromisoformat", "to_bytes", "from_bytes",
               "decode", "encode", "fromtimestamp", "timestamp", "monthrange", "normaliser_msisdn"}


@dataclass(frozen=True)
class Site:
    fichier: str
    ligne: int
    nature: str
    exception: str
    texte: str


class Chercheur(ast.NodeVisitor):
    def __init__(self, fichier: str, source: str):
        self.f, self.src, self.sites = fichier, source, []
        self.optionnels: list[set[str]] = [set()]
        self.fonctions: list[str] = []

    def _ajouter(self, n, nature, exc):
        self.sites.append(Site(self.f, n.lineno, nature, exc, ast.get_source_segment(self.src, n) or ""))

    def visit_AnnAssign(self, n):           # annotations : jamais évaluées (from __future__ import annotations)
        if n.value is not None:
            self.visit(n.value)

    def visit_FunctionDef(self, n):
        opt = set()
        for a in n.args.args + n.args.kwonlyargs:
            if a.annotation is not None and "None" in ast.unparse(a.annotation):
                opt.add(a.arg)
        self.optionnels.append(opt)
        self.fonctions.append(n.name)
        for x in n.decorator_list + n.args.defaults + n.args.kw_defaults:
            if x is not None:
                self.visit(x)
        for x in n.body:
            self.visit(x)
        self.fonctions.pop()
        self.optionnels.pop()

    def visit_BinOp(self, n):
        if isinstance(n.op, ast.Div):
            self._ajouter(n, "division /", "ZeroDivisionError, OverflowError, perte de précision (flottant)")
        elif isinstance(n.op, (ast.FloorDiv, ast.Mod)) and not isinstance(n.right, ast.Constant):
            self._ajouter(n, "division // ou %", "ZeroDivisionError")
        self.generic_visit(n)

    def visit_Subscript(self, n):
        if isinstance(n.ctx, ast.Load) and not isinstance(n.slice, ast.Slice):
            self._ajouter(n, "indexation x[i]", "IndexError, KeyError")
        self.generic_visit(n)

    def visit_Call(self, n):
        nom = n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", "")
        if nom in CONVERSIONS:
            self._ajouter(n, f"conversion {nom}()", "ValueError, OverflowError, UnicodeError")
        if self.fonctions and nom == self.fonctions[-1]:
            self._ajouter(n, "appel récursif", "RecursionError")
        self.generic_visit(n)

    def visit_Attribute(self, n):
        if isinstance(n.value, ast.Name) and n.value.id in self.optionnels[-1] and isinstance(n.ctx, ast.Load):
            self._ajouter(n, "attribut d'une valeur « | None »", "AttributeError (None)")
        self.generic_visit(n)

    def visit_While(self, n):
        if isinstance(n.test, ast.Constant) and n.test.value is True:
            self._ajouter(n, "boucle while True", "non-terminaison")
        self.generic_visit(n)


def inventaire() -> list[Site]:
    sites = []
    for chemin in sorted(glob.glob(os.path.join(CODE, "*.py"))):
        src = open(chemin, encoding="utf-8").read()
        c = Chercheur(chemin, src)
        c.visit(ast.parse(src))
        sites.extend(c.sites)
    return sites


def main():
    sites = inventaire()
    vues = None
    if "--" in sys.argv:
        sys.path.insert(0, ICI)
        from couverture import mesurer
        res = mesurer(sorted({s.fichier for s in sites}), sys.argv[sys.argv.index("--") + 1:])
        vues = {f: v for f, (_, v) in res.items()}
    par_nature: dict[str, list[int]] = {}
    for s in sites:
        ok = vues is None or s.ligne in vues[s.fichier]
        par_nature.setdefault(s.nature, [0, 0])
        par_nature[s.nature][0] += 1
        par_nature[s.nature][1] += ok
        if vues is not None and not ok or vues is None:
            marque = "" if vues is None else "  ✗ jamais exécuté"
            print(f"{os.path.relpath(s.fichier, RACINE)}:{s.ligne:<4} {s.nature:34} {s.texte[:60]!s:62}{marque}")
    print(f"\n{'nature':34} {'sites':>6}" + ("" if vues is None else f" {'exécutés':>9}"))
    for k, (t, v) in sorted(par_nature.items()):
        print(f"{k:34} {t:6}" + ("" if vues is None else f" {v:9}"))
    t = len(sites)
    v = sum(x[1] for x in par_nature.values())
    print(f"{'TOTAL':34} {t:6}" + ("" if vues is None else f" {v:9}   ({100 * v / t:.1f} %)"))


if __name__ == "__main__":
    main()
