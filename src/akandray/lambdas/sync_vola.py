"""Lambda « sync_vola » : interroge Vola chaque heure et crédite les cotisations confirmées.

Conception vérifiée par TLC (models/tla/VolaSync.tla, variante corrigée) :
  Lire   : HORS transaction, on interroge Vola sur une référence DÉCLARÉE (F16),
           et on l'y enregistre si Vola ne la connaît pas. Seule la PREMIÈRE
           déclaration d'une référence est transmise (F7 faible) ;
           la réponse peut être périmée quand on l'applique : c'est prévu.
  Decider: UNE transaction : verrou de la chaîne, relecture de l'état, re-vérification
           qu'aucun crédit n'existe pour la référence (toutes tontines), décision
           (decision_sync.decider), INSERT du crédit + notification (boîte d'envoi).
           L'index unique `credit_reference_unique` rattrape toute course restante.
  Panne  : une Lambda tuée avant COMMIT n'écrit rien ; après COMMIT, le prochain
           passage ne trouve plus la déclaration « en cours ». Aucun double crédit.

Injection de pannes (séance 9, local uniquement) : l'événement d'invocation peut
contenir {"panne": "avant_commit" | "apres_commit"}.
"""
from __future__ import annotations

import os
from urllib.parse import urlencode

from ..core import tontine as T
from ..core.decision_sync import premieres_declarations
from ..core.vola import PSP, Inconnue, VolaIndisponible, VolaInvalide, lire_reponse_vola
from ..infra import db
from ..infra.config import http_requete, journaliser, maintenant, secret


class PanneSimulee(Exception):
    pass


def interroger_vola(reference: str, email: str):
    """Lit le paiement ; s'il n'existe pas, l'enregistre, et Vola le vérifiera de façon asynchrone.

    Si la référence est déjà prise par un autre email, GET répond 404 puis POST une
    erreur : VolaIndisponible, donc on attend, sans effet sur le registre.
    """
    conf = secret("SECRET_VOLA")
    # L'API impose la clé dans l'URL : ne jamais journaliser `url`.
    url = f"{conf['url']}/payment?" + urlencode({"apiKey": conf["cle"], "payerEmail": email, "pspType": PSP,
                                                 "pspPaymentId": reference})
    obs = lire_reponse_vola(*http_requete("GET", url), reference, email)
    if isinstance(obs, Inconnue):
        obs = lire_reponse_vola(*http_requete("POST", url), reference, email)
    return obs


def traiter(chaine: str, declaration_id: str, reference: str, now: int, panne: str | None,
            premiere: bool = True) -> str:
    # --- Lire (hors verrou) ---
    with db.transaction() as depot:
        membre = T.etat_depuis_evenements(depot.evenements(chaine)).declarations[declaration_id].membre
        email = depot.personne(membre)["email"]
    try:
        obs = interroger_vola(reference, email) if premiere else None
    except VolaIndisponible:
        obs = None
    except VolaInvalide as e:
        journaliser(type="vola_invalide", reference=reference, erreur=str(e))
        obs = None    # F18 : réponse invalide => aucun effet sur le registre
    journaliser(type="observation", reference=reference, declaration_id=declaration_id,
                statut=getattr(obs, "statut", "INCONNUE" if isinstance(obs, Inconnue) else
                               "INDISPONIBLE" if premiere else "NON_DEMANDE"))
    # --- Decider (atomique) ---
    with db.transaction() as depot:
        depot.verrouiller(chaine)
        e = T.etat_depuis_evenements(depot.evenements(chaine))
        decl = e.declarations[declaration_id]
        if decl.finalisee:
            return "deja_finalisee"
        credite = depot.declaration_creditee_pour(reference)
        existant = None if credite is None else ("cette_declaration" if credite == declaration_id else "autre")
        r = T.observer_vola(e, declaration_id, obs, email, existant, now)
        for type_, d in r.evenements:
            depot.ajouter(chaine, type_, d)
            journaliser(type=type_, chaine=chaine, reference=reference, declaration_id=declaration_id,
                        membre=d.get("membre", decl.membre), montant=d.get("montant"), motif=d.get("motif"),
                        provisoire=d.get("provisoire"))
        for n in r.notifications:
            depot.notifier(n)
        if panne == "avant_commit" and r.evenements:
            raise PanneSimulee("panne simulée avant COMMIT")
    if panne == "apres_commit" and r.evenements:
        journaliser(type="panne", moment="apres_commit", reference=reference)
        os._exit(1)   # la Lambda meurt brutalement, comme si elle était tuée
    return ",".join(t for t, _ in r.evenements) or "attente"


def handler(evenement, contexte):
    evenement = evenement or {}
    now = maintenant(evenement)
    panne = evenement.get("panne") if os.environ.get("HORLOGE_SIMULEE") == "1" else None
    with db.transaction() as depot:
        en_cours = depot.declarations_en_cours()
    premieres = premieres_declarations(en_cours)
    bilan = {}
    for chaine, did, ref in en_cours:
        try:
            bilan[did] = traiter(chaine, did, ref, now, panne, did in premieres)
        except PanneSimulee:
            bilan[did] = "panne_avant_commit"
        except Exception as e:   # une déclaration en erreur ne bloque pas les autres
            journaliser(type="erreur", lambda_="sync_vola", declaration_id=did, erreur=repr(e))
            bilan[did] = "erreur"
    return {"traitees": len(en_cours), "bilan": bilan}
