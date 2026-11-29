"""Concurrence réelle sur PostgreSQL + PgBouncer (mode transaction).

Le modèle TLA+ suppose que l'action `Decider` est atomique (H-PG-1, H-PG-2).
Ces tests confrontent cette hypothèse au vrai système : des threads exécutent
en même temps le CODE de production (sync_vola.traiter, commandes métier) et
on vérifie F5 (pas de double crédit) et F15 (pas plus de N membres).
"""
import os
import threading
import uuid
from datetime import date, timedelta

import psycopg
import pytest

DSN = os.environ.setdefault("AKANDRAY_DSN", "postgresql://akandray_app:akandray_app_local@localhost:56432/akandray")
try:
    psycopg.connect(DSN, connect_timeout=2).close()
except Exception:
    pytest.skip("PostgreSQL/PgBouncer local indisponible (make demarrer)", allow_module_level=True)

from akandray.core import calendrier, tontine as T  # noqa: E402
from akandray.core.vola import TransactionVola  # noqa: E402
from akandray.infra import db  # noqa: E402
from akandray.lambdas import sync_vola  # noqa: E402

AKA = "+261320000001"


def en_parallele(n, f):
    barriere = threading.Barrier(n)
    res, err = [], []

    def tache(i):
        barriere.wait()
        try:
            res.append(f(i))
        except Exception as e:
            err.append(e)
    ts = [threading.Thread(target=tache, args=(i,)) for i in range(n)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    return res, err


def creer_personnes(n):
    ids = []
    with db.transaction() as d:
        for _ in range(n):
            u = str(uuid.uuid4())
            tel = f"+26132{uuid.UUID(u).int % 10**7:07d}"
            d.creer_personne(u, "Test", f"{u}@exemple.mg", tel, "x", "fr")
            ids.append((u, tel))
    return ids


def tontine_active(n=5):
    gens = creer_personnes(n)
    tid = str(uuid.uuid4())
    ch = db.chaine_tontine(tid)
    now = calendrier.instant_limite(date.today()) - 3600
    invs = [(str(uuid.uuid4()), f"i{i}.{tid}@exemple.mg") for i in range(n - 1)]
    r, contacts = T.creer_tontine(tid, gens[0][0], set(), "Concurrence", 1000, date.today() + timedelta(days=20), n,
                                  invs, now)
    evs = list(r.evenements)
    for (inv, _), (u, _) in zip(invs, gens[1:]):
        e = T.etat_depuis_evenements(evs)
        evs += T.repondre_invitation(e, inv, u, True, now).evenements
        evs += T.admettre(T.etat_depuis_evenements(evs), inv, gens[0][0], now).evenements
    with db.transaction() as d:
        for t, x in evs:
            d.ajouter(ch, t, x)
    return tid, ch, gens, now


def test_F5_meme_reference_creditee_en_parallele_une_seule_fois(monkeypatch):
    tid, ch, gens, now = tontine_active()
    ref = "MPCONC" + uuid.uuid4().hex[:8].upper()
    u, tel = gens[1]
    # 8 déclarations de la même référence par le même membre... (via des déclarations distinctes)
    dids = [str(uuid.uuid4()) for _ in range(8)]
    with db.transaction() as d:
        for did in dids:
            d.ajouter(ch, "declaration", {"declaration_id": did, "membre": u, "reference": ref, "at": now})
    obs = TransactionVola(ref, "SUCCEEDED", 5000, tel, AKA, now, now)
    monkeypatch.setenv("NUMERO_AKANDRAY", AKA)
    monkeypatch.setattr(sync_vola, "interroger_vola", lambda r: obs)
    # ... traitées par 8 Lambdas en même temps, deux fois chacune
    en_parallele(16, lambda i: sync_vola.traiter(ch, dids[i % 8], ref, now + 60, None))
    with db.transaction() as d:
        evs = d.evenements(ch)
    credits = [x for t, x in evs if t == "credit"]
    assert len(credits) == 1 and credits[0]["montant"] == 5000
    # les autres déclarations ont été rejetées définitivement (« deja_creditee »)
    assert sum(1 for t, x in evs if t == "rejet" and x["motif"] == "deja_creditee") == 7


def test_F5_index_unique_meme_si_l_application_est_boguee():
    tid, ch, gens, now = tontine_active()
    ref = "MPBRUT" + uuid.uuid4().hex[:8].upper()

    def inserer(i):
        with db.transaction() as d:   # PAS de verrou applicatif : on simule une application boguée
            d.ajouter(ch, "credit", {"declaration_id": str(uuid.uuid4()), "reference": ref, "membre": gens[1][0],
                                     "montant": 1000, "tour": 1, "paye_le": now, "at": now})
    ok, err = en_parallele(12, inserer)
    assert len(ok) == 1 and len(err) == 11
    assert all(isinstance(e, psycopg.errors.UniqueViolation) for e in err)


def test_F15_admissions_concurrentes_jamais_plus_de_n():
    gens = creer_personnes(9)
    tid = str(uuid.uuid4())
    ch = db.chaine_tontine(tid)
    now = calendrier.instant_limite(date.today()) - 3600
    invs = [(str(uuid.uuid4()), f"j{i}.{tid}@exemple.mg") for i in range(8)]
    r, _ = T.creer_tontine(tid, gens[0][0], set(), "Places", 1000, date.today() + timedelta(days=20), 5, invs, now)
    with db.transaction() as d:
        for t, x in r.evenements:
            d.ajouter(ch, t, x)
        for (inv, _), (u, _) in zip(invs, gens[1:]):
            d.ajouter(ch, "reponse_invitation", {"invitation_id": inv, "utilisateur": u, "accepte": True, "at": now})

    def admettre(i):
        with db.transaction() as d:
            d.verrouiller(ch)
            e = T.etat_depuis_evenements(d.evenements(ch))
            for t, x in T.admettre(e, invs[i][0], gens[0][0], now).evenements:
                d.ajouter(ch, t, x)
    ok, err = en_parallele(8, admettre)
    with db.transaction() as d:
        e = T.etat_depuis_evenements(d.evenements(ch))
    assert len(e.membres) == 5 and e.statut == "active" and len(ok) == 4
    assert all(isinstance(x, T.Refus) for x in err)


def test_chaine_integre_apres_ecritures_concurrentes():
    tid, ch, gens, now = tontine_active()

    def declarer(i):
        with db.transaction() as d:
            d.ajouter(ch, "declaration", {"declaration_id": str(uuid.uuid4()), "membre": gens[i % 5][0],
                                          "reference": f"MPCH{i:06d}", "at": now})
    en_parallele(20, declarer)
    with db.transaction() as d:
        ms = d.maillons(ch)
    from akandray.core.chaine import premier_maillon_invalide
    assert premier_maillon_invalide(ms) is None and [m.seq for m in ms] == list(range(1, len(ms) + 1))
