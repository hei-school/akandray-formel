"""Déploie Akandray sur LocalStack (sans compte LocalStack, sans identifiants AWS).

Garde-fous :
  * l'URL est FORCÉE sur LocalStack (http://localhost:4566) et les identifiants
    sont les valeurs factices « test » ; ~/.aws est ignoré (AWS_CONFIG_FILE et
    AWS_SHARED_CREDENTIALS_FILE pointent vers /dev/null) : aucun appel ne peut
    partir vers un vrai compte AWS ;
  * les secrets sont générés localement et ne quittent pas la machine.

Usage : python infra/deploy.py      (idempotent : supprime et recrée les Lambdas)
"""
from __future__ import annotations

import io
import json
import os
import secrets
import shutil
import subprocess
import sys
import time
import uuid
import zipfile

os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1",
                  AWS_CONFIG_FILE="/dev/null", AWS_SHARED_CREDENTIALS_FILE="/dev/null")
os.environ.pop("AWS_PROFILE", None)
os.environ.pop("AWS_SESSION_TOKEN", None)

import boto3  # noqa: E402
from cryptography.hazmat.primitives import serialization  # noqa: E402
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey  # noqa: E402

ENDPOINT = "http://localhost:4566"
assert ENDPOINT.startswith("http://localhost"), "déploiement réservé à LocalStack"
RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONSTRUCTION = os.path.join(RACINE, ".construction")
LOCAL = os.path.join(RACINE, ".local")
REGION = "us-east-1"
COMPTE = "000000000000"
DRAND_GENESE, DRAND_PERIODE = 1692803367, 3
DEPENDANCES = [l.strip() for l in open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "requirements-lambda.txt")) if l.strip()]

LAMBDAS = {
    # nom : (module, rôle, mémoire, délai, variables supplémentaires)
    "connexion": ("connexion", 512, 15, {"SECRET_JWT_PRIVE": "akandray/jwt-prive"}),
    "authz": ("authz", 512, 15, {"SECRET_JWT_PUBLIC": "akandray/jwt-public"}),
    "api": ("api", 512, 30, {"AUTHZ_FONCTION": "akandray-authz", "SECRET_PSEUDONYMES": "akandray/pseudonymes",
                             "BUCKET_ANCRES": "akandray-ancres"}),
    "sync_vola": ("sync_vola", 512, 300, {"SECRET_VOLA": "akandray/vola"}),
    "versement": ("versement", 512, 300, {"DRAND_URL": "http://fake-services:8080/drand",
                                          "DRAND_GENESE": str(DRAND_GENESE), "DRAND_PERIODE": str(DRAND_PERIODE)}),
    "notifications": ("notifications", 256, 120, {"EMAIL_EXPEDITEUR": "notifications@akandray.local"}),
    "ancrage": ("ancrage", 256, 120, {"BUCKET_ANCRES": "akandray-ancres"}),
}
PLANIFICATION = {"sync_vola": "rate(1 hour)", "versement": "rate(5 minutes)", "notifications": "rate(5 minutes)",
                 "ancrage": "rate(5 minutes)"}


# Limites réglables (dates, nombre de membres) : fixées par l'environnement de celui qui déploie.
# Lues (et validées) par le même code que les Lambdas, avant de toucher à quoi que ce soit.
sys.path.insert(0, os.path.join(RACINE, "src"))
from akandray.core.tontine import REGLAGES  # noqa: E402

LIMITES = {nom: str(v) for nom, v in REGLAGES.items()}


def c(service):
    return boto3.client(service, endpoint_url=ENDPOINT, region_name=REGION)


def etape(msg):
    print(f"• {msg}", flush=True)


# ---------------------------------------------------------------------------
# Paquet des Lambdas (roues manylinux aarch64 pour Python 3.12, sans Docker)
# ---------------------------------------------------------------------------

def construire_paquet() -> bytes:
    deps = os.path.join(CONSTRUCTION, "deps")
    marqueur = os.path.join(deps, ".ok-" + "-".join(DEPENDANCES).replace("/", "_"))
    if not os.path.exists(marqueur):
        shutil.rmtree(deps, ignore_errors=True)
        etape("téléchargement des dépendances (manylinux aarch64, Python 3.12 / Amazon Linux 2023)")
        subprocess.run([sys.executable, "-m", "pip", "install", "-q", "--target", deps, "--platform",
                        "manylinux2014_aarch64", "--platform", "manylinux_2_28_aarch64", "--python-version", "3.12", "--implementation", "cp",
                        "--only-binary=:all:", *DEPENDANCES], check=True)
        open(marqueur, "w").close()
    tampon = io.BytesIO()
    with zipfile.ZipFile(tampon, "w", zipfile.ZIP_DEFLATED) as z:
        for base, racine_zip in ((deps, ""), (os.path.join(RACINE, "src"), "")):
            for d, _, fichiers in os.walk(base):
                if "__pycache__" in d:
                    continue
                for f in fichiers:
                    if f.startswith(".ok-") or f.endswith(".pyc"):
                        continue
                    chemin = os.path.join(d, f)
                    z.write(chemin, os.path.join(racine_zip, os.path.relpath(chemin, base)))
    return tampon.getvalue()


# ---------------------------------------------------------------------------

def secrets_locaux() -> dict:
    os.makedirs(LOCAL, exist_ok=True)
    f = os.path.join(LOCAL, "secrets.json")
    if os.path.exists(f):
        return json.load(open(f))
    k = Ed25519PrivateKey.generate()
    s = {
        "jwt_prive": k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8,
                                     serialization.NoEncryption()).decode(),
        "jwt_public": k.public_key().public_bytes(serialization.Encoding.PEM,
                                                  serialization.PublicFormat.SubjectPublicKeyInfo).decode(),
        "pseudonymes": secrets.token_hex(32),
        "admin_mdp": secrets.token_urlsafe(12),
    }
    json.dump(s, open(f, "w"), indent=2)
    os.chmod(f, 0o600)
    return s


def deployer_secrets(s):
    sm = c("secretsmanager")
    valeurs = {
        "akandray/base": {"dsn": "postgresql://akandray_app:akandray_app_local@pgbouncer:6432/akandray"},
        "akandray/vola": {"url": "http://fake-services:8080/vola", "cle": "cle-vola-locale"},
        "akandray/jwt-prive": {"pem": s["jwt_prive"]},
        "akandray/jwt-public": {"pem": s["jwt_public"]},
        "akandray/pseudonymes": {"cle": s["pseudonymes"]},
    }
    for nom, v in valeurs.items():
        try:
            sm.create_secret(Name=nom, SecretString=json.dumps(v))
        except sm.exceptions.ResourceExistsException:
            sm.put_secret_value(SecretId=nom, SecretString=json.dumps(v))


def deployer_roles():
    iam = c("iam")
    confiance = open(os.path.join(RACINE, "infra", "iam", "confiance-lambda.json")).read()
    arns = {}
    for nom in LAMBDAS:
        role = f"akandray-role-{nom}"
        try:
            arns[nom] = iam.create_role(RoleName=role, AssumeRolePolicyDocument=confiance)["Role"]["Arn"]
        except iam.exceptions.EntityAlreadyExistsException:
            arns[nom] = iam.get_role(RoleName=role)["Role"]["Arn"]
        iam.put_role_policy(RoleName=role, PolicyName="akandray",
                            PolicyDocument=open(os.path.join(RACINE, "infra", "iam", f"role-{nom}.json")).read())
    return arns


def deployer_s3():
    s3 = c("s3")
    try:
        s3.create_bucket(Bucket="akandray-ancres", ObjectLockEnabledForBucket=True)
    except (s3.exceptions.BucketAlreadyOwnedByYou, s3.exceptions.BucketAlreadyExists):
        pass
    try:
        s3.create_bucket(Bucket="akandray-web")
    except (s3.exceptions.BucketAlreadyOwnedByYou, s3.exceptions.BucketAlreadyExists):
        pass


def deployer_lambdas(paquet: bytes, roles):
    lam = c("lambda")
    for nom, (module, memoire, delai, env) in LAMBDAS.items():
        fn = f"akandray-{nom}"
        try:
            lam.delete_function(FunctionName=fn)
        except lam.exceptions.ResourceNotFoundException:
            pass
        variables = {"SECRET_BASE": "akandray/base", "HORLOGE_SIMULEE": "1", "PYTHONPATH": "/var/task", **LIMITES, **env}
        lam.create_function(FunctionName=fn, Runtime="python3.12", Role=roles[nom],
                            Handler=f"akandray.lambdas.{module}.handler", Code={"ZipFile": paquet},
                            MemorySize=memoire, Timeout=delai, Architectures=["arm64"],
                            Environment={"Variables": variables})
    for nom in LAMBDAS:
        lam.get_waiter("function_active_v2").wait(FunctionName=f"akandray-{nom}")
    lam.add_permission(FunctionName="akandray-authz", StatementId="SeuleLApiInvoqueAuthz",
                       Action="lambda:InvokeFunction", Principal=roles["api"])


def deployer_api() -> str:
    gw = c("apigateway")
    lam = c("lambda")
    for a in gw.get_rest_apis()["items"]:
        if a["name"] == "akandray":
            gw.delete_rest_api(restApiId=a["id"])
    api = gw.create_rest_api(name="akandray")["id"]
    racine = next(r["id"] for r in gw.get_resources(restApiId=api)["items"] if r["path"] == "/")

    def brancher(ressource, fonction):
        gw.put_method(restApiId=api, resourceId=ressource, httpMethod="ANY", authorizationType="NONE")
        arn = f"arn:aws:lambda:{REGION}:{COMPTE}:function:{fonction}"
        gw.put_integration(restApiId=api, resourceId=ressource, httpMethod="ANY", type="AWS_PROXY",
                           integrationHttpMethod="POST",
                           uri=f"arn:aws:apigateway:{REGION}:lambda:path/2015-03-31/functions/{arn}/invocations")

    for chemin in ("inscription", "connexion"):
        r = gw.create_resource(restApiId=api, parentId=racine, pathPart=chemin)["id"]
        brancher(r, "akandray-connexion")
    proxy = gw.create_resource(restApiId=api, parentId=racine, pathPart="{proxy+}")["id"]
    brancher(proxy, "akandray-api")
    gw.create_deployment(restApiId=api, stageName="prod")
    for fn in ("akandray-connexion", "akandray-api"):
        try:
            lam.add_permission(FunctionName=fn, StatementId="apigateway", Action="lambda:InvokeFunction",
                               Principal="apigateway.amazonaws.com")
        except lam.exceptions.ResourceConflictException:
            pass
    return api


def deployer_planification():
    ev = c("events")
    lam = c("lambda")
    for nom, expr in PLANIFICATION.items():
        regle = f"akandray-{nom}"
        arn = ev.put_rule(Name=regle, ScheduleExpression=expr, State="ENABLED")["RuleArn"]
        ev.put_targets(Rule=regle, Targets=[{"Id": "1", "Arn": f"arn:aws:lambda:{REGION}:{COMPTE}:function:akandray-{nom}"}])
        lam.add_permission(FunctionName=f"akandray-{nom}", StatementId="eventbridge", Action="lambda:InvokeFunction",
                           Principal="events.amazonaws.com", SourceArn=arn)


def deployer_web(api_id: str):
    s3 = c("s3")
    # Revalidation à chaque visite (304 si inchangé) : sinon un navigateur garderait les anciennes limites.
    frais = "no-cache"
    base = f"{ENDPOINT}/restapis/{api_id}/prod/_user_request_"
    s3.put_object(Bucket="akandray-web", Key="config.js", Body=(
        f"window.AKANDRAY_API = {json.dumps(base)};\n"
        f"window.AKANDRAY_LIMITES = {json.dumps({'min_jours': REGLAGES['PREMIERE_ECHEANCE_MIN_JOURS'], 'min_membres': REGLAGES['NB_MEMBRES_MIN'], 'max_membres': REGLAGES['NB_MEMBRES_MAX']})};"
        ).encode(),
                  ContentType="application/javascript", CacheControl=frais)
    types = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
             ".css": "text/css; charset=utf-8", ".json": "application/json", ".svg": "image/svg+xml"}
    for f in os.listdir(os.path.join(RACINE, "web")):
        s3.put_object(Bucket="akandray-web", Key=f, Body=open(os.path.join(RACINE, "web", f), "rb").read(),
                      ContentType=types.get(os.path.splitext(f)[1], "application/octet-stream"), CacheControl=frais)
    c("ses").verify_email_identity(EmailAddress="notifications@akandray.local")
    return base


def creer_admin(s):
    """Administrateur initial : créé directement en base (hors API : il n'existe pas de route pour cela)."""
    import psycopg
    from akandray.lambdas.connexion import hacher
    from akandray.core.canon import canonique
    dsn = "postgresql://akandray_app:akandray_app_local@localhost:56432/akandray"
    with psycopg.connect(dsn, prepare_threshold=None) as conn, conn.transaction():
        if conn.execute("SELECT 1 FROM personne WHERE email = 'admin@akandray.local'").fetchone():
            return
        uid = str(uuid.uuid4())
        conn.execute("INSERT INTO personne (user_id, nom, email, telephone, mdp_hash, langue) VALUES "
                     "(%s, 'Administrateur Akandray', 'admin@akandray.local', '+261320000009', %s, 'fr')",
                     (uid, hacher(s["admin_mdp"])))
        for t in ("inscription", "admin_nomme"):
            conn.execute("INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) "
                         "VALUES ('global', 0, %s, %s, '', '')", (t, canonique({"user_id": uid, "at": int(time.time())})))


def main():
    s = secrets_locaux()
    etape("secrets");          deployer_secrets(s)
    etape("rôles IAM");        roles = deployer_roles()
    etape("buckets S3");       deployer_s3()
    etape("paquet Lambda");    paquet = construire_paquet()
    etape(f"Lambdas ({len(paquet) // 1024} Kio)"); deployer_lambdas(paquet, roles)
    etape("API Gateway");      api = deployer_api()
    etape("EventBridge");      deployer_planification()
    etape("application web");  base = deployer_web(api)
    etape("administrateur");   creer_admin(s)
    sortie = {"api": base, "web": f"{ENDPOINT}/akandray-web/index.html", "api_id": api,
              "admin": {"identifiant": "admin@akandray.local", "mot_de_passe": s["admin_mdp"]}}
    json.dump(sortie, open(os.path.join(LOCAL, "deploiement.json"), "w"), indent=2)
    print(json.dumps({k: v for k, v in sortie.items() if k != "admin"}, indent=2))
    print("Identifiants administrateur : .local/deploiement.json")


if __name__ == "__main__":
    main()
