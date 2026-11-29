"""Chaîne d'empreintes (formule F13), vérifiable par tous.

  ∀ i > 0. empreinte(i) = SHA256(empreinte(i−1) ‖ "|" ‖ seq ‖ "|" ‖ chaîne ‖ "|" ‖ type ‖ "|" ‖ contenu(i))
  empreinte(0) = "0" × 64

Le même calcul est fait par PostgreSQL (db/schema.sql, déclencheur
evenement_chainer), par ce module, et par le navigateur du membre (web/app.js).
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

GENESE = "0" * 64


@dataclass(frozen=True)
class Maillon:
    seq: int
    chaine: str
    type: str
    contenu: str
    empreinte_prec: str
    empreinte: str


def empreinte(prec: str, seq: int, chaine: str, type_: str, contenu: str) -> str:
    return hashlib.sha256(f"{prec}|{seq}|{chaine}|{type_}|{contenu}".encode("utf-8")).hexdigest()


def premier_maillon_invalide(maillons: list[Maillon]) -> int | None:
    """Renvoie l'indice du premier maillon qui viole F13, ou None si la chaîne est intègre."""
    prec = GENESE
    for i, m in enumerate(maillons):
        if m.seq != i + 1 or m.empreinte_prec != prec:
            return i
        if m.empreinte != empreinte(prec, m.seq, m.chaine, m.type, m.contenu):
            return i
        prec = m.empreinte
    return None


def tete(maillons: list[Maillon]) -> str:
    return maillons[-1].empreinte if maillons else GENESE
