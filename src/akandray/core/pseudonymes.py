"""Flux public anonymisé (séance 5, formule F11 de non-interférence).

F11 : pour tout utilisateur v et toute paire d'états s1, s2 qui ne diffèrent
que par des données secrètes (identités des membres, noms des tontines,
références, numéros), si pub(s1) = pub(s2) alors
      flux(v, s1, k) = flux(v, s2, k)          pour la même clé de session k.

Construction qui rend F11 vraie PAR CONSTRUCTION : la sortie est calculée
uniquement à partir de pub(s) (projection publique, définie ci-dessous) et de
la clé de session. Les identifiants sont remplacés par leur RANG d'apparition
dans le flux, puis le rang est transformé en pseudonyme par HMAC(k, rang). La
clé k est tirée à chaque connexion : les pseudonymes changent d'une visite à
l'autre (exigence « recalculés à chaque connexion »).

Ce que F11 NE garantit PAS (limite assumée, docs/03-menaces.md) : la structure
publique elle-même (montants, dates au jour près, nombre de membres) reste
visible, comme l'exige le cahier des charges ; un observateur qui connaît déjà
ces valeurs peut relier une tontine d'une visite à l'autre.
"""
from __future__ import annotations

import hashlib
import hmac

from .calendrier import date_locale

NOMS = ["Ravinala", "Baobab", "Vanille", "Lémurien", "Fosa", "Tsingy", "Voara", "Rary", "Zebu", "Kintana",
        "Volana", "Rano", "Ala", "Vato", "Tanety", "Riaka", "Hazo", "Voninkazo", "Sahona", "Vorona",
        "Tsara", "Fanilo", "Lanitra", "Masoandro", "Rivotra", "Ony", "Farihy", "Nosy", "Tendrombohitra", "Lohasaha"]
COULEURS = ["mena", "manga", "maitso", "fotsy", "mavo", "volomparasy", "volondavenona", "mainty",
            "volomboasary", "volokafe"]

# Événements publiés dans le flux et champs publics de chacun.
# (Les retards, déclarations et rejets n'y figurent pas : personne ne doit se sentir humilié.)
CHAMPS_PUBLICS = {
    "creation": ("nb_membres", "montant_min"),
    "admission": ("membre",),
    "demarrage": (),
    "credit": ("membre", "montant", "tour"),
    "tirage": ("beneficiaire", "tour"),
    "ordre_versement": ("beneficiaire", "tour", "net"),
    "frais": ("tour", "montant"),
    "versement_execute": ("tour",),
    "ordre_remboursement": ("membre", "montant"),
    "terminaison": (),
    "expiration": (),
}
CHAMPS_PERSONNE = {"membre", "beneficiaire"}


def projection_publique(evenements: list[tuple[str, str, dict, int]]) -> list[dict]:
    """pub(s) : (tontine, type, données, instant) -> forme sans aucun identifiant ni nom.

    Les identifiants deviennent des rangs d'apparition : tontine n°i, membre n°j de cette tontine.
    """
    rang_tontine: dict[str, int] = {}
    rang_membre: dict[str, dict[str, int]] = {}
    sortie = []
    for tontine_id, type_, donnees, instant in evenements:
        if type_ not in CHAMPS_PUBLICS:
            continue
        rt = rang_tontine.setdefault(tontine_id, len(rang_tontine) + 1)
        membres = rang_membre.setdefault(tontine_id, {})
        e = {"type": type_, "tontine": rt, "date": date_locale(instant).isoformat()}
        for champ in CHAMPS_PUBLICS[type_]:
            v = donnees[champ]
            if champ in CHAMPS_PERSONNE:
                v = membres.setdefault(v, len(membres) + 1)
            e[champ] = v
        sortie.append(e)
    return sortie


class Pseudonymiseur:
    def __init__(self, cle_session: bytes):
        if len(cle_session) < 16:
            raise ValueError("clé de session trop courte")
        self._cle = cle_session
        self._pris: set[str] = set()
        self._cache: dict[str, str] = {}

    def _prf(self, message: str) -> int:
        return int.from_bytes(hmac.new(self._cle, message.encode(), hashlib.sha256).digest()[:8], "big")

    ESSAIS_ALEATOIRES = 32

    def _nom(self, etiquette: str, avec_couleur: bool) -> str:
        """Pseudonyme unique dans la session ; termine toujours.

        Avant (séance 2) : `while True` parmi 30 × 90 = 2 700 noms de membre ; au 2 701e membre
        de la plateforme, la boucle ne finissait jamais et GET /flux tombait pour tous.
        Maintenant : quelques tirages pseudo-aléatoires (forme « Nom 23 », inchangée), puis un
        sondage linéaire BORNÉ sur un nombre assez large pour qu'un nom libre existe :
        avec d chiffres il y a 9·10^(d−1) nombres par préfixe, et l'on choisit d tel que
        9·10^(d−1) > |noms déjà pris| ; par les tiroirs, un des nombres sondés est libre.
        Le nom ne dépend que de l'étiquette (donc de pub(s)), de la clé et des noms déjà
        donnés : F11 est conservée.
        """
        if etiquette in self._cache:
            return self._cache[etiquette]

        def prefixe(x: int) -> str:
            p = NOMS[x % len(NOMS)]
            if avec_couleur:
                p += " " + COULEURS[(x // len(NOMS)) % len(COULEURS)]
            return p

        def retenir(nom: str) -> str:
            self._pris.add(nom)
            self._cache[etiquette] = nom
            return nom

        for essai in range(self.ESSAIS_ALEATOIRES):
            x = self._prf(f"{etiquette}|{essai}")
            nom = f"{prefixe(x)} {(x // 1000) % 90 + 10}"
            if nom not in self._pris:
                return retenir(nom)

        x = self._prf(f"{etiquette}|sondage")
        chiffres = 3
        while 9 * 10 ** (chiffres - 1) <= len(self._pris):
            chiffres += 1
        bas, etendue = 10 ** (chiffres - 1), 9 * 10 ** (chiffres - 1)
        depart = (x // 1000) % etendue
        for i in range(etendue):
            nom = f"{prefixe(x)} {bas + (depart + i) % etendue}"
            if nom not in self._pris:
                return retenir(nom)
        raise AssertionError("inatteignable : 9·10^(d−1) > |noms pris| garantit un nom libre")

    def tontine(self, rang: int) -> str:
        return "Akandray " + self._nom(f"t|{rang}", True)

    def membre(self, rang_tontine: int, rang: int) -> str:
        return self._nom(f"m|{rang_tontine}|{rang}", False)


def flux_anonyme(evenements: list[tuple[str, str, dict, int]], cle_session: bytes) -> list[dict]:
    """Sortie publique : ne dépend QUE de projection_publique(evenements) et de la clé (F11)."""
    p = Pseudonymiseur(cle_session)
    sortie = []
    for e in projection_publique(evenements):
        f = dict(e)
        f["tontine"] = p.tontine(e["tontine"])
        for champ in CHAMPS_PERSONNE & e.keys():
            f[champ] = p.membre(e["tontine"], e[champ])
        sortie.append(f)
    return sortie
