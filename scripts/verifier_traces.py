"""Vérification de traces (séance 9) : les formules évaluées sur le système QUI TOURNE.

Un journal d'exécution est une structure finie ; vérifier une trace revient à
évaluer une formule du premier ordre sur cette structure. On lit la base
(table evenement) et le journal des appels reçus par le faux Vola, puis on
évalue :

  F5   ∀c1,c2 ∈ Crédits. ref(c1) = ref(c2) → c1 = c2
  F7   ∀c ∈ Crédits. ∃d ∈ Déclarations. d.id = c.declaration ∧ d.membre = c.membre ∧ d.ref = c.ref
       ∧ seq(d) < seq(c) ∧ d est la première déclaration de d.ref
       (F7 est faible : Vola ne dit pas qui a payé, la trace ne peut donc pas le vérifier)
  F6b  ∀d ∈ Déclarations. âge(d) > 30 j → crédité(d) ∨ rejeté_définitivement(d)     (vivacité BORNÉE)
  F2   ∀T. Σ crédits = Σ (net + frais) des versements + cagnotte du tour ouvert
  F1   ∀T terminée. ∀m ∈ Membres(T). |{k : bén(T,k) = m}| = 1
  F13  ∀ chaîne, ∀i > 0. empreinte(i) = H(empreinte(i−1) ‖ contenu(i))
  F16  ∀ appel à Vola sur r à t. ∃ déclaration de r à t' ≤ t
  F3   ∀ ordre. frais = ⌊brut · N / 100⌋ ∧ net + frais = brut

Usage : python scripts/verifier_traces.py [--dsn ...] [--vola http://localhost:58080]
Sortie non nulle si une formule est fausse ; le contre-exemple est imprimé.
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import urllib.request
from collections import Counter, defaultdict

sys.path.insert(0, os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "src"))

import psycopg  # noqa: E402

from akandray.core.chaine import Maillon, premier_maillon_invalide  # noqa: E402

JOUR = 86400


def charger(dsn):
    with psycopg.connect(dsn, prepare_threshold=None) as c:
        rows = c.execute("SELECT chaine, seq, type, contenu, empreinte_prec, empreinte, "
                         "extract(epoch FROM enregistre_le)::bigint FROM evenement ORDER BY chaine, seq").fetchall()
        # (et non ORDER BY id : sous concurrence, l'identité est attribuée AVANT le verrou
        #  de chaîne, donc l'ordre des id peut différer de celui des seq — bogue du
        #  vérificateur trouvé sur la trace réelle.)
    return rows


def verifier(rows, appels_vola=None, maintenant=None):
    echecs = []
    par_chaine = defaultdict(list)
    for r in rows:
        par_chaine[r[0]].append(r)
    credits = [(r[0], r[1], json.loads(r[3])) for r in rows if r[2] == "credit"]
    decls = {json.loads(r[3])["declaration_id"]: (r[0], r[1], json.loads(r[3]), r[6]) for r in rows
             if r[2] == "declaration"}
    rejets_def = {json.loads(r[3])["declaration_id"] for r in rows if r[2] == "rejet"
                  and not json.loads(r[3])["provisoire"]}

    # F5
    for ref, n in Counter(d["reference"] for _, _, d in credits).items():
        if n > 1:
            echecs.append(f"F5 : référence {ref} créditée {n} fois")
    # F7. Une déclaration antérieure écartée définitivement avant le crédit ne compte plus ;
    # « deja_creditee » n'écarte pas : ce serait justement la victime d'un mauvais ordre.
    abandonnees = {json.loads(r[3])["declaration_id"] for r in rows if r[2] == "rejet"
                   and not json.loads(r[3])["provisoire"] and json.loads(r[3]).get("motif") != "deja_creditee"}
    for ch, seq, d in credits:
        x = decls.get(d["declaration_id"])
        if not x or x[0] != ch or x[1] >= seq or x[2]["membre"] != d["membre"] or x[2]["reference"] != d["reference"]:
            echecs.append(f"F7 : crédit {d['reference']} sans déclaration antérieure du même membre")
        elif any(y[2]["reference"] == d["reference"] and y[3] < x[3] and did not in abandonnees
                 for did, y in decls.items()):
            echecs.append(f"F7 : crédit {d['reference']} alors qu'une autre déclaration était antérieure")
    # F6 bornée
    if maintenant:
        creditees = {d["declaration_id"] for _, _, d in credits}
        for did, (_, _, d, t) in decls.items():
            if maintenant - d["at"] > 30 * JOUR and did not in creditees and did not in rejets_def:
                echecs.append(f"F6 : déclaration {did} sans issue après 30 jours")
    # F13, F2, F1, F3
    for ch, rs in par_chaine.items():
        i = premier_maillon_invalide([Maillon(r[1], r[0], r[2], r[3], r[4], r[5]) for r in rs])
        if i is not None:
            echecs.append(f"F13 : chaîne {ch} invalide au maillon {i + 1}")
        if ch == "global":
            continue
        evs = [(r[2], json.loads(r[3])) for r in rs]
        n = evs[0][1]["nb_membres"]
        cr = [d for t, d in evs if t == "credit"]
        ordres = [d for t, d in evs if t == "ordre_versement"]
        ouvert = len(ordres) + 1
        if sum(d["montant"] for d in cr) != sum(o["net"] + o["frais"] for o in ordres) + \
                sum(d["montant"] for d in cr if d["tour"] == ouvert):
            echecs.append(f"F2 : conservation violée dans {ch}")
        for o in ordres:
            brut = sum(d["montant"] for d in cr if d["tour"] == o["tour"])
            if o["brut"] != brut or o["frais"] != brut * n // 100 or o["net"] + o["frais"] != brut:
                echecs.append(f"F3 : ordre du tour {o['tour']} de {ch} incohérent")
        # F8 : l'ordre est tiré en une fois, avant tout versement, et les versements le suivent
        ordre = {d["tour"]: d["beneficiaire"] for t, d in evs if t == "tirage"}
        types = [t for t, _ in evs]
        if ordre and (sorted(ordre) != list(range(1, n + 1)) or
                      ("ordre_versement" in types and types.index("ordre_versement") < len(types) - 1 - types[::-1].index("tirage"))):
            echecs.append(f"F8 : ordre des tours incomplet ou tiré après un versement dans {ch}")
        if any(ordre.get(o["tour"]) != o["beneficiaire"] for o in ordres):
            echecs.append(f"F8 : versement hors de l'ordre des tours dans {ch}")
        if any(t == "terminaison" for t, _ in evs):
            membres = [d["membre"] for t, d in evs if t == "admission"]
            c = Counter(d["beneficiaire"] for t, d in evs if t == "tirage")
            if any(c[m] != 1 for m in membres) or set(c) != set(membres):
                echecs.append(f"F1 : équité violée dans {ch}")
    # F16
    if appels_vola is not None:
        premiere_decl = {}
        for did, (_, _, d, t) in decls.items():
            premiere_decl[d["reference"]] = min(premiere_decl.get(d["reference"], 1e18), t)
        for a in appels_vola:
            t0 = premiere_decl.get(a["reference"])
            if t0 is None or t0 > a["instant"] + 1:
                echecs.append(f"F16 : Vola interrogé sur {a['reference']} sans déclaration préalable")
    return echecs


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--dsn", default=os.environ.get("AKANDRAY_DSN",
                                                   "postgresql://akandray_lecture:akandray_lecture_local@localhost:55432/akandray"))
    p.add_argument("--vola", default="http://localhost:58080")
    p.add_argument("--exclure", default="Concurrence,Places",
                   help="noms de tontines écrites par les tests d'intégration (violations VOLONTAIRES)")
    a = p.parse_args()
    rows = charger(a.dsn)
    noms = {r[0]: json.loads(r[3]).get("nom") for r in rows if r[2] == "creation"}
    exclues = {c for c, n in noms.items() if n in a.exclure.split(",")}
    # les chaînes « Concurrence » contiennent aussi des crédits insérés sans déclaration
    exclues |= {r[0] for r in rows if r[2] == "credit" and json.loads(r[3])["reference"].startswith("MPBRUT")}
    if exclues:
        print(f"({len(exclues)} chaîne(s) des tests d'intégration exclue(s) : elles violent F7 exprès)")
    refs_exclues = {json.loads(r[3]).get("reference") for r in rows if r[0] in exclues and r[2] == "declaration"}
    rows = [r for r in rows if r[0] not in exclues]
    appels = None
    try:
        appels = json.loads(urllib.request.urlopen(a.vola + "/_sim/appels", timeout=3).read())["appels"]
    except Exception:
        print("(journal du faux Vola indisponible : F16 non évaluée)")
    if appels is not None and exclues:
        appels = [x for x in appels if x["reference"] not in refs_exclues]
    echecs = verifier(rows, appels)
    n = len(rows)
    if echecs:
        print(f"{len(echecs)} formule(s) fausse(s) sur une trace de {n} événements :")
        print("\n".join("  " + e for e in echecs[:20]))
        sys.exit(1)
    print(f"Trace de {n} événements : F1 F2 F3 F5 F7 F13" + (" F16" if appels is not None else "") + " vraies.")


if __name__ == "__main__":
    main()
