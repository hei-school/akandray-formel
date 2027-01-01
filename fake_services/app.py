"""Faux services externes pour l'environnement local (séance 7).

  /vola/...   : faux Vola, conforme à docs/vola-api.yml (extrait de la vraie API)
  /drand/...  : fausse balise publique d'aléa, au format de drand (HTTP API v1)
  /_sim/...   : simulation (paiements Orange, changements de statut, pannes) —
                n'existe PAS en production ; sert aux tests de bout en bout.

Comportements modélisés (axiomes H-VOLA-* de docs/02-hypotheses.md) :
  * un paiement n'existe dans Vola qu'après POST /payment (404 avant) ; il reste
    VERIFYING jusqu'au « relevé » des transactions Orange ;
  * statuts non monotones : FAILED peut redevenir SUCCEEDED ;
  * une référence appartient au PREMIER email enregistré (404 puis 500 pour les
    autres), et Vola ne dit PAS quel numéro a payé ;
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
import uuid
from datetime import datetime, timedelta, timezone

from flask import Flask, Response, jsonify, request

app = Flask(__name__)
VERROU = threading.Lock()
TZ = timezone(timedelta(hours=3))

CLE_API = os.environ.get("VOLA_CLE_API", "cle-vola-locale")
GENESE = int(os.environ.get("DRAND_GENESE", "1692803367"))
PERIODE = int(os.environ.get("DRAND_PERIODE", "3"))
# En local, l'horloge des Lambdas est simulée : on autorise la balise à servir des rondes « futures ».
BALISE_STRICTE = os.environ.get("BALISE_STRICTE", "0") == "1"
SECRET_BALISE = os.environ.get("SECRET_BALISE", secrets.token_hex(32)).encode()

transactions: dict[str, dict] = {}     # référence -> transaction chez Orange
paiements: dict[str, dict] = {}        # référence -> paiement enregistré dans Vola
visibles: set[str] = set()
panne = {"mode": None}
appels: list[dict] = []                # journal des requêtes reçues (contrat d'usage, F16)


def _iso(t: float) -> str:
    return datetime.fromtimestamp(t, TZ).isoformat()


# ------------------------------- Vola --------------------------------------

def _payment(p: dict) -> dict:
    """Schéma Payment de docs/vola-api.yml. Le statut se déduit de ce qu'Orange a relevé."""
    ref = p["reference"]
    tx = transactions.get(ref) if ref in visibles and p["verifie"] else None
    paye = tx is not None and tx["status"] == "SUCCEEDED"
    return {
        "id": p["id"],
        "pspPayment": {"pspType": "ORANGE_MONEY", "id": ref, "amount": tx["amount"] if paye else None,
                       "creationInstant": tx["transaction_date"] if paye else None},
        "creationInstant": p["creation"],
        "lastPspVerificationInstant": _iso(time.time()) if p["verifie"] else None,
        "verificationAttemptNb": 1 if p["verifie"] else 0,
        "payer": {"email": p["email"]},
        "application": {"name": "akandray", "apiKey": CLE_API},
        "verificationStatus": "SUCCEEDED" if paye else "FAILED" if tx and tx["status"] == "FAILED" else "VERIFYING",
    }


@app.route("/vola/payment", methods=["GET", "POST"])
def vola_payment():
    ref, email = request.args.get("pspPaymentId"), request.args.get("payerEmail")
    with VERROU:
        appels.append({"reference": ref, "methode": request.method, "instant": time.time()})
    if request.args.get("apiKey") != CLE_API:
        return jsonify(error="Unauthorized"), 401
    if not ref or not email or request.args.get("pspType") != "ORANGE_MONEY":
        return jsonify(error="Bad Request"), 400
    mode = panne["mode"]
    if mode == "500":
        return jsonify(error="Internal Server Error"), 500
    if mode == "429":
        return jsonify(error="Too Many Requests"), 429
    if mode == "lent":
        time.sleep(8)
    with VERROU:
        p = paiements.get(ref)
        if request.method == "POST":
            if p is not None:       # déjà enregistrée, quel que soit l'email
                return jsonify(error="Internal Server Error"), 500
            p = paiements[ref] = {"id": str(uuid.uuid4()), "reference": ref, "email": email,
                                  "creation": _iso(time.time()), "verifie": False}
            corps = _payment(p)     # vérification asynchrone : la réponse est toujours VERIFYING
            p["verifie"] = True
        elif p is None or p["email"] != email:
            return jsonify(error="Not Found"), 404
        else:
            corps = _payment(p)
    if mode == "tronque":
        return Response(json.dumps(corps)[:25], status=200, mimetype="application/json")
    if mode == "montant_texte":
        corps["pspPayment"]["amount"] = str(corps["pspPayment"]["amount"])
    if mode == "autre_reference":
        corps["pspPayment"]["id"] = "AUTRE" + ref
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
            "reference": ref, "status": d.get("status", "PENDING"), "amount": d["amount"],
            "payer_msisdn": d["payer_msisdn"], "transaction_date": t,
        }
        if d.get("visible", True):
            visibles.add(ref)
    return jsonify(reference=ref), 201


@app.post("/_sim/vola/<reference>/statut")
def sim_statut(reference):
    statut = request.get_json(force=True)["status"]
    with VERROU:
        transactions[reference]["status"] = statut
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
        paiements.clear()
        visibles.clear()
        appels.clear()
        panne["mode"] = None
    return jsonify(ok=True)


@app.get("/sante")
def sante():
    return jsonify(ok=True)


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080, threaded=True)
