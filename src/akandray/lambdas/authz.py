"""Lambda « authz » : point de décision central (séance 10).

  * vérifie le jeton (signature EdDSA, émetteur, audience, expiration) ;
  * lit ELLE-MÊME les attributs dans la base (jamais ceux fournis par l'appelant) ;
  * évalue les politiques Cedar (policies.cedar, prouvées équivalentes à φ) ;
  * journalise chaque décision (table decision_autorisation, ajout seul) ;
  * REFUSE en cas d'erreur, quelle qu'elle soit (échec fermé).

Seule la Lambda API peut l'invoquer (politique de ressource, infra/iam/).
"""
from __future__ import annotations

import os
import re

import cedarpy
import jwt

from ..core import tontine as T
from ..core.vola import normaliser_msisdn
from ..infra import db
from ..infra.config import journaliser, secret

ICI = os.path.dirname(os.path.abspath(__file__))
DOSSIER = os.path.join(os.path.dirname(ICI), "authz")
POLITIQUES = cedarpy.PolicySet.from_str(open(os.path.join(DOSSIER, "policies.cedar")).read()) \
    if hasattr(cedarpy, "PolicySet") else open(os.path.join(DOSSIER, "policies.cedar")).read()
SCHEMA = open(os.path.join(DOSSIER, "akandray.cedarschema")).read()
RE_UUID = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$")
ACTIONS = {"voir_tontine", "voir_journal", "declarer_cotisation", "modifier_parametres", "retirer_membre",
           "quitter_tontine", "repondre_invitation", "admettre_membre", "confirmer_reception",
           "enregistrer_versement", "enregistrer_remboursement", "creer_tontine", "voir_flux", "voir_ordres"}
AUCUN = {"type": "Utilisateur", "id": "aucun"}


def verifier_jeton(j: str) -> dict:
    cle = secret("SECRET_JWT_PUBLIC")["pem"]
    return jwt.decode(j, cle, algorithms=["EdDSA"], audience="akandray-api", issuer="akandray",
                      options={"require": ["exp", "iat", "sub", "sid"]})


def U(u: str) -> dict:
    return {"type": "Utilisateur", "id": u}


def entite_tontine(depot, tid: str) -> tuple[dict, list, T.EtatTontine | None]:
    """Entité Tontine lue dans la base ; une tontine inexistante n'a aucun membre (refus uniforme)."""
    ref = {"type": "Tontine", "id": tid}
    evs = depot.evenements(db.chaine_tontine(tid)) if RE_UUID.match(tid) else []
    if not evs:
        return ref, [{"uid": ref, "attrs": {"tresorier": AUCUN, "membres": [], "statut": "inexistante"},
                      "parents": []}], None
    e = T.etat_depuis_evenements(evs)
    ents = [{"uid": ref, "attrs": {"tresorier": U(e.tresorier), "membres": [U(m) for m in e.membres],
                                   "statut": e.statut}, "parents": []}]
    ents += [{"uid": U(m), "attrs": {"admin": False}, "parents": []} for m in set(e.membres) | {e.tresorier}]
    return ref, ents, e


def construire(depot, principal: str, type_: str, rid: str) -> tuple[dict, list]:
    ents = []
    if type_ == "Tontine":
        r, ents, _ = entite_tontine(depot, rid)
    elif type_ == "Invitation":
        r = {"type": "Invitation", "id": rid}
        inv = depot.invitation(rid) if RE_UUID.match(rid) else None
        tid = inv[0] if inv else "00000000-0000-0000-0000-000000000000"
        rt, ents, e = entite_tontine(depot, tid)
        invite, reponse = AUCUN, "inexistante"
        if inv and e is not None and rid in e.invitations:
            p = depot.personne(principal)
            contacts = {p["email"], p["telephone"]} if p else set()
            invite = U(principal) if inv[1] in contacts else AUCUN
            i = e.invitations[rid]
            reponse = "en_attente" if i.reponse is None else ("acceptee" if i.reponse else "refusee")
        ents.append({"uid": r, "attrs": {"tontine": rt, "invite": invite, "reponse": reponse}, "parents": []})
    elif type_ == "Versement":
        tid, _, tour = rid.partition(":")
        r = {"type": "Versement", "id": rid}
        rt, ents, e = entite_tontine(depot, tid)
        benef = AUCUN
        if e is not None and tour.isdigit():
            v = next((v for v in e.versements if v.tour == int(tour)), None)
            benef = U(v.beneficiaire) if v else AUCUN
        ents.append({"uid": r, "attrs": {"tontine": rt, "beneficiaire": benef}, "parents": []})
    elif type_ == "Remboursement":
        tid, _, _ = rid.partition(":")
        r = {"type": "Remboursement", "id": rid}
        rt, ents, _ = entite_tontine(depot, tid)
        ents.append({"uid": r, "attrs": {"tontine": rt}, "parents": []})
    elif type_ == "Plateforme":
        r = {"type": "Plateforme", "id": "akandray"}
        ents.append({"uid": r, "attrs": {}, "parents": []})
    else:
        raise ValueError("type de ressource inconnu")
    # Le principal, avec SES attributs lus dans la base (écrase une éventuelle copie ci-dessus)
    ents = [x for x in ents if x["uid"] != U(principal)]
    ents.append({"uid": U(principal), "attrs": {"admin": depot.est_admin(principal)}, "parents": []})
    if AUCUN not in [x["uid"] for x in ents]:
        ents.append({"uid": AUCUN, "attrs": {"admin": False}, "parents": []})
    return r, ents


def decider(evenement: dict) -> dict:
    action = evenement.get("action")
    res = evenement.get("ressource") or {}
    type_, rid = str(res.get("type", "")), str(res.get("id", ""))[:80]
    principal = None
    try:
        if action not in ACTIONS:
            raise ValueError("action inconnue")
        claims = verifier_jeton(evenement.get("jeton") or "")
        principal = claims["sub"]
        with db.transaction() as depot:
            r, ents = construire(depot, principal, type_, rid)
            out = cedarpy.is_authorized({"principal": U(principal), "action": {"type": "Action", "id": action},
                                         "resource": r, "context": {}}, POLITIQUES, ents, schema=SCHEMA)
            if out.diagnostics.errors:
                raise RuntimeError(f"erreurs Cedar {out.diagnostics.errors}")
            decision = "Allow" if out.decision == cedarpy.Decision.Allow else "Deny"
            motif = ",".join(sorted(out.diagnostics.reasons)) or "aucune_politique"
            depot.journaliser_decision(principal, action, f"{type_}:{rid}", decision, motif)
        journaliser(type="decision", principal=principal, action=action, ressource=f"{type_}:{rid}",
                    decision=decision)
        return {"decision": decision, "principal": principal, "sid": claims["sid"]}
    except Exception as e:  # échec fermé
        journaliser(type="decision", principal=principal, action=action, ressource=f"{type_}:{rid}",
                    decision="Deny", erreur=type(e).__name__)
        try:
            with db.transaction() as depot:
                depot.journaliser_decision(principal or "anonyme", str(action)[:40], f"{type_}:{rid}", "Deny",
                                           f"erreur:{type(e).__name__}")
        except Exception:
            pass
        return {"decision": "Deny", "principal": principal if isinstance(e, (ValueError, RuntimeError)) else None}


def handler(evenement, contexte):
    return decider(evenement)


__all__ = ["handler", "normaliser_msisdn"]
