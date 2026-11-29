"""Adaptateur Python autour du module de calcul PROUVÉ (core/dafny/Akandray.dfy).

Le code de `generated/akandray-py` est produit par `dafny translate py` : il
n'est pas écrit à la main et ne doit pas être modifié. Ce fichier ne fait que
convertir les types Python (UUID, références Orange en texte) vers les entiers
manipulés par Dafny, et inversement.

Base de confiance (ce qui n'est PAS prouvé) :
  * le compilateur Dafny -> Python et le runtime `_dafny` ;
  * cet adaptateur (testé par tests/unit/test_registre_proprietes.py) ;
  * l'encodage injectif des références et des identifiants (testé).
"""
from __future__ import annotations

import os
import sys
import uuid
from dataclasses import dataclass

_GEN = os.path.join(os.path.dirname(os.path.dirname(__file__)), "generated", "akandray-py")
if _GEN not in sys.path:
    sys.path.insert(0, _GEN)

import _dafny  # noqa: E402  (runtime Dafny)
import Akandray as _D  # noqa: E402  (module prouvé, extrait)

_F = _D.default__


# --------------------------------------------------------------------------
# Encodages injectifs texte -> entier naturel
# --------------------------------------------------------------------------

def ref_vers_nat(reference: str) -> int:
    """Encodage injectif : l'octet 0x01 en tête empêche deux chaînes de collisionner."""
    return int.from_bytes(b"\x01" + reference.encode("utf-8"), "big")


def nat_vers_ref(n: int) -> str:
    b = n.to_bytes((n.bit_length() + 7) // 8, "big")
    if not b or b[0] != 1:
        raise ValueError("entier qui n'encode pas une référence")
    return b[1:].decode("utf-8")


def uid_vers_nat(u: str) -> int:
    return uuid.UUID(u).int


def nat_vers_uid(n: int) -> str:
    return str(uuid.UUID(int=n))


# --------------------------------------------------------------------------
# Types Python
# --------------------------------------------------------------------------

@dataclass(frozen=True)
class Credit:
    reference: str
    membre: str
    montant: int
    tour: int
    paye_le: int  # instant epoch (s) du paiement Orange, selon Vola


@dataclass(frozen=True)
class Versement:
    tour: int
    beneficiaire: str
    brut: int
    frais: int
    net: int


class RegistreInvalide(Exception):
    """Le registre reconstruit depuis la base ne satisfait pas l'invariant prouvé."""


def _seq(xs):
    return _dafny.SeqWithoutIsStrInference(list(xs))


class Registre:
    """Registre (immuable) d'une tontine. Toutes les décisions passent par Dafny."""

    def __init__(self, nb_membres: int, membres: list[str], credits: list[Credit] | None = None,
                 versements: list[Versement] | None = None):
        self.nb_membres = nb_membres
        self.membres = list(membres)
        self.credits = list(credits or [])
        self.versements = list(versements or [])

    # -- conversion -------------------------------------------------------
    def _dafny(self):
        cs = [_D.Credit_Credit(ref_vers_nat(c.reference), uid_vers_nat(c.membre), c.montant, c.tour, c.paye_le)
              for c in self.credits]
        ps = [_D.Payout_Payout(v.tour, uid_vers_nat(v.beneficiaire), v.brut, v.frais, v.net)
              for v in self.versements]
        return _D.Ledger_Ledger(self.nb_membres, _seq(uid_vers_nat(m) for m in self.membres), _seq(cs), _seq(ps))

    @staticmethod
    def _depuis_dafny(L) -> "Registre":
        credits = [Credit(nat_vers_ref(c.ref), nat_vers_uid(c.member), c.amount, c.round_, c.paidAt)
                   for c in L.credits]
        versements = [Versement(p.round_, nat_vers_uid(p.beneficiary), p.gross, p.fee, p.net) for p in L.payouts]
        return Registre(L.n, [nat_vers_uid(m) for m in L.members], credits, versements)

    # -- requêtes -----------------------------------------------------------
    def est_valide(self) -> bool:
        return bool(_F.Valid(self._dafny()))

    def verifier(self) -> None:
        if not self.est_valide():
            raise RegistreInvalide("le registre ne satisfait pas Valid (Akandray.dfy)")

    def tour_ouvert(self) -> int:
        return _F.OpenRound(self._dafny())

    def cagnotte(self, tour: int) -> int:
        return _F.Pot(self._dafny().credits, tour)

    def frais(self, brut: int) -> int:
        return _F.Fee(brut, self.nb_membres)

    def deja_credite(self, reference: str) -> bool:
        return any(c.reference == reference for c in self.credits)

    def remboursements_dus(self) -> list[Credit]:
        L = self._dafny()
        return [Credit(nat_vers_ref(c.ref), nat_vers_uid(c.member), c.amount, c.round_, c.paidAt)
                for c in _F.RefundsDue(L)]

    def paye_par(self, membre: str, instant: int) -> int:
        return _F.PaidBy(self._dafny().credits, uid_vers_nat(membre), instant)

    def en_retard(self, membre: str, tour: int, instant_limite: int, montant_min: int) -> bool:
        return bool(_F.Late(self._dafny().credits, uid_vers_nat(membre), tour, instant_limite, montant_min))

    def manque(self, membre: str, tour: int, instant_limite: int, montant_min: int) -> int:
        return _F.Shortfall(self._dafny().credits, uid_vers_nat(membre), tour, instant_limite, montant_min)

    # -- opérations ---------------------------------------------------------
    def crediter(self, reference: str, membre: str, montant: int, paye_le: int) -> tuple["Registre", Credit | None]:
        """Renvoie (nouveau registre, crédit ajouté) ; crédit = None si la référence l'était déjà."""
        r = _F.TryCredit(self._dafny(), ref_vers_nat(reference), uid_vers_nat(membre), montant, paye_le)
        if r.is_None:
            raise RegistreInvalide("crédit refusé par le module prouvé (registre invalide, non-membre ou montant nul)")
        nouveau = Registre._depuis_dafny(r.value)
        ajoute = nouveau.credits[-1] if len(nouveau.credits) > len(self.credits) else None
        return nouveau, ajoute

    def verser(self, graine: int) -> tuple["Registre", Versement]:
        r = _F.TryPayout(self._dafny(), graine)
        if r.is_None:
            raise RegistreInvalide("versement refusé par le module prouvé (registre invalide ou tontine terminée)")
        nouveau = Registre._depuis_dafny(r.value)
        return nouveau, nouveau.versements[-1]
