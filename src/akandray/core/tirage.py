"""Tirage au sort de l'ordre des tours (formule F8).

Exigence (décision du 2 janvier 2027, docs/00-exigences.md) : toute la liste des tours est
tirée UNE fois, au démarrage de la tontine, et connue de tous ses membres. Ensuite, plus
aucun hasard : à chaque échéance, la cagnotte va au membre prévu par la liste.

Conception : le hasard ne vient PAS d'Akandray. Les graines sont dérivées de la valeur
publiée par une balise publique d'aléa (drand, « League of Entropy ») pour la première
ronde émise plus de MARGE secondes APRÈS le démarrage. Le numéro de ronde est une fonction
publique de l'instant du démarrage. Donc :
  * quand la dernière admission est enregistrée, la valeur n'existe pas encore (H-BAL-1) :
    la marge couvre la durée maximale d'une requête (30 s) ;
  * Akandray ne peut choisir ni la valeur (H-BAL-2), ni la ronde ;
  * après le tirage, tout membre recalcule la liste.

bénéficiaire(k) = restants(k)[graine(k) mod |restants(k)|]. La graine fait 512 bits, le
biais du modulo est donc inférieur à 2^-500 (test statistique : test_tirage.py).
"""
from __future__ import annotations

import hashlib


def ronde_balise(instant: int, genese: int, periode: int) -> int:
    """Première ronde drand émise strictement après `instant`.

    Une ronde r est émise à l'instant genese + (r-1)·periode.
    Division ENTIÈRE (//) : la version d'origine passait par un flottant (/) et devenait
    fausse au-delà de 2^53 s (trouvé en séance 2). Précondition : periode > 0.
    """
    if type(periode) is not int or periode <= 0:
        raise ValueError("période de la balise : entier strictement positif attendu")
    if instant < genese:
        return 1
    return (instant - genese) // periode + 2


def instant_ronde(r: int, genese: int, periode: int) -> int:
    return genese + (r - 1) * periode


def graine(tontine_id: str, tour: int, ronde: int, alea_hex: str) -> int:
    base = f"akandray/tirage/v1|{tontine_id}|{tour}|{ronde}|{alea_hex.lower()}".encode()
    h1 = hashlib.sha256(base + b"|1").digest()
    h2 = hashlib.sha256(base + b"|2").digest()
    return int.from_bytes(h1 + h2, "big")


MARGE = 60      # secondes entre le démarrage et la ronde utilisée


def ronde_du_demarrage(demarree_le: int, genese: int, periode: int) -> int:
    return ronde_balise(demarree_le + MARGE, genese, periode)


def ordre_des_tours(tontine_id: str, membres: list[str], ronde: int, alea_hex: str) -> list[tuple[str, list[str]]]:
    """Pour chaque tour 1..N : (bénéficiaire, membres qui restaient). C'est une permutation des membres."""
    restants, sortie = list(membres), []
    for tour in range(1, len(membres) + 1):
        b = restants[graine(tontine_id, tour, ronde, alea_hex) % len(restants)]
        sortie.append((b, list(restants)))
        restants.remove(b)
    return sortie
