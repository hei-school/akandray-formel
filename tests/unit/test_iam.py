"""Politiques IAM : CONTRÔLE STATIQUE, pas une preuve.

Le cours demande une preuve par IAM Access Analyzer, qui raisonne sur toutes
les requêtes possibles avec un solveur (Zelkova). Il exige un vrai compte AWS,
exclu ici (« sans identifiants AWS »). Ce test vérifie, sur les fichiers
déployés, les propriétés suivantes, écrites en logique dans
docs/01-specification.md § F20 :
  F20a ∀ rôle ρ. invoque(ρ, authz) ↔ ρ = api
  F20b ∀ rôle ρ. lit(ρ, jwt-prive) ↔ ρ = connexion
  F20c aucune action ni ressource « * » hors exceptions listées
  F20d aucun rôle ne peut supprimer une ancre ni contourner Object Lock
Limite : le contrôle est syntaxique (motifs simples) ; Access Analyzer
traiterait aussi les jokers, les conditions et les politiques de compte.
"""
import fnmatch
import glob
import json
import os

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
IAM = os.path.join(RACINE, "infra", "iam")
ROLES = {os.path.basename(f)[5:-5]: json.load(open(f)) for f in glob.glob(os.path.join(IAM, "role-*.json"))}
AUTHZ = "arn:aws:lambda:us-east-1:000000000000:function:akandray-authz"
JWT_PRIVE = "arn:aws:secretsmanager:us-east-1:000000000000:secret:akandray/jwt-prive-AbCdEf"


def autorise(pol, action, ressource):
    for s in pol["Statement"]:
        acts = s["Action"] if isinstance(s["Action"], list) else [s["Action"]]
        res = s["Resource"] if isinstance(s["Resource"], list) else [s["Resource"]]
        if s["Effect"] == "Allow" and any(fnmatch.fnmatch(action, a) for a in acts) \
                and any(fnmatch.fnmatch(ressource, r) for r in res):
            return True
    return False


def test_sept_roles():
    assert set(ROLES) == {"api", "authz", "connexion", "sync_vola", "versement", "notifications", "ancrage"}


def test_F20a_seule_l_api_invoque_authz():
    assert {r for r, p in ROLES.items() if autorise(p, "lambda:InvokeFunction", AUTHZ)} == {"api"}
    ressource = json.load(open(os.path.join(IAM, "ressource-authz.json")))
    principaux = {s["Principal"]["AWS"] for s in ressource["Statement"] if s["Effect"] == "Allow"}
    assert principaux == {"arn:aws:iam::000000000000:role/akandray-role-api"}


def test_F20b_seule_connexion_signe_les_jetons():
    assert {r for r, p in ROLES.items() if autorise(p, "secretsmanager:GetSecretValue", JWT_PRIVE)} == {"connexion"}


def test_F20c_pas_de_joker_global():
    for r, p in ROLES.items():
        for s in p["Statement"]:
            acts = s["Action"] if isinstance(s["Action"], list) else [s["Action"]]
            assert "*" not in acts and not any(a.endswith(":*") for a in acts), r
            res = s["Resource"] if isinstance(s["Resource"], list) else [s["Resource"]]
            if "*" in res:
                assert acts == ["sns:Publish"] and "Condition" in s, f"{r}: ressource * non justifiée"


def test_F20d_ancres_ineffacables():
    for r, p in ROLES.items():
        for a in ("s3:DeleteObject", "s3:DeleteObjectVersion", "s3:BypassGovernanceRetention",
                  "s3:PutBucketObjectLockConfiguration"):
            assert not autorise(p, a, "arn:aws:s3:::akandray-ancres/ancres/x"), (r, a)
    assert {r for r, p in ROLES.items() if autorise(p, "s3:PutObject", "arn:aws:s3:::akandray-ancres/ancres/x")} \
        == {"ancrage"}
