"""Configuration des Lambdas : secrets (Secrets Manager), horloge, clients AWS.

En local, LocalStack injecte AWS_ENDPOINT_URL dans chaque Lambda : boto3 parle
alors à LocalStack, jamais à un vrai compte AWS.
"""
from __future__ import annotations

import functools
import json
import os
import time
import urllib.request

import boto3


@functools.lru_cache(maxsize=None)
def client(service: str):
    return boto3.client(service)


@functools.lru_cache(maxsize=None)
def secret(nom_env: str) -> dict | str:
    """Lit (une fois par conteneur) le secret dont le nom est dans la variable d'environnement `nom_env`."""
    valeur = client("secretsmanager").get_secret_value(SecretId=os.environ[nom_env])["SecretString"]
    try:
        return json.loads(valeur)
    except json.JSONDecodeError:
        return valeur


def maintenant(evenement: dict | None = None) -> int:
    """Instant courant. L'horloge simulée n'existe qu'en local (HORLOGE_SIMULEE=1) et seulement
    pour les invocations directes (planificateur, tests), jamais pour l'API publique."""
    if evenement and os.environ.get("HORLOGE_SIMULEE") == "1" and "maintenant" in evenement:
        return int(evenement["maintenant"])
    return int(time.time())


def http_requete(methode: str, url: str, delai: float = 5.0) -> tuple[int, bytes]:
    req = urllib.request.Request(url, method=methode, data=b"" if methode == "POST" else None)
    try:
        with urllib.request.urlopen(req, timeout=delai) as r:
            return r.status, r.read(64 * 1024)
    except urllib.error.HTTPError as e:
        return e.code, e.read(64 * 1024)


def http_get(url: str, delai: float = 5.0) -> tuple[int, bytes]:
    return http_requete("GET", url, delai)


def journaliser(**champs):
    """Trace structurée (une ligne JSON) : CloudWatch Logs. Sert à la vérification de traces (séance 9)."""
    champs.setdefault("instant", time.time())
    print(json.dumps(champs, ensure_ascii=False, default=str), flush=True)
