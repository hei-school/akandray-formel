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
MONTANT_MAX = 2**31 - 1       # `amount` est un int32 dans l'API de Vola
RE_REFERENCE = re.compile(r"^[A-Za-z0-9.\-]{6,40}$")
RE_FRACTION = re.compile(r"\.([0-9]{1,9})(?=Z|[+-]|$)")
STATUTS = frozenset({"VERIFYING", "SUCCEEDED", "FAILED"})
PSP = "ORANGE_MONEY"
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
    montant: int | None     # None tant que le statut n'est pas SUCCEEDED
    email: str              # email sous lequel la référence est enregistrée : PAS une preuve de paiement
    paye_le: int | None     # idem
    maj_le: int | None      # dernière vérification par Vola auprès d'Orange


@dataclass(frozen=True)
class Inconnue:
    """Aucun paiement enregistré dans Vola pour cette référence ET cet email."""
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
    # Vola écrit 0, 3, 6 ou 9 décimales ; fromisoformat (Python 3.10) n'en accepte que 3 ou 6.
    v = RE_FRACTION.sub(lambda m: "." + m.group(1)[:6].ljust(6, "0"), v)
    try:
        d = datetime.fromisoformat(v.replace("Z", "+00:00"))
    except ValueError as e:
        raise VolaInvalide(f"{champ} : date invalide") from e
    if d.tzinfo is None:
        raise VolaInvalide(f"{champ} : fuseau horaire manquant")
    if not (2020 <= d.year <= 2100):
        raise VolaInvalide(f"{champ} : année hors domaine")
    return int(d.timestamp())


def _objet(v: object, champ: str) -> dict:
    if not isinstance(v, dict):
        raise VolaInvalide(f"{champ} : objet JSON attendu")
    return v


def _sans_doublon(paires):
    d = {}
    for k, v in paires:
        if k in d:
            raise VolaInvalide("clé dupliquée")
        d[k] = v
    return d


def _constante_interdite(c):
    raise VolaInvalide(f"constante JSON non standard {c}")


def lire_reponse_vola(code_http: int, corps: bytes, reference_demandee: str,
                      email_demande: str) -> TransactionVola | Inconnue:
    """Lit un `Payment` (docs/vola-api.yml), réponse de GET ou de POST /payment.

    Le schéma de Vola ne rend aucun champ obligatoire : ceux dont dépend un crédit
    le sont ici. Les messages d'erreur ne citent jamais le corps, qui contient la
    clé d'API (`application.apiKey`).
    """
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
    except (UnicodeDecodeError, ValueError, RecursionError) as e:
        raise VolaInvalide("JSON invalide") from e
    doc = _objet(doc, "réponse")
    psp = _objet(doc.get("pspPayment"), "pspPayment")
    payeur = _objet(doc.get("payer"), "payer")

    if psp.get("pspType") != PSP:
        raise VolaInvalide("moyen de paiement inattendu")
    if psp.get("id") != reference_demandee:
        raise VolaInvalide("la réponse ne porte pas sur la référence demandée")
    if payeur.get("email") != email_demande:
        raise VolaInvalide("la réponse ne porte pas sur l'email demandé")
    statut = doc.get("verificationStatus")
    if not isinstance(statut, str) or statut not in STATUTS:
        raise VolaInvalide("statut inconnu")
    verifie = doc.get("lastPspVerificationInstant")
    maj_le = None if verifie is None else _instant(verifie, "lastPspVerificationInstant")
    if statut != "SUCCEEDED":
        # Montant et date de paiement n'ont de sens qu'une fois le paiement retrouvé chez Orange.
        return TransactionVola(reference_demandee, statut, None, email_demande, None, maj_le)
    montant = psp.get("amount")
    if type(montant) is not int or not (1 <= montant <= MONTANT_MAX):
        raise VolaInvalide("montant invalide")
    paye_le = _instant(psp.get("creationInstant"), "pspPayment.creationInstant")
    return TransactionVola(reference_demandee, statut, montant, email_demande, paye_le, maj_le)
