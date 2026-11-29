"""Faux services externes pour l'environnement local (séance 7).

  /vola/...   : faux Vola, conforme à docs/vola-api.yml (HYPOTHÈSE, pas la vraie API)
  /drand/...  : fausse balise publique d'aléa, au format de drand (HTTP API v1)
  /_sim/...   : simulation (paiements Orange, changements de statut, pannes) —
                n'existe PAS en production ; sert aux tests de bout en bout.

Comportements modélisés (axiomes H-VOLA-* de docs/02-hypotheses.md) :
  * une transaction n'est visible de Vola qu'après un « relevé » (404 avant) ;
  * statuts non monotones : FAILED peut redevenir SUCCEEDED ;
  * Vola ne lie PAS la référence à la personne qui la déclare à Akandray ;
  * pannes : 500, 429, réponses tronquées ou mal formées.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from datetime import datetime, timedelta, timezone

from flask import Flask, Response, jsonify, request

app = Flask(__name__)
VERROU = threading.Lock()
TZ = timezone(timedelta(hours=3))

CLE_API = os.environ.get("VOLA_CLE_API", "cle-vola-locale")
NUMERO_AKANDRAY = os.environ.get("NUMERO_AKANDRAY", "+261320000001")
GENESE = int(os.environ.get("DRAND_GENESE", "1692803367"))
PERIODE = int(os.environ.get("DRAND_PERIODE", "3"))
# En local, l'horloge des Lambdas est simulée : on autorise la balise à servir des rondes « futures ».
BALISE_STRICTE = os.environ.get("BALISE_STRICTE", "0") == "1"
SECRET_BALISE = os.environ.get("SECRET_BALISE", secrets.token_hex(32)).encode()

transactions: dict[str, dict] = {}     # référence -> transaction
visibles: set[str] = set()
panne = {"mode": None}
appels: list[dict] = []                # journal des requêtes reçues (contrat d'usage, F16)


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, TZ).isoformat()


# ------------------------------- Vola --------------------------------------

@app.get("/vola/v1/transactions/<reference>")
def vola_transaction(reference):
    with VERROU:
        appels.append({"reference": reference, "instant": time.time()})
    if request.headers.get("X-Api-Key") != CLE_API:
        return jsonify(error="UNAUTHORIZED"), 401
    mode = panne["mode"]
    if mode == "500":
        return jsonify(error="INTERNAL"), 500
    if mode == "429":
        return jsonify(error="TOO_MANY_REQUESTS"), 429
    if mode == "lent":
        time.sleep(8)
    with VERROU:
        tx = transactions.get(reference)
        if tx is None or reference not in visibles:
            return jsonify(error="NOT_FOUND"), 404
        corps = dict(tx)
    if mode == "tronque":
        return Response(json.dumps(corps)[:25], status=200, mimetype="application/json")
    if mode == "montant_texte":
        corps["amount"] = str(corps["amount"])
    if mode == "autre_reference":
        corps["reference"] = "AUTRE" + reference
    return jsonify(corps)


# ------------------------------- drand -------------------------------------

@app.get("/drand/info")
def drand_info():
    return jsonify(genesis_time=GENESE, period=PERIODE, hash="faux-drand-local", schemeID="fake")


@app.get("/drand/public/<int:ronde>")
def drand_ronde(ronde):
    if ronde < 1:
        return jsonify(error="ronde invalide"), 400
    if BALISE_STRICTE and GENESE + (ronde - 1) * PERIODE > time.time():
        return jsonify(error="ronde pas encore émise"), 425
    alea = hmac.new(SECRET_BALISE, str(ronde).encode(), hashlib.sha256).hexdigest()
    return jsonify(round=ronde, randomness=alea, signature=hashlib.sha256(alea.encode()).hexdigest())


# ------------------------------- Simulation --------------------------------

@app.post("/_sim/orange/paiement")
def sim_paiement():
    d = request.get_json(force=True)
    ref = d.get("reference") or f"MP{datetime.now(TZ):%y%m%d}.{secrets.token_hex(3).upper()}"
    t = d.get("transaction_date") or _iso(time.time())
    with VERROU:
        transactions[ref] = {
            "reference": ref, "status": d.get("status", "PENDING"), "amount": d["amount"], "currency": "MGA",
            "payer_msisdn": d["payer_msisdn"], "payee_msisdn": d.get("payee_msisdn", NUMERO_AKANDRAY),
            "transaction_date": t, "updated_at": _iso(time.time()),
        }
        if d.get("visible", True):
            visibles.add(ref)
    return jsonify(reference=ref), 201


@app.post("/_sim/vola/<reference>/statut")
def sim_statut(reference):
    statut = request.get_json(force=True)["status"]
    with VERROU:
        transactions[reference]["status"] = statut
        transactions[reference]["updated_at"] = _iso(time.time())
    return jsonify(ok=True)


@app.post("/_sim/vola/<reference>/releve")
def sim_releve(reference):
    with VERROU:
        visibles.add(reference)
    return jsonify(ok=True)


@app.post("/_sim/pannes")
def sim_pannes():
    panne["mode"] = request.get_json(force=True).get("mode")
    return jsonify(mode=panne["mode"])


@app.get("/_sim/appels")
def sim_appels():
    with VERROU:
        return jsonify(appels=list(appels))


@app.post("/_sim/reinitialiser")
def sim_reinitialiser():
    with VERROU:
        transactions.clear()
        visibles.clear()
        appels.clear()
        panne["mode"] = None
    return jsonify(ok=True)


@app.get("/sante")
def sante():
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, threaded=True)
