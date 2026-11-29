"""Lambda « sync_vola » : interroge Vola chaque heure et crédite les cotisations confirmées.

Conception vérifiée par TLC (models/tla/VolaSync.tla, variante corrigée) :
  Lire   : HORS transaction, on interroge Vola sur une référence DÉCLARÉE (F16) ;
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

from ..core import tontine as T
from ..core.vola import Inconnue, VolaIndisponible, VolaInvalide, lire_reponse_vola
from ..infra import db
from ..infra.config import http_get, journaliser, maintenant, secret


class PanneSimulee(Exception):
    pass


def interroger_vola(reference: str):
    conf = secret("SECRET_VOLA")
    code, corps = http_get(f"{conf['url']}/v1/transactions/{reference}", {"X-Api-Key": conf["cle"]})
    return lire_reponse_vola(code, corps, reference, os.environ["NUMERO_AKANDRAY"])


def traiter(chaine: str, declaration_id: str, reference: str, now: int, panne: str | None) -> str:
    # --- Lire (hors verrou) ---
    try:
        obs = interroger_vola(reference)
    except VolaIndisponible:
        obs = None
    except VolaInvalide as e:
        journaliser(type="vola_invalide", reference=reference, erreur=str(e))
        obs = None    # F18 : réponse invalide => aucun effet sur le registre
    journaliser(type="observation", reference=reference, declaration_id=declaration_id,
                statut=getattr(obs, "statut", "INCONNUE" if isinstance(obs, Inconnue) else "INDISPONIBLE"))
    # --- Decider (atomique) ---
    with db.transaction() as depot:
        depot.verrouiller(chaine)
        e = T.etat_depuis_evenements(depot.evenements(chaine))
        decl = e.declarations[declaration_id]
        if decl.finalisee:
            return "deja_finalisee"
        credite = depot.declaration_creditee_pour(reference)
        existant = None if credite is None else ("cette_declaration" if credite == declaration_id else "autre")
        tel = depot.personne(decl.membre)["telephone"]
        r = T.observer_vola(e, declaration_id, obs, tel, existant, now)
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
    bilan = {}
    for chaine, did, ref in en_cours:
        try:
            bilan[did] = traiter(chaine, did, ref, now, panne)
        except PanneSimulee:
            bilan[did] = "panne_avant_commit"
        except Exception as e:   # une déclaration en erreur ne bloque pas les autres
            journaliser(type="erreur", lambda_="sync_vola", declaration_id=did, erreur=repr(e))
            bilan[did] = "erreur"
    return {"traitees": len(en_cours), "bilan": bilan}
