"""Tests fonctionnels : les scénarios de akandray.feature, et le sens de chaque phrase.

Ce que l'on relit, ce n'est pas le scénario (le client le lit), ce sont les
définitions d'étapes ci-dessous : une phrase n'a que le sens que lui donne sa
fonction. « le membre 3 n'est pas crédité » pourrait vérifier « pas de crédit
pour cette déclaration » ou « aucun crédit du tout pour le membre 3 » : ce
n'est pas la même formule.
"""
import os
import sys

import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "outils"))
from gherkin import etape, executer, parametres  # noqa: E402
from monde import JOUR, MAINTENANT, Monde  # noqa: E402
from akandray.core import tontine as T  # noqa: E402

FEATURE = os.path.join(os.path.dirname(__file__), "akandray.feature")


# ---- Contexte ---------------------------------------------------------------

@etape(r"une tontine démarrée de (\d+) membres au minimum de (\d+) Ar")
def _(ctx, n, mini):
    ctx["w"] = Monde(int(n), int(mini))
    assert ctx["w"].etat().statut == "active"


@etape(r"une tontine de (\d+) membres au minimum de (\d+) Ar, dont (\d+) membres admis")
def _(ctx, n, mini, admis):
    ctx["w"] = Monde(int(n), int(mini), admis=int(admis))
    assert ctx["w"].etat().statut == "en_attente"


@etape(r"le membre (\d+) a cotisé (\d+) Ar pour le tour 1")
def _(ctx, k, montant):
    w = ctx["w"]
    w.payer(w.membre(int(k)), int(montant), MAINTENANT + 60)


@etape(r"le membre (\d+) a payé (\d+) Ar par Orange Money sous la référence (\S+)")
def _(ctx, k, montant, ref):
    # Le paiement a lieu chez Orange, hors d'Akandray : on le note pour la réponse de Vola.
    ctx.setdefault("orange", {})[ref] = (ctx["w"].membre(int(k)), int(montant), MAINTENANT + 60)


# ---- Actions ----------------------------------------------------------------

@etape(r"la date limite du tour (\d+) est passée")
def _(ctx, k):
    w = ctx["w"]
    w.echeance(w.limite(int(k)))


@etape(r"la date limite du tour (\d+) est passée d'un jour")
def _(ctx, k):
    w = ctx["w"]
    w.echeance(w.limite(int(k)) + JOUR)


@etape(r"le membre (\d+) cotise (\d+) Ar avant la date limite du tour (\d+)")
def _(ctx, k, montant, tour):
    w = ctx["w"]
    w.payer(w.membre(int(k)), int(montant), w.limite(int(tour)) - 2 * JOUR)


@etape(r"le membre (\d+) déclare la référence (\S+)")
def _(ctx, k, ref):
    w = ctx["w"]
    ctx.setdefault("declarations", {})[int(k)] = w.declarer(w.membre(int(k)), ref, MAINTENANT + 120)


@etape(r"Vola confirme la référence (\S+)")
def _(ctx, ref):
    w = ctx["w"]
    _, montant, quand = ctx["orange"][ref]
    for did in ctx["declarations"].values():
        if w.etat().declarations[did].reference == ref:
            w.vola_confirme(did, montant, quand, MAINTENANT + 3600)


@etape(r"le dernier invité est admis (\d+) (minutes|jours) avant la date limite du tour 1")
def _(ctx, combien, unite):
    w = ctx["w"]
    secondes = int(combien) * (60 if unite == "minutes" else JOUR)
    try:
        w.admettre(len(w.etat().membres), w.limite(1) - secondes)
        ctx["refus"] = None
    except T.Refus as r:
        ctx["refus"] = r.code


# ---- Vérifications (les formules) --------------------------------------------

@etape(r"les frais du tour (\d+) valent (\d+) Ar")
def _(ctx, k, frais):
    v = next(v for v in ctx["w"].etat().versements if v.tour == int(k))
    assert v.frais == int(frais)


@etape(r"le bénéficiaire du tour (\d+) reçoit (\d+) Ar")
def _(ctx, k, net):
    v = next(v for v in ctx["w"].etat().versements if v.tour == int(k))
    assert v.net == int(net) and v.net + v.frais == v.brut


@etape(r"le membre (\d+) est signalé en retard de (\d+) Ar au tour (\d+)")
def _(ctx, k, manque, tour):
    w = ctx["w"]
    assert w.etat().retards.get((w.membre(int(k)), int(tour))) == int(manque)


@etape(r"le membre (\d+) n'est pas en retard au tour (\d+)")
def _(ctx, k, tour):
    w = ctx["w"]
    assert (w.membre(int(k)), int(tour)) not in w.etat().retards


@etape(r"le membre (\d+) est crédité de (\d+) Ar")
def _(ctx, k, montant):
    w = ctx["w"]
    assert [c.montant for c in w.etat().credits if c.membre == w.membre(int(k))] == [int(montant)]


@etape(r"le membre (\d+) n'est pas crédité")
def _(ctx, k):
    # Formule choisie : AUCUN crédit au nom de ce membre (plus forte que « pas pour cette déclaration »).
    w = ctx["w"]
    assert all(c.membre != w.membre(int(k)) for c in w.etat().credits)


@etape(r"la déclaration du membre (\d+) est rejetée définitivement pour « (\w+) »")
def _(ctx, k, motif):
    d = ctx["w"].etat().declarations[ctx["declarations"][int(k)]]
    assert d.rejet_definitif == motif


@etape(r"l'admission est refusée")
def _(ctx):
    assert ctx["refus"] is not None


@etape(r"la tontine démarre")
def _(ctx):
    assert ctx["refus"] is None and ctx["w"].etat().statut == "active"


@etape(r"la tontine laisse au moins (\d+) jours? pour cotiser avant le premier tirage")
def _(ctx, jours):
    w = ctx["w"]
    demarrages = [d["at"] for t, d in w.evs if t == "demarrage"]
    assert all(at <= w.limite(1) - int(jours) * JOUR for at in demarrages)


# ---- Exécution ---------------------------------------------------------------

@pytest.mark.parametrize("scenario", parametres(FEATURE))
def test_scenario(scenario):
    executer(scenario)
