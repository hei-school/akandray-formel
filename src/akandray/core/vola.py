"""Lecteur des réponses de Vola (séance 4 : fuzzé, propriété F18).

F18 : toute réponse invalide est rejetée sans aucun effet sur le registre :
  ∀ rep. ¬valide(rep) → lire(rep) lève VolaInvalide ∧ registre' = registre
La seconde moitié est garantie par construction : ce module est pur (aucune
écriture), et l'appelant n'écrit qu'avec une TransactionVola renvoyée ici.

Classement : règle précise, preuve trop chère (JSON, dates) => spécification
+ tests de propriétés + fuzzing (tests/unit/test_vola.py, fuzz/fuzz_vola.py).
"""
from __future__ import annotations

import json
import re
from dataclasses import dataclass
from datetime import datetime

TAILLE_MAX = 16 * 1024
MONTANT_MAX = 10_000_000_000  # 10 milliards d'ariary : au-delà, réponse absurde
RE_REFERENCE = re.compile(r"^[A-Za-z0-9.\-]{6,40}$")
STATUTS = frozenset({"PENDING", "SUCCEEDED", "FAILED"})
RE_MSISDN = re.compile(r"^(?:\+?261|0)(3[2-9])(\d{7})$")
PREFIXES_ORANGE = frozenset({"32", "37"})


class VolaInvalide(ValueError):
    """Réponse de Vola mal formée ou incohérente : on l'ignore, sans effet."""


class VolaIndisponible(Exception):
    """Vola n'a pas répondu utilement (5xx, 429, 401...) : on réessaiera."""


@dataclass(frozen=True)
class TransactionVola:
    reference: str
    statut: str
    montant: int
    payeur: str
    beneficiaire: str
    paye_le: int
    maj_le: int


@dataclass(frozen=True)
class Inconnue:
    """Vola ne connaît pas (encore) la référence."""
    reference: str


def normaliser_msisdn(s: str) -> str:
    """Forme canonique +2613XXXXXXXX ; lève ValueError sinon."""
    if not isinstance(s, str):
        raise ValueError("numéro non textuel")
    t = s.replace(" ", "")
    m = RE_MSISDN.match(t)
    if not m:
        raise ValueError("numéro malgache invalide")
    return f"+261{m.group(1)}{m.group(2)}"


def est_numero_orange(s: str) -> bool:
    try:
        return normaliser_msisdn(s)[4:6] in PREFIXES_ORANGE
    except ValueError:
        return False


def reference_valide(r: object) -> bool:
    return isinstance(r, str) and RE_REFERENCE.match(r) is not None


def _instant(v: object, champ: str) -> int:
    if not isinstance(v, str) or len(v) > 40:
        raise VolaInvalide(f"{champ} : date absente")
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError as e:
        raise VolaInvalide(f"{champ} : date invalide") from e
    if d.tzinfo is None:
        raise VolaInvalide(f"{champ} : fuseau horaire manquant")
    if not (2020 <= d.year <= 2100):
        raise VolaInvalide(f"{champ} : année hors domaine")
    return int(d.timestamp())


def _sans_doublon(paires):
    d = {}
    for k, v in paires:
        if k in d:
            raise VolaInvalide(f"clé dupliquée {k!r}")
        d[k] = v
    return d


def _constante_interdite(c):
    raise VolaInvalide(f"constante JSON non standard {c}")


def lire_reponse_vola(code_http: int, corps: bytes, reference_demandee: str,
                      numero_akandray: str) -> TransactionVola | Inconnue:
    if not reference_valide(reference_demandee):
        raise ValueError("référence demandée invalide (erreur de l'appelant)")
    if code_http == 404:
        return Inconnue(reference_demandee)
    if code_http != 200:
        raise VolaIndisponible(f"HTTP {code_http}")
    if not isinstance(corps, (bytes, bytearray)) or len(corps) > TAILLE_MAX:
        raise VolaInvalide("corps absent ou trop grand")
    try:
        texte = bytes(corps).decode("utf-8")
        doc = json.loads(texte, object_pairs_hook=_sans_doublon, parse_constant=_constante_interdite)
    except VolaInvalide:
        raise
    except (UnicodeDecodeError, json.JSONDecodeError, RecursionError) as e:
        raise VolaInvalide("JSON invalide") from e
    if not isinstance(doc, dict):
        raise VolaInvalide("objet JSON attendu")

    ref = doc.get("reference")
    if ref != reference_demandee:
        raise VolaInvalide("la réponse ne porte pas sur la référence demandée")
    statut = doc.get("status")
    if not isinstance(statut, str) or statut not in STATUTS:
        raise VolaInvalide("statut inconnu")
    montant = doc.get("amount")
    if type(montant) is not int or not (1 <= montant <= MONTANT_MAX):
        raise VolaInvalide("montant invalide")
    if doc.get("currency") != "MGA":
        raise VolaInvalide("devise inattendue")
    try:
        payeur = normaliser_msisdn(doc.get("payer_msisdn"))
        beneficiaire = normaliser_msisdn(doc.get("payee_msisdn"))
    except ValueError as e:
        raise VolaInvalide("numéro invalide") from e
    if beneficiaire != normaliser_msisdn(numero_akandray):
        raise VolaInvalide("paiement reçu sur un autre numéro que celui d'Akandray")
    paye_le = _instant(doc.get("transaction_date"), "transaction_date")
    maj_le = _instant(doc.get("updated_at"), "updated_at")
    return TransactionVola(ref, statut, montant, payeur, beneficiaire, paye_le, maj_le)
