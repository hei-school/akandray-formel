"""Les mêmes scénarios que demo_django.py, rejoués sur CETTE implémentation (commandes pures).

Lancement : PYTHONPATH=src .venv/bin/python comparaison/demo_formel.py
"""
import sys
import uuid
from datetime import date

from akandray.core import calendrier, tontine as T
from akandray.core.decision_sync import DELAI_ABANDON, DELAI_REJET_PROVISOIRE
from akandray.core.vola import Inconnue, TransactionVola

GEN, PER = 1_692_803_367, 3
NOMS = [("Rakoto Andry", "+261321456789"), ("Rasoa Hanta", "+261372345678"), ("Rabe Tiana", "+261328765432"),
        ("Randria Hery", "+261374561230"), ("Ravelo Soa", "+261329988776")]
PREMIERE = date(2026, 12, 15)
LIM = calendrier.instant_limite(PREMIERE)
CREATION = calendrier.instant_limite(date(2026, 12, 1)) - 15 * 3600
H = 3600
ok = True


def verifier(cond, msg):
    global ok
    print(("  OK   " if cond else "  ÉCHEC ") + msg)
    ok &= bool(cond)


class Monde:
    def __init__(self, admission_derniere=CREATION):
        self.evs, self.vola = [], {}
        self.tid = str(uuid.uuid4())
        self.u = [str(uuid.uuid4()) for _ in NOMS]
        self.email = {u: f"membre{i}@exemple.mg" for i, u in enumerate(self.u)}
        invs = [(str(uuid.uuid4()), t) for _, t in NOMS[1:]]
        r, _ = T.creer_tontine(self.tid, self.u[0], {NOMS[0][1]}, "Tontine des collègues", 20000, PREMIERE, 5,
                               invs, CREATION)
        self.evs += r.evenements
        for i, ((inv, _), u) in enumerate(zip(invs, self.u[1:])):
            quand = admission_derniere if i == 3 else CREATION
            self.evs += T.repondre_invitation(self.e(), inv, u, True, quand).evenements
            self.evs += T.admettre(self.e(), inv, self.u[0], quand).evenements

    def e(self):
        return T.etat_depuis_evenements(self.evs)

    def payer(self, u, ref, montant=20000, quand=LIM - 14 * H):
        self.vola[ref] = (montant, quand)       # Vola ne sait pas dire que c'est `u` qui a payé

    def declarer(self, u, ref, quand=LIM - 13 * H):
        did = str(uuid.uuid4())
        self.evs += T.declarer(self.e(), did, u, ref, quand).evenements
        return did

    def synchroniser(self, maintenant):
        """Ce que fait sync_vola : chaque déclaration en cours, de la plus ancienne à la plus
        récente, Vola (un paiement par référence, attaché au premier email), puis décision."""
        e = self.e()
        for did, d in e.declarations.items():
            if d.finalisee:
                continue
            e = self.e()
            credite = e.credit_declaration.get(d.reference)
            existant = None if credite is None else ("cette_declaration" if credite == did else "autre")
            email, obs = self.email[d.membre], Inconnue(d.reference)
            if d.reference in self.vola:
                montant, quand = self.vola[d.reference]
                obs = TransactionVola(d.reference, "SUCCEEDED", montant, email, quand, quand)
            self.evs += T.observer_vola(e, did, obs, email, existant, maintenant).evenements

    def echeance(self, maintenant):
        r = T.traiter_echeances(self.e(), maintenant, lambda n: f"{n:064x}", GEN, PER)
        self.evs += r.evenements
        return r


refs = ["MP261215.0912.A10233", "MP261215.1004.B44120", "MP261215.1131.C90871", "MP261215.1545.D33012",
        "MP261215.1802.E77105"]

print("[B1] Une référence mal saisie (…E77105 recopiée …E77150)")
m = Monde()
for u, ref in zip(m.u, refs):
    m.payer(u, ref)
for u, ref in zip(m.u[:4], refs[:4]):
    m.declarer(u, ref)
m.declarer(m.u[4], "MP261215.1802.E77150")                 # faute de frappe
m.synchroniser(LIM - 2 * H)
m.echeance(LIM + 600)
e = m.e()
verifier(len(e.versements) == 1 and e.versements[0].brut == 80000,
         f"le versement du tour 1 a lieu à la date prévue avec ce qui a été collecté ({e.versements[0].brut} Ar)")
r = m.echeance(LIM + 24 * H + 600)
verifier(any(t == "retard" and d["membre"] == m.u[4] for t, d in m.evs),
         "Randria Hery est signalé en retard à J+1 (une déclaration non confirmée ne compte pas comme payée)")
m.synchroniser(LIM - 13 * H + DELAI_REJET_PROVISOIRE)
verifier(any(t == "rejet" and d["provisoire"] for t, d in m.evs), "rejet provisoire de la référence fautive à J+3")
m.declarer(m.u[4], refs[4], quand=LIM + 30 * H)             # il recopie la bonne référence
m.synchroniser(LIM + 31 * H)
e = m.e()
verifier(any(c.reference == refs[4] for c in e.credits), "la bonne référence, déclarée ensuite, est créditée")
verifier((m.u[4], 1) not in e.retards,
         "son retard du tour 1 est ANNULÉ par contre-écriture (paiement Orange antérieur à l'échéance)")

print("\n[B2] Rabe déclare la référence payée par Soa avant elle")
m = Monde()
rabe, soa = m.u[2], m.u[4]
ref_soa = "MP261214.1930.K55821"
m.payer(soa, ref_soa, quand=LIM - 28 * H)
m.declarer(rabe, ref_soa, quand=LIM - 16 * H)
try:
    m.declarer(soa, ref_soa, quand=LIM - 15 * H)
    verifier(True, "la victime peut encore déclarer sa référence")
except T.Refus as x:
    verifier(False, f"la victime ne peut plus déclarer : {x.code}")
for u, ref in zip([m.u[0], m.u[1], m.u[3]], [refs[0], refs[1], refs[3]]):
    m.payer(u, ref)
    m.declarer(u, ref)
m.synchroniser(LIM - 2 * H)
e = m.e()
motifs = {d.membre: d.rejet_definitif for d in e.declarations.values()}
# Risque accepté le 1er janvier 2027 : la vraie API de Vola ne dit pas qui a payé (F7 faible).
verifier(any(c.membre == rabe and c.reference == ref_soa for c in e.credits),
         "LIMITE CONNUE : Rabe, premier déclarant, est crédité des 20 000 Ar de Soa")
verifier(motifs[soa] == "deja_creditee", "la déclaration de Soa est rejetée : référence déjà créditée")
m.echeance(LIM + 600)
verifier(m.e().versements[0].brut == sum(montant for montant, _ in m.vola.values()),
         f"cagnotte = tout ce qu'Akandray a reçu ({m.e().versements[0].brut} Ar) : l'argent reste dans la cagnotte")

print("\n[B3] Le dernier membre est admis à 23h40 le jour de la première échéance")
# Corrigé en séance 2 : ∀T. Démarrée(T) → démarrage(T) ≤ échéance(T, 1) − Δ, avec Δ = 14 jours.
# Δ = 14 jours est un CHOIX HUMAIN fait manuellement : aucun outil ne peut le fixer.
try:
    Monde(admission_derniere=LIM - 19 * 60)
    verifier(False, "admission à 23h40 le jour de la 1re échéance acceptée : un membre recevra 0 Ar")
except T.Refus as r:
    verifier(r.code == "admissions_closes", f"admission refusée ({r.code}) : Δ = 14 jours avant la 1re échéance")
m = Monde(admission_derniere=LIM - 15 * 24 * H)
verifier(m.e().statut == "active", "admise 15 jours avant, la tontine démarre et laisse 14 jours pour cotiser")

print("\n[B4] (bogue n°3 de ../akandray) Un invité répond après la première date limite")
m2_evs = []
tid, tres = str(uuid.uuid4()), str(uuid.uuid4())
invs = [(str(uuid.uuid4()), t) for _, t in NOMS[1:]]
r, _ = T.creer_tontine(tid, tres, set(), "Tontine incomplète", 20000, PREMIERE, 5, invs, CREATION)
m2_evs += r.evenements
try:
    m2_evs += T.repondre_invitation(T.etat_depuis_evenements(m2_evs), invs[0][0], str(uuid.uuid4()), True,
                                    LIM + 120).evenements
    verifier(False, "réponse acceptée 2 minutes après la première date limite (avant le passage de l'échéancier)")
except T.Refus as r:   # corrigé en séance 2 : la date est vérifiée, pas seulement le statut
    verifier(r.code == "admissions_closes", f"réponse refusée après la clôture des admissions ({r.code})")

# ---------------------------------------------------------------------------
# Séance 2 : défauts trouvés par les propriétés de totalité (corrigés depuis)
# ---------------------------------------------------------------------------
import signal  # noqa: E402

from akandray.core import canon, tirage  # noqa: E402
from akandray.core.pseudonymes import flux_anonyme  # noqa: E402


def termine_en(secondes, f, *args):
    def stop(*_):
        raise TimeoutError
    signal.signal(signal.SIGALRM, stop)
    signal.alarm(secondes)
    try:
        return f(*args)
    finally:
        signal.alarm(0)


print("\n[N1] Flux public avec 3 000 membres sur la plateforme (300 tontines de 10)")
evs = [(f"t{j // 10}", "admission", {"membre": f"u{j}"}, CREATION) for j in range(3000)]
try:
    sortie = termine_en(20, flux_anonyme, evs, b"k" * 16)
    verifier(len({e["membre"] for e in sortie}) == 3000, "GET /flux répond, avec 3 000 pseudonymes distincts")
except TimeoutError:
    verifier(False, "GET /flux ne répond plus (boucle sans fin au 2 701e membre)")

print("\n[N2] Échéance du tour 0 (hors de 1..N)")
try:
    t0 = m.e().limite(0)
    verifier(False, f"limite(0) rend une date ({calendrier.date_locale(t0)}), celle du dernier tour, sans erreur")
except IndexError:
    verifier(True, "limite(0) est refusée (IndexError)")

print("\n[N3] Ronde de la balise publique pour un instant au-delà de 2^53 s")
i = 2**60 + 2
r = tirage.ronde_balise(i, 0, 3)
verifier(tirage.instant_ronde(r, 0, 3) > i >= tirage.instant_ronde(r - 1, 0, 3),
         "première ronde émise strictement après l'instant (division entière)")
try:
    tirage.ronde_balise(10, 0, 0)
    verifier(False, "période 0 acceptée")
except ValueError:
    verifier(True, "période 0 refusée (ValueError déclarée, plus de ZeroDivisionError)")
except ZeroDivisionError:
    verifier(False, "période 0 : ZeroDivisionError (exception non déclarée)")

print("\n[N4] Donnée imbriquée 5 000 fois dans la sérialisation canonique")
x = []
for _ in range(5000):
    x = [x]
try:
    canon.canonique(x)
    verifier(False, "acceptée")
except TypeError:
    verifier(True, "refusée par l'erreur déclarée (TypeError), profondeur ≤ 64")
except RecursionError:
    verifier(False, "RecursionError : exception non déclarée")

print("\n[N5] Rappels « deux jours avant » la date limite")
m = Monde()
r = T.traiter_echeances(m.e(), LIM - 24 * H, lambda ronde: None, GEN, PER)
rappels = [n for n in r.notifications if n.modele in ("rappel", "rappel_a_jour")]
verifier(len(rappels) == 5, f"{len(rappels)} rappels la veille de l'échéance, un par membre "
                            "(branche jamais exécutée par les tests de l'agent avant la séance 2)")

sys.exit(0 if ok else 1)
