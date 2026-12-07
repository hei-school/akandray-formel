"""Démonstrations de bugs dans ../akandray (implémentation Django), sur son VRAI code.

Lancement (depuis ce dépôt) :
    ../akandray/.venv/bin/python comparaison/demo_django.py

Rien n'est modifié dans ../akandray : la base est une base SQLite de test
temporaire créée par Django, et Vola est remplacé par un faux qui suit la
sémantique que ce projet suppose lui-même (tontines/vola.py) :
    200 -> {"reference", "amount", "sender", "received_at"} ; 404 -> pas (encore) reçue.
"""
import datetime
import os
import sys
import unittest
from unittest import mock

ICI = os.path.dirname(os.path.abspath(__file__))
AUTRE = os.path.abspath(os.path.join(ICI, "..", "..", "akandray"))
sys.path.insert(0, AUTRE)
os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
os.environ.setdefault("DEBUG", "1")

import django  # noqa: E402

django.setup()

from django.test import TestCase  # noqa: E402
from django.test.utils import get_runner  # noqa: E402
from django.conf import settings  # noqa: E402

from tontines import services, vola  # noqa: E402
from tontines.models import TZ, Invitation, Notification, Payment, Payout, Tontine, User, end_of_day  # noqa: E402
from tontines.services import BusinessError  # noqa: E402

NOMS = [("Rakoto Andry", "0321456789"), ("Rasoa Hanta", "0372345678"), ("Rabe Tiana", "0328765432"),
        ("Randria Hery", "0374561230"), ("Ravelo Soa", "0329988776")]


def a(d, h, m=0):
    return datetime.datetime.combine(d, datetime.time(h, m), tzinfo=TZ)


class FauxVola:
    """Vola : ne connaît que les transactions réellement reçues sur le numéro d'Akandray."""

    def __init__(self):
        self.recues = {}

    def payer(self, reference, montant, numero, quand):
        self.recues[reference] = vola.Transaction(reference, montant, "+261" + numero[1:], quand)

    def lookup(self, reference):
        return self.recues.get(reference)   # None = 404 : « pas (encore) reçue »


class Base(TestCase):
    def setUp(self):
        self.vola = FauxVola()
        p = mock.patch.object(services.vola, "get_backend", return_value=self.vola)
        p.start()
        self.addCleanup(p.stop)
        self.creation = a(datetime.date(2026, 12, 1), 9)
        self.premiere = datetime.date(2026, 12, 15)
        self.u = [User.objects.create_user(f"{n.split()[1].lower()}@exemple.mg", n, "+261" + t[1:],
                                           "mot-de-passe-solide", language="fr") for n, t in NOMS]
        tres = self.u[0]
        contacts = [("phone", "+261" + t[1:]) for _, t in NOMS[1:]]
        self.t = services.create_tontine(tres, "Tontine des collègues", 20000, self.premiere, 5, contacts,
                                         now=self.creation)
        for user in self.u[1:]:
            inv = Invitation.objects.get(tontine=self.t, contact=user.phone)
            services.respond_invitation(user, inv.pk, True, now=self.creation)
            services.admit_member(tres, inv.pk, now=self.creation)
        self.t.refresh_from_db()
        self.assertEqual(self.t.status, Tontine.ACTIVE)
        self.admin = User.objects.create_superuser("admin@akandray.mg", "Admin", "+261320000009", "x")

    def cotiser(self, user, reference, montant=20000, quand=None, ref_saisie=None):
        quand = quand or a(self.premiere, 10)
        self.vola.payer(reference, montant, "0" + user.phone[4:], quand)
        return services.declare_payment(user, self.t.pk, montant, ref_saisie or reference, now=quand)


class B1_ReferenceMalSaisieBloqueLeVersement(Base):
    """Une faute de frappe dans la référence bloque le versement de TOUS les membres."""

    def test(self):
        refs = ["MP261215.0912.A10233", "MP261215.1004.B44120", "MP261215.1131.C90871",
                "MP261215.1545.D33012", "MP261215.1802.E77105"]
        for user, ref in zip(self.u[:4], refs):
            self.cotiser(user, ref)
        # Randria Hery paie bien 20 000 Ar, mais inverse deux chiffres en recopiant le SMS : ...7105 -> ...7150
        self.cotiser(self.u[4], refs[4], ref_saisie="MP261215.1802.E77150")
        apres = end_of_day(self.premiere) + datetime.timedelta(minutes=10)
        with self.captureOnCommitCallbacks(execute=True):   # exécute les envois de SMS (on_commit)
            services.tick(now=apres)                  # Vola confirme les 4 bonnes références ; tirage du tour 1
        self.assertEqual(self.t.draws.count(), 1)
        with self.assertRaises(BusinessError) as e:
            services.record_payout(self.admin, self.t.pk, 1, "MPVERS1216.0800.X1", now=apres)
        print(f"\n[B1] versement du tour 1 refusé : « {e.exception} »")
        # Une semaine plus tard : la tâche planifiée tourne, rien ne bouge
        plus_tard = apres + datetime.timedelta(days=7)
        services.tick(now=plus_tard)
        with self.assertRaises(BusinessError):
            services.record_payout(self.admin, self.t.pk, 1, "MPVERS1223.0800.X1", now=plus_tard)
        p = Payment.objects.get(om_reference="MP261215.1802.E77150")
        print(f"[B1] J+7 : la déclaration erronée est toujours « {p.status} » ; aucun versement ; "
              f"80 000 Ar confirmés attendent chez Akandray.")
        # Et le membre n'est même pas signalé en retard : sa déclaration en attente compte comme payée
        hery = self.u[4]
        retard_hery = Notification.objects.filter(kind="late", user=hery).exists()
        print(f"[B1] SMS de retard pour Randria Hery : {retard_hery} (sa déclaration en attente compte comme payée)")
        self.assertEqual(Payout.objects.filter(tontine=self.t).count(), 0)


class B2_ReferenceSquatteeArgentPerdu(Base):
    """Un membre qui voit la référence d'un autre la déclare avant lui : l'argent de la victime est perdu."""

    def test(self):
        rabe, soa = self.u[2], self.u[4]
        ref_soa = "MP261214.1930.K55821"
        # Ravelo Soa paie 20 000 Ar ; Rabe Tiana, assis à côté d'elle, lit le SMS et déclare la référence en premier
        self.vola.payer(ref_soa, 20000, "0" + soa.phone[4:], a(self.premiere - datetime.timedelta(days=1), 19, 30))
        services.declare_payment(rabe, self.t.pk, 20000, ref_soa, now=a(self.premiere, 8))
        try:
            services.declare_payment(soa, self.t.pk, 20000, ref_soa, now=a(self.premiere, 9))
            print("\n[B2] la victime a pu déclarer")
        except BusinessError as e:
            print(f"\n[B2] la victime ne peut plus déclarer SA référence : « {e} »")
        for user, ref in zip([self.u[0], self.u[1], self.u[3]],
                             ["MP261215.0912.A10233", "MP261215.1004.B44120", "MP261215.1545.D33012"]):
            self.cotiser(user, ref)
        apres = end_of_day(self.premiere) + datetime.timedelta(minutes=10)
        with self.captureOnCommitCallbacks(execute=True):   # exécute les envois de SMS (on_commit)
            services.tick(now=apres)
        p = Payment.objects.get(om_reference=ref_soa)
        print(f"[B2] la déclaration de l'attaquant est « {p.status} » (Vola : autre numéro) — bien vu,"
              f" mais la référence reste prise pour toujours.")
        po = services.record_payout(self.admin, self.t.pk, 1, "MPVERS1216.0800.X1", now=apres)
        recu_par_akandray = sum(tx.amount for tx in self.vola.recues.values())
        print(f"[B2] reçu par Akandray : {recu_par_akandray} Ar ; cagnotte du tour 1 : {po.gross} Ar ; "
              f"{recu_par_akandray - po.gross} Ar de Soa ne seront reversés à personne.")
        retard_soa = Notification.objects.filter(kind="late", user=soa).exists()
        print(f"[B2] Ravelo Soa, qui a payé à temps, reçoit un SMS de retard : {retard_soa}")
        self.assertEqual(recu_par_akandray - po.gross, 20000)
        self.assertTrue(retard_soa)


class B3_DemarrageLaVeilleDeLaPremiereEcheance(TestCase):
    """Le dernier membre est admis le soir de la 1re échéance : un membre « gagne » 0 Ar et perd son tour."""

    def test(self):
        u = [User.objects.create_user(f"m{i}@exemple.mg", n, "+261" + t[1:], "x", language="fr")
             for i, (n, t) in enumerate(NOMS)]
        creation = a(datetime.date(2026, 12, 1), 9)
        premiere = datetime.date(2026, 12, 15)
        t = services.create_tontine(u[0], "Tontine du quartier", 20000, premiere, 5,
                                    [("phone", x.phone) for x in u[1:]], now=creation)
        for i, x in enumerate(u[1:]):
            inv = Invitation.objects.get(tontine=t, contact=x.phone)
            quand = a(premiere, 23, 40) if i == 3 else creation   # le dernier ami répond à 23h40 le jour J
            services.respond_invitation(x, inv.pk, True, now=quand)
            services.admit_member(u[0], inv.pk, now=quand)
        services.tick(now=end_of_day(premiere) + datetime.timedelta(minutes=10))
        d = t.draws.get(round_no=1)
        pv = services.payout_preview(t, 1)
        print(f"\n[B3] tontine démarrée à 23h40 le jour de la 1re échéance ; tirage du tour 1 : "
              f"{d.beneficiary.name} reçoit {pv.net} Ar et ne pourra plus être tiré au sort.")
        self.assertEqual(pv.net, 0)


# ---------------------------------------------------------------------------
# Séance 2 : les défauts trouvés dans akandray-formel par les propriétés de totalité,
# rejoués ici sur le vrai code Django. (N3 balise publique et N4 chaîne d'empreintes :
# non applicables, ce projet n'a ni l'une ni l'autre.)
# ---------------------------------------------------------------------------

def _tontine_complete(premiere=datetime.date(2026, 12, 15)):
    u = [User.objects.create_user(f"n{i}@exemple.mg", n, "+261" + t[1:], "x", language="fr")
         for i, (n, t) in enumerate(NOMS)]
    creation = a(datetime.date(2026, 12, 1), 9)
    t = services.create_tontine(u[0], "Tontine du quartier", 20000, premiere, 5,
                                [("phone", x.phone) for x in u[1:]], now=creation)
    for x in u[1:]:
        inv = Invitation.objects.get(tontine=t, contact=x.phone)
        services.respond_invitation(x, inv.pk, True, now=creation)
        services.admit_member(u[0], inv.pk, now=creation)
    t.refresh_from_db()
    return t, u


class N1_PseudonymesPourTroisMilleMembres(TestCase):
    """formel : boucle sans fin au 2 701e membre. Ici : pas de boucle, mais pas d'unicité non plus (K6)."""

    def test(self):
        import time
        from tontines import pseudonyms
        sel = pseudonyms.new_salt()
        debut = time.monotonic()
        noms = {tid: [pseudonyms.member_name(sel, tid, f"u{tid}-{j}") for j in range(10)] for tid in range(300)}
        duree = time.monotonic() - debut
        avec_homonymes = sum(len(set(v)) < len(v) for v in noms.values())
        print(f"\n[N1] 3 000 membres (300 tontines de 10) : pseudonymes calculés en {duree:.2f} s, sans boucle ;"
              f" mais {avec_homonymes} tontines sur 300 ont deux membres homonymes (K6 : 16 × 8 = 128 noms).")
        self.assertLess(duree, 5)


class N2_EcheanceDuTourZero(TestCase):
    """Tour hors de 1..N : formel rendait l'échéance du DERNIER tour (x[-1]). Et ici ?"""

    def test(self):
        t, _ = _tontine_complete()
        print(f"\n[N2] deadline(0) = {t.deadline(0)} (un mois AVANT la 1re échéance {t.deadline(1)}), sans erreur ;"
              f" deadline(6) = {t.deadline(6)} pour une tontine de 5 tours.")
        self.assertEqual(t.deadline(0), datetime.date(2026, 11, 15))


class N5_RappelsDeuxJoursAvant(TestCase):
    """formel : branche des rappels jamais exécutée par les tests de l'agent. Ici ?"""

    def test(self):
        t, _ = _tontine_complete()
        n = services.send_reminders(now=a(datetime.date(2026, 12, 14), 10))
        print(f"\n[N5] {n} rappels envoyés la veille de l'échéance (un par membre) ;"
              f" branche testée par le projet lui-même (tests.py test_reminders_once, tests_spec.py).")
        self.assertEqual(n, 5)


if __name__ == "__main__":
    Runner = get_runner(settings)
    r = Runner(verbosity=1).run_tests([f"{__name__}"] if False else ["__main__"])
    sys.exit(bool(r))
