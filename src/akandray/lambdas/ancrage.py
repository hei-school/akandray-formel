"""Lambda « ancrage » : publie la tête de chaque chaîne dans un bucket S3 en mode Object Lock.

Un administrateur de la base qui réécrit l'historique (même en recalculant
toutes les empreintes) obtient une tête différente de celle déjà ancrée,
qu'il ne peut ni modifier ni effacer (mode COMPLIANCE) : la falsification
devient détectable par tous (séance 10). Hypothèse H-AWS-3 : Object Lock en
mode COMPLIANCE empêche toute suppression avant l'échéance, y compris par le
compte racine (garantie AWS ; LocalStack l'émule seulement en partie).
"""
from __future__ import annotations

import json
import os
from datetime import datetime, timedelta, timezone

from ..infra import db
from ..infra.config import client, journaliser


def handler(evenement, contexte):
    s3 = client("s3")
    bucket = os.environ["BUCKET_ANCRES"]
    with db.transaction() as depot:
        chaines = ["global"] + depot.chaines_tontines()
        tetes = {c: depot.tete(c) for c in chaines}
    publiees = 0
    for c, t in tetes.items():
        if not t:
            continue
        seq, empreinte = t
        cle = f"ancres/{c}/{seq:08d}.json"
        try:
            s3.head_object(Bucket=bucket, Key=cle)
            continue
        except Exception:
            pass
        corps = {"chaine": c, "seq": seq, "empreinte": empreinte, "instant": datetime.now(timezone.utc).isoformat()}
        s3.put_object(Bucket=bucket, Key=cle, Body=json.dumps(corps).encode(), ContentType="application/json",
                      ObjectLockMode="COMPLIANCE",
                      ObjectLockRetainUntilDate=datetime.now(timezone.utc) + timedelta(days=3650))
        journaliser(type="ancre", chaine=c, seq=seq, empreinte=empreinte)
        publiees += 1
    return {"publiees": publiees}
