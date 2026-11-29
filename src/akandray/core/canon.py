"""Sérialisation JSON canonique : la même donnée donne toujours les mêmes octets.

C'est ce texte exact qui est haché dans la chaîne d'empreintes (F13) : n'importe
quel membre peut donc recalculer l'empreinte avec un outil standard.
Seuls les types JSON sans ambiguïté sont admis (pas de flottants).
"""
from __future__ import annotations

import json


def _verifier(x, chemin="$"):
    if isinstance(x, bool) or x is None or isinstance(x, str):
        return
    if isinstance(x, int):
        return
    if isinstance(x, list):
        for i, y in enumerate(x):
            _verifier(y, f"{chemin}[{i}]")
        return
    if isinstance(x, dict):
        for k, v in x.items():
            if not isinstance(k, str):
                raise TypeError(f"clé non textuelle en {chemin}")
            _verifier(v, f"{chemin}.{k}")
        return
    raise TypeError(f"type non canonique {type(x).__name__} en {chemin}")


def canonique(obj) -> str:
    _verifier(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
