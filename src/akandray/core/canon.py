"""Sérialisation JSON canonique : la même donnée donne toujours les mêmes octets.

C'est ce texte exact qui est haché dans la chaîne d'empreintes (F13) : n'importe
quel membre peut donc recalculer l'empreinte avec un outil standard.
Seuls les types JSON sans ambiguïté sont admis (pas de flottants).
"""
from __future__ import annotations

import json

PROFONDEUR_MAX = 64   # domaine : les événements d'Akandray ont 3 niveaux au plus


def _verifier(x, chemin="$", profondeur=0):
    # Sans borne, une imbrication très profonde levait RecursionError, exception non
    # déclarée (trouvé en séance 2). Le domaine est maintenant borné, et l'erreur déclarée.
    if profondeur > PROFONDEUR_MAX:
        raise TypeError(f"imbrication de plus de {PROFONDEUR_MAX} niveaux en {chemin}")
    if isinstance(x, bool) or x is None or isinstance(x, str):
        return
    if isinstance(x, int):
        return
    if isinstance(x, list):
        for i, y in enumerate(x):
            _verifier(y, f"{chemin}[{i}]", profondeur + 1)
        return
    if isinstance(x, dict):
        for k, v in x.items():
            if not isinstance(k, str):
                raise TypeError(f"clé non textuelle en {chemin}")
            _verifier(v, f"{chemin}.{k}", profondeur + 1)
        return
    raise TypeError(f"type non canonique {type(x).__name__} en {chemin}")


def canonique(obj) -> str:
    _verifier(obj)
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False)
