"""Utilitaires communs aux Lambdas derrière API Gateway (intégration proxy)."""
from __future__ import annotations

import json

TAILLE_MAX_CORPS = 8 * 1024


class ErreurHttp(Exception):
    def __init__(self, statut: int, code: str, **details):
        super().__init__(code)
        self.statut, self.code, self.details = statut, code, details


def reponse(statut: int, corps) -> dict:
    return {
        "statusCode": statut,
        "headers": {"Content-Type": "application/json; charset=utf-8", "Cache-Control": "no-store",
                    "X-Content-Type-Options": "nosniff"},
        "body": json.dumps(corps, ensure_ascii=False, separators=(",", ":")),
    }


def corps_json(evenement: dict) -> dict:
    brut = evenement.get("body") or "{}"
    if evenement.get("isBase64Encoded"):
        import base64
        try:
            brut = base64.b64decode(brut).decode("utf-8")
        except (ValueError, UnicodeDecodeError):
            raise ErreurHttp(400, "json_invalide")
    if len(brut) > TAILLE_MAX_CORPS:
        raise ErreurHttp(413, "requete_trop_grande")
    try:
        d = json.loads(brut)
    except json.JSONDecodeError:
        raise ErreurHttp(400, "json_invalide")
    if not isinstance(d, dict):
        raise ErreurHttp(400, "json_invalide")
    return d


def jeton(evenement: dict) -> str | None:
    h = {k.lower(): v for k, v in (evenement.get("headers") or {}).items()}
    a = h.get("authorization", "")
    return a[7:] if a.startswith("Bearer ") else None


def chemin(evenement: dict) -> list[str]:
    p = evenement.get("path") or "/"
    # API Gateway (LocalStack) préfixe parfois par l'étape ; on ne garde que la partie applicative
    morceaux = [x for x in p.split("/") if x]
    if morceaux and morceaux[0] in ("prod", "_user_request_"):
        morceaux = morceaux[1:]
    return morceaux
