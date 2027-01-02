"""Lambda « api » : point d'APPLICATION des décisions d'accès (séance 10).

Chaque route est associée à (action Cedar, ressource). La décision est
demandée à la Lambda authz ; l'API ne prend AUCUNE décision d'accès elle-même.

Non-interférence (F11) côté erreurs : pour une ressource liée à une tontine,
un refus et une ressource inexistante produisent EXACTEMENT la même réponse
(404, même corps). Sinon le message d'erreur révélerait qu'une tontine existe.
"""
from __future__ import annotations

import hashlib
import hmac
import json
import os
import time
import uuid
from datetime import date

from ..core import calendrier, chaine as CH, tontine as T
from ..core.pseudonymes import flux_anonyme
from ..core.vola import reference_valide
from ..infra import db
from ..infra.config import client, journaliser, secret
from .http import ErreurHttp, chemin, corps_json, jeton, reponse

INTROUVABLE = (404, "introuvable")


# ---------------------------------------------------------------------------
# Autorisation (appel du point de décision)
# ---------------------------------------------------------------------------

def autoriser(evenement: dict, action: str, type_: str, rid: str, liee_a_tontine: bool) -> dict:
    j = jeton(evenement)
    if not j:
        raise ErreurHttp(401, "non_connecte")
    r = client("lambda").invoke(FunctionName=os.environ["AUTHZ_FONCTION"],
                                Payload=json.dumps({"jeton": j, "action": action,
                                                    "ressource": {"type": type_, "id": rid}}).encode())
    d = json.loads(r["Payload"].read() or b"{}")
    if d.get("decision") == "Allow":
        return d
    if not d.get("principal"):
        raise ErreurHttp(401, "non_connecte")
    if liee_a_tontine:
        raise ErreurHttp(*INTROUVABLE)
    raise ErreurHttp(403, "interdit")


def appliquer(depot, chaine: str, resultat: T.Resultat):
    for type_, donnees in resultat.evenements:
        depot.ajouter(chaine, type_, donnees)
    for n in resultat.notifications:
        depot.notifier(n)


def refus_metier(e: T.Refus, **contexte):
    statut = 409 if e.code not in ("contact_invalide", "nom_invalide", "montant_invalide", "nb_membres_invalide",
                                   "echeance_invalide", "duree_invalide", "invitations_insuffisantes", "invitation_en_double",
                                   "reference_invalide") else 400
    return ErreurHttp(statut, e.code, **limites(e.code, **contexte))


def limites(code: str, duree: int | str = calendrier.MOIS, maintenant: int = 0) -> dict:
    """Limites en vigueur, pour que l'interface explique le refus sans les recopier."""
    if code == "echeance_invalide":
        tot, tard = T.dates_possibles(calendrier.date_locale(maintenant), duree)
        return {"min_jours": T.ECHEANCE_MIN_JOURS, "au_plus_tot": tot.isoformat(), "au_plus_tard": tard.isoformat()}
    if code == "admissions_closes":
        return {"min_jours": T.ECHEANCE_MIN_JOURS}
    if code == "duree_invalide":
        return {"min_duree": calendrier.DUREE_MIN_JOURS, "max_duree": calendrier.DUREE_MAX_JOURS}
    if code == "nb_membres_invalide":
        return {"min_membres": T.NB_MEMBRES_MIN, "max_membres": T.NB_MEMBRES_MAX}
    return {}


def cle_session(sid: str) -> bytes:
    return hmac.new(secret("SECRET_PSEUDONYMES")["cle"].encode(), sid.encode(), hashlib.sha256).digest()


# ---------------------------------------------------------------------------
# Vues
# ---------------------------------------------------------------------------

def vue_membre(depot, e: T.EtatTontine, moi: str) -> dict:
    """Ce que voit un membre : tout, en clair, au fur et à mesure (pas les retards des autres)."""
    noms = depot.noms(list(set(e.membres) | {e.president}))
    chaine = db.chaine_tontine(e.id)
    tete = depot.tete(chaine)
    cotisations = [{"membre": noms.get(c.membre, "?"), "montant": c.montant, "tour": c.tour,
                    "date": calendrier.date_locale(c.paye_le).isoformat()} for c in e.credits]
    mes = []
    for d in e.declarations.values():
        if d.membre == moi:
            statut = "confirme" if d.credit else ("rejete" if d.rejet_definitif else
                                                  ("non_confirme" if d.rejet_provisoire else "en_attente"))
            mes.append({"reference": d.reference, "statut": statut, "motif": d.rejet_definitif,
                        "declare_le": d.at})
    tour_ouvert = len(e.versements) + 1
    return {
        "id": e.id, "nom": e.nom, "montant_min": e.montant_min, "nb_membres": e.nb_membres, "statut": e.statut,
        "frais_pourcentage": e.nb_membres, "president": noms.get(e.president),
        "membres": [{"id": m, "nom": noms.get(m, "?"), "rang": i + 1} for i, m in enumerate(e.membres)],
        "duree_echeance": e.duree_echeance, "echeances": [d.isoformat() for d in e.echeances()],
        "cotisations": cotisations,
        "cagnotte_en_cours": sum(c.montant for c in e.credits if c.tour == tour_ouvert),
        "tirages": [{"tour": k, "beneficiaire": noms.get(t["beneficiaire"], "?"), "beneficiaire_id": t["beneficiaire"],
                     "ronde_balise": t["ronde_balise"], "alea": t["alea"], "restants": t["restants"]}
                    for k, t in sorted(e.tirages.items())],
        "versements": [{"tour": v.tour, "beneficiaire": noms.get(v.beneficiaire, "?"), "brut": v.brut,
                        "frais": v.frais, "net": v.net, "reference_orange": e.executions.get(v.tour),
                        "confirme": v.tour in e.confirmations, "pour_moi": v.beneficiaire == moi}
                       for v in e.versements],
        "mes_paiements": mes,
        "mes_retards": [{"tour": k, "manque": m} for (u, k), m in sorted(e.retards.items()) if u == moi],
        "chaine": {"seq": tete[0] if tete else 0, "tete": tete[1] if tete else CH.GENESE,
                   "ancre": derniere_ancre(chaine)},
    }


def derniere_ancre(chaine: str) -> dict | None:
    try:
        s3 = client("s3")
        objets = s3.list_objects_v2(Bucket=os.environ["BUCKET_ANCRES"], Prefix=f"ancres/{chaine}/").get("Contents", [])
        if not objets:
            return None
        dernier = max(objets, key=lambda o: o["Key"])
        return json.loads(s3.get_object(Bucket=os.environ["BUCKET_ANCRES"], Key=dernier["Key"])["Body"].read())
    except Exception as e:
        journaliser(type="avertissement", message="ancre illisible", erreur=repr(e))
        return None


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

def route(evenement: dict):
    m = evenement.get("httpMethod")
    p = chemin(evenement)
    maintenant = int(time.time())

    if m == "GET" and p == ["moi"]:
        d = autoriser(evenement, "voir_flux", "Plateforme", "akandray", False)
        moi = d["principal"]
        with db.transaction() as depot:
            pers = depot.personne(moi)
            tontines = []
            for c in depot.tontines_de(moi):
                e = T.etat_depuis_evenements(depot.evenements(c))
                tontines.append({"id": e.id, "nom": e.nom, "statut": e.statut, "nb_membres": e.nb_membres,
                                 "membres": len(e.membres), "president": e.president == moi})
            invitations = []
            for inv, tid in depot.invitations_pour({pers["email"], pers["telephone"]}):
                e = T.etat_depuis_evenements(depot.evenements(db.chaine_tontine(tid)))
                i = e.invitations[inv]
                if e.statut == "en_attente" and moi not in e.membres:
                    invitations.append({"invitation_id": inv, "tontine": e.nom, "montant_min": e.montant_min,
                                        "nb_membres": e.nb_membres, "premiere_echeance": e.premiere_echeance.isoformat(),
                                        "duree_echeance": e.duree_echeance,
                                        "places_restantes": e.nb_membres - len(e.membres),
                                        "ma_reponse": i.reponse})
            # Pour le président : invités qui ont accepté et attendent son admission
            a_admettre = []
            for c in depot.tontines_de(moi):
                e = T.etat_depuis_evenements(depot.evenements(c))
                if e.president == moi and e.statut == "en_attente":
                    noms = depot.noms([i.utilisateur for i in e.invitations.values() if i.utilisateur])
                    a_admettre += [{"tontine_id": e.id, "tontine": e.nom, "invitation_id": i.id,
                                    "nom": noms.get(i.utilisateur, "?")}
                                   for i in e.invitations.values() if i.reponse is True and not i.admis]
        return 200, {"moi": {"id": moi, "nom": pers["nom"], "langue": pers["langue"]}, "tontines": tontines,
                     "invitations": invitations, "a_admettre": a_admettre}

    if m == "POST" and p == ["tontines"]:
        d = autoriser(evenement, "creer_tontine", "Plateforme", "akandray", False)
        moi = d["principal"]
        b = corps_json(evenement)
        tid = str(uuid.uuid4())
        invites = b.get("invites") if isinstance(b.get("invites"), list) else []
        duree = b.get("duree_echeance", calendrier.MOIS)
        if not calendrier.duree_valide(duree):
            raise refus_metier(T.Refus("duree_invalide"))
        try:
            premiere = date.fromisoformat(str(b.get("premiere_echeance")))
        except ValueError:
            raise ErreurHttp(400, "echeance_invalide", **limites("echeance_invalide", duree, maintenant))
        with db.transaction() as depot:
            pers = depot.personne(moi)
            try:
                r, contacts = T.creer_tontine(tid, moi, {pers["email"], pers["telephone"]}, b.get("nom"),
                                              b.get("montant_min"), premiere, b.get("nb_membres"),
                                              [(str(uuid.uuid4()), c) for c in invites], maintenant, duree)
            except T.Refus as e:
                raise refus_metier(e, duree=duree, maintenant=maintenant)
            chaine = db.chaine_tontine(tid)
            depot.verrouiller(chaine)
            appliquer(depot, chaine, r)
            depot.enregistrer_contacts(tid, contacts)
        return 201, {"id": tid}

    if len(p) == 2 and p[0] == "tontines" and m == "GET":
        d = autoriser(evenement, "voir_tontine", "Tontine", p[1], True)
        with db.transaction() as depot:
            e = T.etat_depuis_evenements(depot.evenements(db.chaine_tontine(p[1])))
            return 200, vue_membre(depot, e, d["principal"])

    if len(p) == 2 and p[0] == "tontines" and m in ("PATCH", "PUT", "DELETE"):
        autoriser(evenement, "modifier_parametres", "Tontine", p[1], True)   # toujours refusé (F14)
        raise ErreurHttp(*INTROUVABLE)

    if len(p) == 3 and p[0] == "tontines" and p[2] == "journal" and m == "GET":
        autoriser(evenement, "voir_journal", "Tontine", p[1], True)
        with db.transaction() as depot:
            ms = depot.maillons(db.chaine_tontine(p[1]))
        return 200, {"genese": CH.GENESE, "maillons": [m_.__dict__ for m_ in ms],
                     "formule": "empreinte(i) = SHA256(empreinte(i-1)|seq|chaine|type|contenu)"}

    if len(p) == 3 and p[0] == "tontines" and p[2] == "cotisations" and m == "POST":
        d = autoriser(evenement, "declarer_cotisation", "Tontine", p[1], True)
        ref = str(corps_json(evenement).get("reference", "")).strip().upper()
        if not reference_valide(ref):
            raise ErreurHttp(400, "reference_invalide")
        chaine = db.chaine_tontine(p[1])
        with db.transaction() as depot:
            depot.verrouiller(chaine)
            e = T.etat_depuis_evenements(depot.evenements(chaine))
            try:
                appliquer(depot, chaine, T.declarer(e, str(uuid.uuid4()), d["principal"], ref, maintenant))
            except T.Refus as x:
                raise refus_metier(x)
        return 202, {"statut": "en_attente", "message": "verification_par_vola_jusqu_a_un_jour"}

    if len(p) == 3 and p[0] == "invitations" and p[2] in ("reponse", "admission") and m == "POST":
        action = "repondre_invitation" if p[2] == "reponse" else "admettre_membre"
        d = autoriser(evenement, action, "Invitation", p[1], True)
        with db.transaction() as depot:
            tid, _ = depot.invitation(p[1])
            chaine = db.chaine_tontine(tid)
            depot.verrouiller(chaine)
            e = T.etat_depuis_evenements(depot.evenements(chaine))
            try:
                if action == "repondre_invitation":
                    r = T.repondre_invitation(e, p[1], d["principal"], bool(corps_json(evenement).get("accepte")),
                                              maintenant)
                else:
                    r = T.admettre(e, p[1], d["principal"], maintenant)
            except T.Refus as x:
                raise refus_metier(x)
            appliquer(depot, chaine, r)
        return 200, {"ok": True}

    if len(p) == 5 and p[0] == "tontines" and p[2] == "versements" and p[4] == "confirmation" and m == "POST":
        d = autoriser(evenement, "confirmer_reception", "Versement", f"{p[1]}:{p[3]}", True)
        chaine = db.chaine_tontine(p[1])
        with db.transaction() as depot:
            depot.verrouiller(chaine)
            e = T.etat_depuis_evenements(depot.evenements(chaine))
            try:
                appliquer(depot, chaine, T.confirmer_reception(e, int(p[3]), d["principal"], maintenant))
            except T.Refus as x:
                raise refus_metier(x)
        return 200, {"ok": True}

    if m == "GET" and p == ["flux"]:
        d = autoriser(evenement, "voir_flux", "Plateforme", "akandray", False)
        with db.transaction() as depot:
            evs = depot.flux()
        return 200, {"evenements": flux_anonyme(evs, cle_session(d["sid"]))[-200:]}

    # ------------------------------ Administration ---------------------------
    if m == "GET" and p == ["admin", "ordres"]:
        autoriser(evenement, "voir_ordres", "Plateforme", "akandray", False)
        ordres, incoherentes = [], []
        with db.transaction() as depot:
            for c in depot.chaines_tontines():
                # Une chaîne incohérente ne doit pas bloquer les versements des autres tontines
                # (défaut trouvé par le test de bout en bout) : elle est signalée, pas ignorée.
                try:
                    e = T.etat_depuis_evenements(depot.evenements(c))
                except Exception as x:
                    journaliser(type="chaine_incoherente", chaine=c, erreur=repr(x))
                    incoherentes.append(c.split(":", 1)[1])
                    continue
                for v in e.versements:
                    if v.tour not in e.executions:
                        ordres.append({"type": "versement", "tontine_id": e.id, "tour": v.tour, "montant": v.net,
                                       "telephone": depot.personne(v.beneficiaire)["telephone"]})
                for did, (membre, montant) in e.remboursements.items():
                    if did not in e.remboursements_executes:
                        ordres.append({"type": "remboursement", "tontine_id": e.id, "declaration_id": did,
                                       "montant": montant, "telephone": depot.personne(membre)["telephone"]})
        return 200, {"ordres": ordres, "chaines_incoherentes": incoherentes}

    if len(p) in (4, 5) and p[:2] == ["admin", "versements"] and m == "POST":
        d = autoriser(evenement, "enregistrer_versement", "Versement", f"{p[2]}:{p[3]}", False)
        b = corps_json(evenement)
        chaine = db.chaine_tontine(p[2])
        with db.transaction() as depot:
            if not depot.existe(chaine):
                raise ErreurHttp(*INTROUVABLE)
            depot.verrouiller(chaine)
            e = T.etat_depuis_evenements(depot.evenements(chaine))
            try:
                if len(p) == 5 and p[4] == "annulation":
                    r = T.annuler_execution(e, int(p[3]), str(b.get("motif", "")), d["principal"], maintenant)
                else:
                    r = T.enregistrer_execution(e, int(p[3]), str(b.get("reference_orange", "")).upper(),
                                                d["principal"], maintenant)
            except T.Refus as x:
                raise refus_metier(x)
            appliquer(depot, chaine, r)
        return 200, {"ok": True}

    if len(p) == 4 and p[:2] == ["admin", "remboursements"] and m == "POST":
        d = autoriser(evenement, "enregistrer_remboursement", "Remboursement", f"{p[2]}:{p[3]}", False)
        chaine = db.chaine_tontine(p[2])
        with db.transaction() as depot:
            if not depot.existe(chaine):
                raise ErreurHttp(*INTROUVABLE)
            depot.verrouiller(chaine)
            e = T.etat_depuis_evenements(depot.evenements(chaine))
            try:
                r = T.enregistrer_remboursement(e, p[3], str(corps_json(evenement).get("reference_orange", "")).upper(),
                                                d["principal"], maintenant)
            except T.Refus as x:
                raise refus_metier(x)
            appliquer(depot, chaine, r)
        return 200, {"ok": True}

    raise ErreurHttp(*INTROUVABLE)


def handler(evenement, contexte):
    debut = time.time()
    statut = 500
    try:
        statut, corps = route(evenement)
        return reponse(statut, corps)
    except ErreurHttp as e:
        statut = e.statut
        return reponse(e.statut, {"erreur": e.code, **e.details})
    except Exception as e:
        journaliser(type="erreur", lambda_="api", erreur=repr(e))
        return reponse(500, {"erreur": "erreur_interne"})
    finally:
        # Trace pour l'objectif de service (séance 9) : une ligne par requête.
        journaliser(type="requete", methode=evenement.get("httpMethod"), statut=statut,
                    latence_ms=round((time.time() - debut) * 1000, 1))
