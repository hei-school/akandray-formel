"""Bout en bout sur LocalStack (séances 7, 9, 10, 11). Nécessite `make deployer`.

Scénario : 6 utilisateurs, une tontine de 5, 5 mois simulés (horloge des Lambdas
planifiées avancée par l'événement d'invocation), avec :
  * un membre en retard qui régularise ;
  * un membre malhonnête qui déclare la référence d'un autre (séance 11) ;
  * une Lambda tuée juste après l'écriture d'un crédit (séance 9) ;
  * un non-membre qui sonde les tontines (non-interférence, séance 5) ;
  * un élargissement de droit tenté par l'API (modification des paramètres) ;
puis vérification des formules sur la trace réelle (scripts/verifier_traces.py).
"""
import json
import os
import sys
import time
import uuid
from datetime import date, timedelta

import pytest
import requests

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RACINE, "src"))
sys.path.insert(0, os.path.join(RACINE, "scripts"))
DEP = os.path.join(RACINE, ".local", "deploiement.json")
pytestmark = pytest.mark.skipif(not os.path.exists(DEP), reason="déploiement LocalStack absent")

os.environ.update(AWS_ACCESS_KEY_ID="test", AWS_SECRET_ACCESS_KEY="test", AWS_DEFAULT_REGION="us-east-1",
                  AWS_CONFIG_FILE="/dev/null", AWS_SHARED_CREDENTIALS_FILE="/dev/null")
import boto3  # noqa: E402

from akandray.core import calendrier  # noqa: E402

LS = "http://localhost:4566"
SIM = "http://localhost:58080"
JOUR = 86400


@pytest.fixture(scope="module")
def env():
    d = json.load(open(DEP))
    requests.post(SIM + "/_sim/reinitialiser")
    return d


def api(env, methode, chemin, jeton=None, **corps):
    h = {"Authorization": f"Bearer {jeton}"} if jeton else {}
    r = requests.request(methode, env["api"] + chemin, json=corps or None, headers=h, timeout=60)
    return r.status_code, (r.json() if r.content else {})


def invoquer(nom, **evt):
    lam = boto3.client("lambda", endpoint_url=LS)
    r = lam.invoke(FunctionName=f"akandray-{nom}", Payload=json.dumps(evt).encode())
    return json.loads(r["Payload"].read() or b"null"), r.get("FunctionError")


def payer(tel, montant, quand=None):
    corps = {"payer_msisdn": tel, "amount": montant, "status": "SUCCEEDED"}
    if quand:
        corps["transaction_date"] = quand
    return requests.post(SIM + "/_sim/orange/paiement", json=corps).json()["reference"]


def iso(t):
    from datetime import datetime
    return datetime.fromtimestamp(t, calendrier.TZ_MADAGASCAR).isoformat()


def test_scenario_complet(env):
    suffixe = uuid.uuid4().hex[:6]
    gens = []
    for i in range(7):
        tel = f"+26132{int(suffixe, 16) % 10000:04d}{i:03d}"
        email = f"p{i}.{suffixe}@exemple.mg"
        s, r = api(env, "POST", "/inscription", nom=f"Personne {i}", email=email, telephone=tel,
                   mot_de_passe="mot-de-passe-long", langue="fr" if i % 2 else "mg")
        assert s == 201, r
        s, r = api(env, "POST", "/connexion", identifiant=email, mot_de_passe="mot-de-passe-long")
        assert s == 200
        gens.append({"id": r["user_id"], "jeton": r["jeton"], "tel": tel, "email": email})
    tres, membres, intrus = gens[0], gens[:5], gens[6]

    # --- Connexion : même réponse que l'identifiant existe ou non
    assert api(env, "POST", "/connexion", identifiant="inconnu@exemple.mg", mot_de_passe="x" * 12) == \
        api(env, "POST", "/connexion", identifiant=tres["email"], mot_de_passe="mauvais-mdp")

    # --- Création (première échéance dans 30 jours : il faut laisser Δ = 14 jours, bug B3) et invitations
    premiere = date.today() + timedelta(days=30)
    s, r = api(env, "POST", "/tontines", tres["jeton"], nom=f"Tontine {suffixe}", montant_min=10000,
               premiere_echeance=premiere.isoformat(), nb_membres=5,
               invites=[g["email"] for g in gens[1:5]] + [gens[5]["tel"]])
    assert s == 201, r
    tid = r["id"]

    for g in gens[1:6]:
        s, moi = api(env, "GET", "/moi", g["jeton"])
        inv = next(i for i in moi["invitations"] if i["tontine"] == f"Tontine {suffixe}")
        g["inv"] = inv["invitation_id"]
        assert api(env, "POST", f"/invitations/{g['inv']}/reponse", g["jeton"], accepte=True)[0] == 200
    # Un membre ordinaire ne peut pas admettre ; le président si.
    assert api(env, "POST", f"/invitations/{gens[2]['inv']}/admission", gens[1]["jeton"])[0] == 404
    for g in gens[1:5]:
        assert api(env, "POST", f"/invitations/{g['inv']}/admission", tres["jeton"])[0] == 200
    # Complet : le 6e invité ne peut plus entrer
    assert api(env, "POST", f"/invitations/{gens[5]['inv']}/admission", tres["jeton"])[0] in (404, 409)
    s, vue = api(env, "GET", f"/tontines/{tid}", tres["jeton"])
    assert vue["statut"] == "active" and len(vue["membres"]) == 5

    # --- Paramètres définitifs (F14) : même le président ne peut rien modifier
    assert api(env, "PATCH", f"/tontines/{tid}", tres["jeton"], montant_min=1)[0] == 404

    # --- Non-interférence des erreurs (F11) : non-membre vs tontine inexistante => réponses identiques
    a = api(env, "GET", f"/tontines/{tid}", intrus["jeton"])
    b = api(env, "GET", f"/tontines/{uuid.uuid4()}", intrus["jeton"])
    assert a == b == (404, {"erreur": "introuvable"})
    assert api(env, "GET", f"/tontines/{tid}/journal", intrus["jeton"]) == b
    s, flux = api(env, "GET", "/flux", intrus["jeton"])
    texte = json.dumps(flux, ensure_ascii=False)
    assert f"Tontine {suffixe}" not in texte and not any(g["id"] in texte for g in membres)

    # --- Ordre des tours : tiré une fois juste après le démarrage, connu de tous, puis définitif (F8)
    _, err = invoquer("versement", maintenant=int(time.time()) + 120)
    assert not err
    s, vue = api(env, "GET", f"/tontines/{tid}", membres[4]["jeton"])
    ordre = [t["beneficiaire_id"] for t in vue["tirages"]]
    assert sorted(ordre) == sorted(g["id"] for g in membres) and vue["versements"] == []

    lim = calendrier.instants_limites(premiere, 5)
    ref_victime = payer(membres[2]["tel"], 10000, iso(lim[0] - JOUR))

    # --- Mois 1 : tout le monde paie sauf gens[3] (retard)
    refs = {}
    for g in membres:
        if g is membres[3]:
            continue
        ref = ref_victime if g is membres[2] else payer(g["tel"], 10000, iso(lim[0] - JOUR))
        refs[g["id"]] = ref
        assert api(env, "POST", f"/tontines/{tid}/cotisations", g["jeton"], reference=ref)[0] == 202
    # --- Attaque de la séance 11 : gens[1] déclare APRÈS elle la référence payée par gens[2].
    # (S'il déclarait avant elle, il serait crédité : F7 est faible, docs/03-menaces.md.)
    assert api(env, "POST", f"/tontines/{tid}/cotisations", membres[1]["jeton"], reference=ref_victime)[0] == 202
    # Premier passage, à l'heure réelle (au plus une heure après la déclaration en production) :
    # les références sont enregistrées dans Vola, qui ne confirme rien tout de suite
    _, err = invoquer("sync_vola")
    assert not err
    # Une Lambda de synchronisation est tuée juste après avoir écrit un crédit
    _, err = invoquer("sync_vola", maintenant=lim[0] - 3600, panne="apres_commit")
    assert err  # la Lambda est morte
    out, err = invoquer("sync_vola", maintenant=lim[0] - 1800)
    assert not err, out
    s, vue = api(env, "GET", f"/tontines/{tid}", membres[1]["jeton"])
    mien = {p["reference"]: p for p in vue["mes_paiements"]}
    assert mien[ref_victime]["statut"] == "rejete" and mien[ref_victime]["motif"] == "deja_creditee"
    assert len(vue["cotisations"]) == 4 and vue["cagnotte_en_cours"] == 40000

    # --- Échéance du mois 1 puis J+1 : tirage, ordre, frais, retard
    invoquer("versement", maintenant=lim[0] + 60)
    invoquer("versement", maintenant=lim[0] + JOUR + 60)
    s, vue = api(env, "GET", f"/tontines/{tid}", membres[3]["jeton"])
    assert vue["versements"][0]["brut"] == 40000 and vue["versements"][0]["frais"] == 2000
    assert vue["mes_retards"] == [{"tour": 1, "manque": 10000}]

    # --- Administration : enregistrer l'envoi ; le bénéficiaire confirme
    s, adm = api(env, "POST", "/connexion", identifiant=env["admin"]["identifiant"],
                 mot_de_passe=env["admin"]["mot_de_passe"])
    jadm = adm["jeton"]
    assert api(env, "GET", f"/tontines/{tid}", jadm)[0] == 404      # l'admin ne voit pas en clair
    assert api(env, "GET", "/admin/ordres", tres["jeton"])[0] == 403
    s, ordres = api(env, "GET", "/admin/ordres", jadm)
    o = next(o for o in ordres["ordres"] if o["tontine_id"] == tid)
    assert o["montant"] == 38000
    assert api(env, "POST", f"/admin/versements/{tid}/1", jadm, reference_orange="MPVERS" + suffixe.upper())[0] == 200
    benef = next(g for g in membres if g["id"] == vue["tirages"][0]["beneficiaire_id"])
    autre = next(g for g in membres if g is not benef)
    assert api(env, "POST", f"/tontines/{tid}/versements/1/confirmation", autre["jeton"])[0] == 404
    assert api(env, "POST", f"/tontines/{tid}/versements/1/confirmation", benef["jeton"])[0] == 200

    # --- Mois 2..5 : gens[3] régularise au mois 2 (20 000), les autres paient 10 000
    for k in range(2, 6):
        for g in membres:
            montant = 20000 if (k == 2 and g is membres[3]) else 10000
            ref = payer(g["tel"], montant, iso(lim[k - 1] - JOUR))
            assert api(env, "POST", f"/tontines/{tid}/cotisations", g["jeton"], reference=ref)[0] == 202
        invoquer("sync_vola")                                  # enregistre dans Vola
        invoquer("sync_vola", maintenant=lim[k - 1] - 3600)    # lit la confirmation
        invoquer("versement", maintenant=lim[k - 1] + 60)
        invoquer("versement", maintenant=lim[k - 1] + JOUR + 60)
    s, vue = api(env, "GET", f"/tontines/{tid}", membres[3]["jeton"])
    assert vue["statut"] == "terminee"
    assert vue["mes_retards"] == [{"tour": 1, "manque": 10000}]        # pas de nouveau retard après régularisation
    assert sorted(t["beneficiaire_id"] for t in vue["tirages"]) == sorted(g["id"] for g in membres)   # F1
    assert [t["beneficiaire_id"] for t in vue["tirages"]] == ordre                                    # F8
    assert [v["beneficiaire"] for v in vue["versements"]] == [t["beneficiaire"] for t in vue["tirages"]]
    assert [v["brut"] for v in vue["versements"]] == [40000, 60000, 50000, 50000, 50000]
    assert all(v["frais"] == v["brut"] * 5 // 100 for v in vue["versements"])                        # F3

    # --- Notifications : SMS envoyés par SNS (LocalStack), un seul « confirmé » par paiement
    out, _ = invoquer("notifications")
    sms = requests.get(LS + "/_aws/sns/sms-messages").json()["sms_messages"]
    textes = [m["Message"] for msgs in sms.values() for m in msgs]
    assert any("régulariser" in x or "manonitra" in x for x in textes)

    # --- Ancrage S3 (Object Lock) et vérification de la chaîne comme le ferait un membre
    invoquer("ancrage")
    s, vue = api(env, "GET", f"/tontines/{tid}", membres[0]["jeton"])
    assert vue["chaine"]["ancre"]["empreinte"] == vue["chaine"]["tete"]
    s, j = api(env, "GET", f"/tontines/{tid}/journal", membres[0]["jeton"])
    from akandray.core.chaine import Maillon, premier_maillon_invalide
    assert premier_maillon_invalide([Maillon(**m) for m in j["maillons"]]) is None
    s3 = boto3.client("s3", endpoint_url=LS)
    cle = f"ancres/tontine:{tid}/{vue['chaine']['seq']:08d}.json"
    with pytest.raises(Exception):   # COMPLIANCE : l'ancre ne peut pas être effacée
        s3.delete_object(Bucket="akandray-ancres", Key=cle,
                         VersionId=s3.head_object(Bucket="akandray-ancres", Key=cle)["VersionId"])

    # --- Vérification des formules sur la trace réelle
    import verifier_traces as V
    rows = V.charger("postgresql://akandray_lecture:akandray_lecture_local@localhost:55432/akandray")
    rows = [r for r in rows if r[0] == f"tontine:{tid}"]          # la trace de CE scénario
    refs = {json.loads(r[3])["reference"] for r in rows if r[2] == "declaration"}
    appels = [a for a in requests.get(SIM + "/_sim/appels").json()["appels"] if a["reference"] in refs]
    assert len(rows) > 50 and appels
    assert V.verifier(rows, appels) == []
