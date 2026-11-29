"""Décision de la synchronisation avec Vola, pour UNE déclaration.

C'est la traduction en code de l'action `Decide` du modèle TLA+
models/tla/VolaSync.tla (version corrigée). Les propriétés vérifiées par TLC
sur le modèle sont F5 (pas de double crédit), F6 (vivacité), F7
(correspondance : tout crédit est précédé du paiement du membre crédité) et
F16 (contrat Vola : FAILED n'est jamais définitif).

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


def decider(age: int, observation: TransactionVola | Inconnue | None, telephone_declarant: str,
            credit_existant: str | None, rejet_provisoire_deja: bool) -> Decision:
    """
    age                 : secondes écoulées depuis la déclaration
    observation         : réponse lue (None si Vola indisponible)
    telephone_declarant : numéro Orange Money du membre qui a déclaré (normalisé)
    credit_existant     : None, "cette_declaration" ou "autre" (la référence est déjà créditée)
    """
    if credit_existant == "cette_declaration":
        return Terminer()
    if credit_existant == "autre":
        return Rejeter("deja_creditee", provisoire=False)
    if isinstance(observation, TransactionVola) and observation.statut == "SUCCEEDED":
        # F7 / séance 11 : Vola ne lie pas la référence au déclarant ; Akandray le fait.
        if observation.payeur != telephone_declarant:
            return Rejeter("payeur_different", provisoire=False)
        return Crediter(observation.montant, observation.paye_le)
    # PENDING, FAILED (jamais définitif), inconnue ou Vola indisponible : on attend.
    if age >= DELAI_ABANDON:
        return Rejeter("non_confirme", provisoire=False)
    if age >= DELAI_REJET_PROVISOIRE and not rejet_provisoire_deja:
        return Rejeter("non_confirme", provisoire=True)
    return Attendre()
