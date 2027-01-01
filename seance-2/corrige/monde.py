"""Une tontine de test, rejouée comme le ferait la base : chaque commande ajoute ses
événements à la chaîne, puis l'état est recalculé par repli (etat_depuis_evenements)."""
import uuid
from datetime import date

from akandray.core import calendrier, tontine as T
from akandray.core.vola import TransactionVola

GEN, PER = 1_692_803_367, 3          # balise publique (genèse, période en secondes)
JOUR = 86400
MAINTENANT = calendrier.instant_limite(date(2026, 11, 1)) - 12 * 3600
PREMIERE = date(2026, 12, 15)


def balise(r):
    return f"{r:064x}"


class Monde:
    def __init__(self, n=5, montant_min=10_000, admis=None):
        self.evs = []
        self.tres = str(uuid.uuid4())
        self.users = [self.tres] + [str(uuid.uuid4()) for _ in range(n - 1)]
        self.email = {u: f"membre{i}@exemple.mg" for i, u in enumerate(self.users)}
        self.invites = [(str(uuid.uuid4()), f"+26133{i:07d}") for i in range(n - 1)]   # contacts par téléphone
        r, _ = T.creer_tontine(str(uuid.uuid4()), self.tres, set(), "Tontine", montant_min, PREMIERE, n,
                               self.invites, MAINTENANT)
        self.evs += r.evenements
        for i in range(1, n if admis is None else admis):
            self.admettre(i, MAINTENANT)

    def membre(self, k: int) -> str:
        """Membre n° k, compté à partir de 1 (le trésorier est le membre 1)."""
        return self.users[k - 1]

    def etat(self):
        return T.etat_depuis_evenements(self.evs)

    def limite(self, tour):
        return self.etat().limite(tour)

    def admettre(self, i, quand):
        inv, _ = self.invites[i - 1]
        self.evs += T.repondre_invitation(self.etat(), inv, self.users[i], True, quand).evenements
        self.evs += T.admettre(self.etat(), inv, self.tres, quand).evenements

    def declarer(self, u, ref, quand):
        did = str(uuid.uuid4())
        self.evs += T.declarer(self.etat(), did, u, ref, quand).evenements
        return did

    def vola_confirme(self, did, montant, paye_le, quand):
        """Vola répond à l'email du déclarant ; il ne sait pas dire qui a payé."""
        e = self.etat()
        d = e.declarations[did]
        obs = TransactionVola(d.reference, "SUCCEEDED", montant, self.email[d.membre], paye_le, paye_le)
        credit_existant = None if d.reference not in e.credit_declaration else (
            "cette_declaration" if e.credit_declaration[d.reference] == did else "autre")
        self.evs += T.observer_vola(e, did, obs, self.email[d.membre], credit_existant, quand).evenements

    def payer(self, u, montant, quand):
        """Le membre paie ET déclare sa propre référence ; Vola confirme une heure après."""
        did = self.declarer(u, f"MP{uuid.uuid4().hex[:10].upper()}", quand)
        self.vola_confirme(did, montant, quand, quand + 3600)
        return did

    def echeance(self, quand):
        r = T.traiter_echeances(self.etat(), quand, balise, GEN, PER)
        self.evs += r.evenements
        return r
