"""Tirage au sort du bénéficiaire (formule F8).

Exigence : « Personne, ni les membres ni Akandray, ne peut connaître ou choisir
le bénéficiaire avant le tirage. »

Conception : le hasard ne vient PAS d'Akandray. La graine est dérivée de la
valeur publiée par une balise publique d'aléa (drand, « League of Entropy »)
pour la première ronde émise APRÈS l'échéance. Le numéro de ronde est une
fonction publique de l'instant de l'échéance, fixé à la création de la tontine.
Donc :
  * avant l'échéance, la valeur n'existe pas encore (hypothèse H-BAL-1) ;
  * Akandray ne peut pas choisir la valeur (hypothèse H-BAL-2), ni la ronde ;
  * après le tirage, tout membre recalcule l'index et vérifie le bénéficiaire.

Le choix parmi les restants est fait par le module prouvé (TryPayout, F1/F8) :
bénéficiaire = restants[graine mod |restants|]. La graine fait 512 bits, le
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
