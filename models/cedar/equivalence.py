"""Preuve d'équivalence des règles d'accès (séance 10), par exhaustion.

But : ∀p,a,r. autorise_prod(p,a,r) ↔ autorise_ref(p,a,r) ↔ φ(p,a,r)

Pourquoi l'exhaustion est une PREUVE ici (et pas un test) :
  1. φ et les deux politiques sont des formules SANS QUANTIFICATEUR sur un
     nombre fini d'atomes : égalités d'entités (principal == resource.invite),
     appartenance (resource.membres.contains(principal)), attributs booléens
     (principal.admin) et égalités de chaînes avec des LITTÉRAUX.
  2. La valeur de vérité d'une telle formule ne dépend que de la valeur de ses
     atomes. Il suffit donc d'énumérer toutes les valuations des atomes (chaque
     chaîne prend l'un des littéraux qui apparaissent, ou « autre »).
  3. `verifier_fragment` CONTRÔLE (sur l'AST JSON produit par Cedar lui-même)
     que les politiques n'utilisent que ces atomes, ces attributs et ces
     littéraux. Si une politique sort du fragment, l'outil refuse de conclure.
On énumère même les combinaisons incohérentes (trésorier non membre...) :
l'équivalence obtenue est donc plus forte que nécessaire.

Base de confiance : le moteur Cedar de cedarpy (testé, non prouvé), l'AST
JSON de cedarpy, et ce script. L'outil de référence du cours (Cedar Analysis
CLI, solveur SMT) n'a pas pu être installé dans cet environnement : voir
docs/04-rapport.md.

Usage :  python models/cedar/equivalence.py [politique.cedar] [--attendre-echec]
"""
from __future__ import annotations

import itertools
import json
import os
import sys

import cedarpy

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(os.path.dirname(ICI))
SCHEMA = open(os.path.join(ICI, "akandray.cedarschema")).read()
REFERENCE = open(os.path.join(ICI, "reference.cedar")).read()
PRODUCTION = os.path.join(RACINE, "src", "akandray", "authz", "policies.cedar")

STATUTS = ["en_attente", "active", "terminee", "expiree", "autre"]
REPONSES = ["en_attente", "acceptee", "refusee", "autre"]

ACTIONS = {
    "Tontine": ["voir_tontine", "voir_journal", "declarer_cotisation", "modifier_parametres", "retirer_membre",
                "quitter_tontine"],
    "Invitation": ["repondre_invitation", "admettre_membre"],
    "Versement": ["confirmer_reception", "enregistrer_versement"],
    "Remboursement": ["enregistrer_remboursement"],
    "Plateforme": ["creer_tontine", "voir_flux", "voir_ordres"],
}

# Abstraction : chemins d'attributs et littéraux autorisés.
CHEMINS = {"resource.membres", "resource.statut", "resource.tresorier", "resource.invite", "resource.reponse", "resource.tontine",
           "resource.tontine.tresorier", "resource.tontine.statut", "resource.tontine.membres",
           "resource.beneficiaire", "principal.admin"}
LITTERAUX = set(STATUTS + REPONSES) - {"autre"}
NOEUDS = {"&&", "||", "!", "==", "!=", "contains", ".", "Value", "Var", "if-then-else"}


# ---------------------------------------------------------------------------
# φ : la spécification, transcrite de docs/01-specification.md § F10
# ---------------------------------------------------------------------------

def phi(a: str, v: dict) -> bool:
    if a in ("voir_tontine", "voir_journal"):
        return v["membre"]
    if a == "declarer_cotisation":
        return v["membre"] and v["statut"] == "active"
    if a in ("modifier_parametres", "retirer_membre", "quitter_tontine"):
        return False
    if a == "repondre_invitation":
        return v["invite"] and v["reponse"] == "en_attente" and v["statut"] == "en_attente"
    if a == "admettre_membre":
        return v["tresorier"] and v["reponse"] == "acceptee" and v["statut"] == "en_attente"
    if a == "confirmer_reception":
        return v["beneficiaire"]
    if a in ("enregistrer_versement", "enregistrer_remboursement", "voir_ordres"):
        return v["admin"]
    if a in ("creer_tontine", "voir_flux"):
        return True
    raise KeyError(a)


# ---------------------------------------------------------------------------
# Contrôle du fragment (sur l'AST de Cedar)
# ---------------------------------------------------------------------------

def _chemin(e) -> str | None:
    if isinstance(e, dict) and "." in e:
        base = _chemin(e["."]["left"])
        return f"{base}.{e['.']['attr']}" if base else None
    if isinstance(e, dict) and "Var" in e:
        return e["Var"]
    return None


def verifier_fragment(texte: str) -> list[str]:
    """Renvoie la liste des écarts au fragment (vide = la preuve par exhaustion est valide)."""
    ecarts = []
    est = json.loads(cedarpy.policies_to_json_str(texte))
    for pid, pol in est.get("staticPolicies", {}).items():
        if pol["principal"]["op"] != "All":
            ecarts.append(f"{pid}: portée de principal non triviale")
        if pol["resource"]["op"] != "All":
            ecarts.append(f"{pid}: portée de ressource non triviale")
        if pol["action"]["op"] not in ("All", "==", "in"):
            ecarts.append(f"{pid}: portée d'action inattendue")

        def visiter(e):
            if isinstance(e, dict):
                for k, sous in e.items():
                    if k not in NOEUDS and k not in ("left", "right", "arg", "attr", "if", "then", "else"):
                        ecarts.append(f"{pid}: construction hors fragment « {k} »")
                    if k == ".":
                        c = _chemin(e)
                        if c not in CHEMINS and c is not None and not any(x.startswith(c + ".") for x in CHEMINS):
                            ecarts.append(f"{pid}: attribut hors abstraction {c}")
                    if k == "Value":
                        if isinstance(sous, str) and sous not in LITTERAUX:
                            ecarts.append(f"{pid}: littéral hors abstraction {sous!r}")
                        if not isinstance(sous, (str, bool)):
                            ecarts.append(f"{pid}: valeur hors fragment {sous!r}")
                    visiter(sous)
            elif isinstance(e, list):
                for x in e:
                    visiter(x)
        for cond in pol.get("conditions", []):
            visiter(cond["body"])
    if est.get("templates"):
        ecarts.append("modèles de politiques non pris en charge")
    return ecarts


# ---------------------------------------------------------------------------
# Énumération des valuations et évaluation par le moteur Cedar
# ---------------------------------------------------------------------------

def valuations(type_ressource: str):
    if type_ressource == "Tontine":
        for membre, tresorier, admin, statut in itertools.product([0, 1], [0, 1], [0, 1], STATUTS):
            yield dict(membre=membre, tresorier=tresorier, admin=admin, statut=statut,
                       invite=0, beneficiaire=0, reponse="autre")
    elif type_ressource == "Invitation":
        for invite, tresorier, membre, admin, reponse, statut in itertools.product(
                [0, 1], [0, 1], [0, 1], [0, 1], REPONSES, STATUTS):
            yield dict(invite=invite, tresorier=tresorier, membre=membre, admin=admin, reponse=reponse,
                       statut=statut, beneficiaire=0)
    elif type_ressource in ("Versement", "Remboursement"):
        for beneficiaire, tresorier, membre, admin in itertools.product([0, 1], [0, 1], [0, 1], [0, 1]):
            yield dict(beneficiaire=beneficiaire if type_ressource == "Versement" else 0, tresorier=tresorier,
                       membre=membre, admin=admin, statut="active", invite=0, reponse="autre")
    else:
        for admin in (0, 1):
            yield dict(admin=admin, membre=0, tresorier=0, statut="autre", invite=0, beneficiaire=0, reponse="autre")


def entites(type_ressource: str, v: dict):
    P = {"type": "Utilisateur", "id": "p"}
    X = {"type": "Utilisateur", "id": "x"}
    T = {"type": "Tontine", "id": "t"}
    membres = [P, X] if v["membre"] else [X]
    es = [
        {"uid": P, "attrs": {"admin": bool(v["admin"])}, "parents": []},
        {"uid": X, "attrs": {"admin": False}, "parents": []},
        {"uid": T, "attrs": {"tresorier": P if v["tresorier"] else X, "membres": membres, "statut": v["statut"]},
         "parents": []},
        {"uid": {"type": "Plateforme", "id": "akandray"}, "attrs": {}, "parents": []},
    ]
    if type_ressource == "Tontine":
        r = T
    elif type_ressource == "Invitation":
        r = {"type": "Invitation", "id": "i"}
        es.append({"uid": r, "attrs": {"tontine": T, "invite": P if v["invite"] else X, "reponse": v["reponse"]},
                   "parents": []})
    elif type_ressource == "Versement":
        r = {"type": "Versement", "id": "v"}
        es.append({"uid": r, "attrs": {"tontine": T, "beneficiaire": P if v["beneficiaire"] else X}, "parents": []})
    elif type_ressource == "Remboursement":
        r = {"type": "Remboursement", "id": "rb"}
        es.append({"uid": r, "attrs": {"tontine": T}, "parents": []})
    else:
        r = {"type": "Plateforme", "id": "akandray"}
    return P, r, es


def decision(politiques: str, action: str, P, r, es) -> bool:
    req = {"principal": P, "action": {"type": "Action", "id": action}, "resource": r, "context": {}}
    res = cedarpy.is_authorized(req, politiques, es, schema=SCHEMA)
    if res.diagnostics.errors:
        raise RuntimeError(f"erreur d'évaluation Cedar : {res.diagnostics.errors}")
    return res.decision == cedarpy.Decision.Allow


def comparer(politiques: str) -> list[str]:
    """Contre-exemples (vides = équivalence prouvée)."""
    ecarts = []
    for typ, actions in ACTIONS.items():
        for v in valuations(typ):
            P, r, es = entites(typ, v)
            for a in actions:
                attendu = phi(a, v)
                ref = decision(REFERENCE, a, P, r, es)
                prod = decision(politiques, a, P, r, es)
                if not (attendu == ref == prod):
                    ecarts.append(f"{a} {v} : φ={attendu} référence={ref} production={prod}")
    return ecarts


def valider_schema(texte: str) -> list[str]:
    res = cedarpy.validate_policies(texte, SCHEMA)
    return [] if res.validation_passed else [str(e) for e in res.errors]


def main(argv):
    chemin = next((a for a in argv if not a.startswith("--")), PRODUCTION)
    attendre_echec = "--attendre-echec" in argv
    texte = open(chemin).read()
    problemes = valider_schema(REFERENCE) + valider_schema(texte)
    problemes += verifier_fragment(REFERENCE) + verifier_fragment(texte)
    if problemes:
        print("HORS FRAGMENT / SCHÉMA — pas de conclusion possible :")
        print("\n".join("  " + p for p in problemes))
        return 2
    ecarts = comparer(texte)
    n = sum(len(list(valuations(t))) * len(a) for t, a in ACTIONS.items())
    if ecarts:
        print(f"NON ÉQUIVALENT : {len(ecarts)} contre-exemple(s) sur {n} requêtes abstraites. Premiers :")
        print("\n".join("  " + e for e in ecarts[:5]))
        return 0 if attendre_echec else 1
    print(f"ÉQUIVALENT : φ ≡ référence ≡ {os.path.relpath(chemin, RACINE)} sur les {n} requêtes abstraites "
          f"(toutes les valuations des atomes).")
    return 1 if attendre_echec else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
