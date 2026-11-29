"""Lambda « versement » (échéancier) : à chaque date limite, tire le bénéficiaire au sort,
calcule la cagnotte et les frais AVEC LE MODULE PROUVÉ, émet l'ordre de versement ;
signale aussi les retards (J+1) et prépare les rappels (J-2).

Le versement lui-même est exécuté à la main par Akandray depuis son numéro
Orange Money (Vola ne sait qu'encaisser) ; l'administrateur enregistre ensuite
la référence de la transaction (API /admin/versements).
"""
from __future__ import annotations

import json
import os

from ..core import tirage, tontine as T
from ..infra import db
from ..infra.config import http_get, journaliser, maintenant


def balise_http():
    """Balise publique d'aléa (drand). Une ronde non encore émise renvoie None."""
    base = os.environ["DRAND_URL"]
    cache: dict[int, str | None] = {}

    def lire(ronde: int) -> str | None:
        if ronde not in cache:
            code, corps = http_get(f"{base}/public/{ronde}")
            cache[ronde] = None
            if code == 200:
                d = json.loads(corps)
                if d.get("round") == ronde and isinstance(d.get("randomness"), str) and len(d["randomness"]) == 64:
                    cache[ronde] = d["randomness"].lower()
        return cache[ronde]
    return lire


def handler(evenement, contexte):
    now = maintenant(evenement or {})
    genese, periode = int(os.environ["DRAND_GENESE"]), int(os.environ["DRAND_PERIODE"])
    balise = balise_http()
    with db.transaction() as depot:
        chaines = depot.chaines_tontines()
    bilan = {}
    for chaine in chaines:
        try:
            # Pré-lecture des rondes nécessaires, hors verrou (appels réseau)
            with db.transaction() as depot:
                e = T.etat_depuis_evenements(depot.evenements(chaine))
            if e.statut == "active":
                for k in range(len(e.versements) + 1, e.nb_membres + 1):
                    if now >= e.limite(k):
                        balise(tirage.ronde_balise(e.limite(k), genese, periode))
            with db.transaction() as depot:
                depot.verrouiller(chaine)
                e = T.etat_depuis_evenements(depot.evenements(chaine))
                r = T.traiter_echeances(e, now, balise, genese, periode)
                for type_, d in r.evenements:
                    depot.ajouter(chaine, type_, d)
                    journaliser(type=type_, chaine=chaine, **{k: v for k, v in d.items() if k != "restants"})
                for n in r.notifications:
                    depot.notifier(n)
            bilan[chaine] = [t for t, _ in r.evenements]
        except Exception as x:
            journaliser(type="erreur", lambda_="versement", chaine=chaine, erreur=repr(x))
            bilan[chaine] = ["erreur"]
    return {"bilan": bilan}
