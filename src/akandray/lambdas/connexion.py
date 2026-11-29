"""Lambda « connexion » : inscription et connexion. Seule à détenir la clé de signature des jetons.

Brique éprouvée à la place de Cognito (Cognito n'existe pas dans LocalStack
sans compte) : jetons JWT signés EdDSA (PyJWT + cryptography), mots de passe
dérivés par scrypt (hashlib/OpenSSL). Contrat d'usage, écrit en logique dans
docs/01-specification.md § F19 : algorithme imposé à la vérification (pas
« none »), audience et émetteur vérifiés, expiration courte, comparaison en
temps constant, même réponse et même coût que l'identifiant existe ou non.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import secrets
import time
import uuid

import jwt

from ..core.tontine import RE_EMAIL
from ..core.vola import est_numero_orange, normaliser_msisdn
from ..infra import db
from ..infra.config import journaliser, secret
from .http import ErreurHttp, chemin, corps_json, reponse

DUREE_JETON = 12 * 3600
SCRYPT = dict(n=2**14, r=8, p=1, dklen=32)
_LEURRE = "scrypt$" + base64.b64encode(b"\0" * 16).decode() + "$" + base64.b64encode(b"\0" * 32).decode()


def hacher(mdp: str) -> str:
    sel = os.urandom(16)
    h = hashlib.scrypt(mdp.encode(), salt=sel, **SCRYPT)
    return f"scrypt${base64.b64encode(sel).decode()}${base64.b64encode(h).decode()}"


def verifier_mdp(mdp: str, stocke: str) -> bool:
    _, sel, h = stocke.split("$")
    calcule = hashlib.scrypt(mdp.encode(), salt=base64.b64decode(sel), **SCRYPT)
    return hmac.compare_digest(calcule, base64.b64decode(h))


def emettre_jeton(user_id: str, maintenant: int) -> str:
    cle = secret("SECRET_JWT_PRIVE")["pem"]
    return jwt.encode({"sub": user_id, "sid": secrets.token_hex(16), "iat": maintenant,
                       "exp": maintenant + DUREE_JETON, "iss": "akandray", "aud": "akandray-api"},
                      cle, algorithm="EdDSA")


def inscrire(d: dict) -> dict:
    nom = d.get("nom")
    email = (d.get("email") or "").strip().lower()
    tel = d.get("telephone") or ""
    mdp = d.get("mot_de_passe") or ""
    langue = d.get("langue", "mg")
    if not isinstance(nom, str) or not (1 <= len(nom.strip()) <= 80) or any(ord(c) < 32 for c in nom):
        raise ErreurHttp(400, "nom_invalide")
    if not RE_EMAIL.match(email):
        raise ErreurHttp(400, "email_invalide")
    if not est_numero_orange(tel):
        raise ErreurHttp(400, "numero_orange_invalide")
    if not isinstance(mdp, str) or not (10 <= len(mdp) <= 128):
        raise ErreurHttp(400, "mot_de_passe_trop_court")
    if langue not in ("mg", "fr"):
        raise ErreurHttp(400, "langue_invalide")
    user_id = str(uuid.uuid4())
    try:
        with db.transaction() as depot:
            depot.creer_personne(user_id, nom.strip(), email, normaliser_msisdn(tel), hacher(mdp), langue)
            depot.verrouiller("global")
            depot.ajouter("global", "inscription", {"user_id": user_id, "at": int(time.time())})
    except Exception as e:  # unicité e-mail / téléphone : réponse volontairement générique
        if "unique" in str(e).lower() or "duplicate" in str(e).lower():
            raise ErreurHttp(409, "inscription_impossible")
        raise
    return {"user_id": user_id}


def connecter(d: dict) -> dict:
    ident = (d.get("identifiant") or "").strip().lower()
    mdp = d.get("mot_de_passe") or ""
    if not isinstance(mdp, str) or len(mdp) > 128:
        raise ErreurHttp(401, "identifiants_incorrects")
    try:
        ident = normaliser_msisdn(ident)
    except ValueError:
        pass
    with db.transaction() as depot:
        trouve = depot.personne_par_identifiant(ident)
    # Même travail (un scrypt) que l'identifiant existe ou non : pas d'oracle temporel.
    ok = verifier_mdp(mdp, trouve[1] if trouve else _LEURRE) and trouve is not None
    if not ok:
        raise ErreurHttp(401, "identifiants_incorrects")
    return {"jeton": emettre_jeton(trouve[0], int(time.time())), "user_id": trouve[0]}


def handler(evenement, contexte):
    try:
        route = chemin(evenement)
        if evenement.get("httpMethod") != "POST":
            raise ErreurHttp(405, "methode_interdite")
        d = corps_json(evenement)
        if route == ["inscription"]:
            return reponse(201, inscrire(d))
        if route == ["connexion"]:
            return reponse(200, connecter(d))
        raise ErreurHttp(404, "introuvable")
    except ErreurHttp as e:
        return reponse(e.statut, {"erreur": e.code})
    except Exception as e:  # pas de détail technique vers le client
        journaliser(type="erreur", lambda_="connexion", erreur=repr(e))
        return reponse(500, {"erreur": "erreur_interne"})
