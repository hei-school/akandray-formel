"""Décision de la synchronisation avec Vola, pour UNE déclaration.

C'est la traduction en code de l'action `Decide` du modèle TLA+
models/tla/VolaSync.tla (version corrigée). Les propriétés vérifiées par TLC
sur le modèle sont F5 (pas de double crédit), F6 (vivacité), F7
(correspondance faible : tout crédit est précédé d'un paiement de la référence) et
F16 (contrat Vola : FAILED n'est jamais définitif).

F7 est FAIBLE : Vola ne communique pas le numéro qui a payé. Une référence payée
est créditée au PREMIER membre qui l'a déclarée, même si un autre l'a payée
(docs/01-specification.md, F7 ; docs/03-menaces.md).

L'atomicité « vérifier qu'aucun crédit n'existe, puis créditer » n'est PAS
assurée ici mais par PostgreSQL (verrou par chaîne + index unique sur la
référence créditée), comme dans le modèle corrigé.
"""
from __future__ import annotations

from dataclasses import dataclass

from .vola import Inconnue, TransactionVola

JOUR = 86400
DELAI_REJET_PROVISOIRE = 3 * JOUR   # Vola confirme « jusqu'à un jour » ; marge x3
DELAI_ABANDON = 30 * JOUR           # H-VOLA-4 : après 30 jours le statut Vola est final


@dataclass(frozen=True)
class Crediter:
    montant: int
    paye_le: int


@dataclass(frozen=True)
class Rejeter:
    motif: str          # payeur_different | deja_creditee | non_confirme
    provisoire: bool


@dataclass(frozen=True)
class Attendre:
    pass


@dataclass(frozen=True)
class Terminer:
    pass


Decision = Crediter | Rejeter | Attendre | Terminer


def decider(age: int, observation: TransactionVola | Inconnue | None, email_declarant: str,
            credit_existant: str | None, rejet_provisoire_deja: bool) -> Decision:
    """
    age                 : secondes écoulées depuis la déclaration
    observation         : réponse lue (None si Vola indisponible)
    email_declarant     : email du membre qui a déclaré, celui transmis à Vola
    credit_existant     : None, "cette_declaration" ou "autre" (la référence est déjà créditée)
    """
    if credit_existant == "cette_declaration":
        return Terminer()
    if credit_existant == "autre":
        return Rejeter("deja_creditee", provisoire=False)
    if isinstance(observation, TransactionVola) and observation.statut == "SUCCEEDED":
        # Défense en profondeur : Vola filtre déjà par email et le lecteur rejette un autre email.
        # Cela ne prouve PAS que le déclarant a payé.
        if observation.email != email_declarant:
            return Rejeter("payeur_different", provisoire=False)
        return Crediter(observation.montant, observation.paye_le)
    # VERIFYING, FAILED (jamais définitif), inconnue ou Vola indisponible : on attend.
    if age >= DELAI_ABANDON:
        return Rejeter("non_confirme", provisoire=False)
    if age >= DELAI_REJET_PROVISOIRE and not rejet_provisoire_deja:
        return Rejeter("non_confirme", provisoire=True)
    return Attendre()


def premieres_declarations(en_cours: list[tuple[str, str, str]]) -> set[str]:
    """Pour chaque référence, la plus ancienne déclaration en cours : la seule transmise à Vola.

    en_cours : (chaîne, declaration_id, référence), de la plus ancienne à la plus récente.
    Vola attache définitivement une référence au premier email transmis. Sans cette
    règle, un échec passager sur la première déclaration laisserait passer la seconde.
    """
    premieres: dict[str, str] = {}
    for _, declaration_id, reference in en_cours:
        premieres.setdefault(reference, declaration_id)
    return set(premieres.values())
