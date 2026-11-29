"""Objectif de service F17 (séance 9) : |{q : latence(q) ≤ 300 ms}| ≥ 0,99·|Q|, mesuré sous charge.

Sur LocalStack, chaque requête traverse API Gateway émulée, deux Lambdas dans des
conteneurs Docker et PgBouncer : la mesure vérifie la FORMULE sur un journal
fini, elle ne prédit pas la latence en production.
Usage : python scripts/latence.py [requêtes] [parallélisme]
"""
import json
import os
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import requests

RACINE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
dep = json.load(open(os.path.join(RACINE, ".local", "deploiement.json")))
N = int(sys.argv[1]) if len(sys.argv) > 1 else 100
P = int(sys.argv[2]) if len(sys.argv) > 2 else 1
jeton = requests.post(dep["api"] + "/connexion", json={"identifiant": dep["admin"]["identifiant"],
                                                     "mot_de_passe": dep["admin"]["mot_de_passe"]}).json()["jeton"]


def une(_):
    t = time.perf_counter()
    r = requests.get(dep["api"] + "/flux", headers={"Authorization": f"Bearer {jeton}"}, timeout=30)
    return (time.perf_counter() - t) * 1000, r.status_code


for _ in range(5):
    une(0)   # préchauffage des conteneurs Lambda
with ThreadPoolExecutor(P) as ex:
    mesures = list(ex.map(une, range(N)))
lat = sorted(m for m, _ in mesures)
ok = sum(1 for m in lat if m <= 300)
p = lambda q: lat[min(len(lat) - 1, int(q * len(lat)))]  # noqa: E731
print(f"{N} requêtes, {P} en parallèle : p50 {p(.5):.0f} ms, p99 {p(.99):.0f} ms, "
      f"{ok}/{N} ≤ 300 ms, erreurs {sum(1 for _, s in mesures if s != 200)}")
print("F17", "VRAIE" if ok >= 0.99 * N else "FAUSSE", "sur ce journal")
sys.exit(0 if ok >= 0.99 * N else 1)
