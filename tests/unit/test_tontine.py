"""Cycle de vie complet d'une tontine (commandes pures), F1/F2/F4/F14/F15.

Les commandes sont rejouées comme le ferait la base : chaque résultat est
ajouté à la liste des événements, puis l'état est recalculé par repli.
"""
import uuid
from collections import Counter
from datetime import date

import pytest
from hypothesis import given, settings, strategies as st

from akandray.core import calendrier, tirage, tontine as T
from akandray.core.vola import TransactionVola

GEN, PER = 1_692_803_367, 3
MAINTENANT = calendrier.instant_limite(date(2026, 11, 1)) - 12 * 3600


def balise(r):
    return f"{r:064x}"


class Monde:
    def __init__(self, n=5, nb_invites=None, montant_min=10_000, duree="mois"):
        self.evs: list[tuple[str, dict]] = []
        self.tid = str(uuid.uuid4())
        self.tres = str(uuid.uuid4())
        self.n = n
        self.users = [self.tres] + [str(uuid.uuid4()) for _ in range(n - 1)]
        self.email = {u: f"membre{i}@exemple.mg" for i, u in enumerate(self.users)}
        invites = [(str(uuid.uuid4()), f"ami{i}@exemple.mg") for i in range((nb_invites or n - 1))]
        r, self.contacts = T.creer_tontine(self.tid, self.tres, {"tres@exemple.mg"}, "Tontine des amis",
                                           montant_min, date(2026, 12, 15) if duree == "mois" else date(2026, 11, 17),
                                           n, invites, MAINTENANT, duree)
        self.appliquer(r)
        self.invites = [i for i, _ in invites]

    def etat(self):
        return T.etat_depuis_evenements(self.evs)

    def appliquer(self, r):
        self.evs.extend(r.evenements)
        return r

    def remplir(self):
        for inv, u in zip(self.invites, self.users[1:]):
            self.appliquer(T.repondre_invitation(self.etat(), inv, u, True, MAINTENANT))
            self.appliquer(T.admettre(self.etat(), inv, self.tres, MAINTENANT))

    def payer(self, u, montant, quand, ref=None, payeur=None):
        ref = ref or f"MP{uuid.uuid4().hex[:10].upper()}"
        did = str(uuid.uuid4())
        self.appliquer(T.declarer(self.etat(), did, u, ref, quand))
        obs = TransactionVola(ref, "SUCCEEDED", montant, payeur or self.email[u], quand, quand)
        e = self.etat()
        credit_existant = "cette_declaration" if e.credit_declaration.get(ref) == did else (
            "autre" if ref in e.credit_declaration else None)
        return self.appliquer(T.observer_vola(e, did, obs, self.email[u], credit_existant, quand + 3600)), ref, did

    def echeance(self, quand):
        return self.appliquer(T.traiter_echeances(self.etat(), quand, balise, GEN, PER))


def test_creation_parametres_definitifs_et_president_membre():
    m = Monde()
    e = m.etat()
    assert e.membres == [m.tres] and e.statut == "en_attente"
    assert (e.nom, e.montant_min, e.nb_membres) == ("Tontine des amis", 10_000, 5)
    # F14 : aucune commande ne produit d'événement qui modifie nom, montant ou nombre de membres
    types_modifiant = {"creation"}
    for t, _ in m.evs[1:]:
        assert t not in types_modifiant


@pytest.mark.parametrize("n", [2, 11, 0, "5"])
def test_nb_membres_hors_bornes(n):
    with pytest.raises(T.Refus):
        T.creer_tontine("t", "u", set(), "x", 1000, date(2026, 12, 15), n,
                        [(str(i), f"a{i}@b.mg") for i in range(12)], MAINTENANT)


def test_seul_le_president_admet_et_dans_la_limite_des_places():
    m = Monde(n=5, nb_invites=6)
    autres = m.users[1:] + [str(uuid.uuid4()), str(uuid.uuid4())]
    for inv, u in zip(m.invites, autres):
        m.appliquer(T.repondre_invitation(m.etat(), inv, u, True, MAINTENANT))
    with pytest.raises(T.Refus):
        T.admettre(m.etat(), m.invites[0], autres[1], MAINTENANT)   # un membre ordinaire
    for inv in m.invites[:4]:
        m.appliquer(T.admettre(m.etat(), inv, m.tres, MAINTENANT))
    e = m.etat()
    assert e.statut == "active" and len(e.membres) == 5               # F15 : démarre quand complet
    with pytest.raises(T.Refus):
        T.admettre(e, m.invites[4], m.tres, MAINTENANT)                # plus personne ne rejoint
    with pytest.raises(T.Refus):
        T.repondre_invitation(e, m.invites[5], autres[5], True, MAINTENANT)


def test_invite_qui_refuse_n_est_pas_admissible():
    m = Monde()
    m.appliquer(T.repondre_invitation(m.etat(), m.invites[0], m.users[1], False, MAINTENANT))
    with pytest.raises(T.Refus):
        T.admettre(m.etat(), m.invites[0], m.tres, MAINTENANT)


@pytest.mark.parametrize("apres", [1, 120, 3600])
def test_B4_pas_de_reponse_apres_la_cloture_des_admissions(apres):
    # B4 : avant la séance 2, la réponse était acceptée tant que l'échéancier n'avait pas
    # fait expirer la tontine (passage horaire), même après la date.
    m = Monde()
    cloture = m.etat().limite(1) - T.DELAI_DEMARRAGE
    with pytest.raises(T.Refus) as r:
        T.repondre_invitation(m.etat(), m.invites[0], m.users[1], True, cloture + apres)
    assert r.value.code == "admissions_closes"
    m.appliquer(T.repondre_invitation(m.etat(), m.invites[0], m.users[1], True, cloture))   # à la limite : accepté


def test_expiration_si_pas_complet_a_la_premiere_echeance():
    m = Monde()
    e = m.etat()
    m.echeance(e.limite(1) + 1)
    assert m.etat().statut == "expiree"


def test_tontine_complete_cinq_mois():
    m = Monde()
    m.remplir()
    e = m.etat()
    for k in range(1, 6):
        lim = e.limite(k)
        for u in m.users:
            m.payer(u, 10_000, lim - 86400)
        m.echeance(lim + 60)
    e = m.etat()
    assert e.statut == "terminee"
    assert Counter(v.beneficiaire for v in e.versements) == Counter(m.users)          # F1
    for v in e.versements:
        assert v.brut == 50_000 and v.frais == 2_500 and v.net == 47_500               # F3 : 5 %
    assert not e.retards


def test_retard_puis_regularisation():
    m = Monde()
    m.remplir()
    e = m.etat()
    retardataire = m.users[2]
    for u in m.users:
        if u != retardataire:
            m.payer(u, 10_000, e.limite(1) - 100)
    m.echeance(e.limite(1) + 60)
    r = m.echeance(e.limite(1) + 86400 + 60)
    assert [(d["membre"], d["tour"], d["manque"]) for t, d in r.evenements if t == "retard"] == \
        [(retardataire, 1, 10_000)]
    assert [n.modele for n in r.notifications] == ["retard"]
    # Le versement du tour 1 a quand même eu lieu, avec ce qui a été collecté
    assert m.etat().versements[0].brut == 40_000
    # Régularisation : minimum manqué + minimum suivant
    m.payer(retardataire, 20_000, e.limite(2) - 100)
    for u in m.users:
        if u != retardataire:
            m.payer(u, 10_000, e.limite(2) - 100)
    m.echeance(e.limite(2) + 60)
    r = m.echeance(e.limite(2) + 86400 + 60)
    assert not [d for t, d in r.evenements if t == "retard"]


def test_retard_signale_a_tort_est_annule_par_contre_ecriture():
    m = Monde()
    m.remplir()
    e = m.etat()
    for u in m.users[1:]:
        m.payer(u, 10_000, e.limite(1) - 100)
    m.echeance(e.limite(1) + 86400 + 60)
    assert (m.users[0], 1) in m.etat().retards
    # Vola confirme tardivement un paiement fait AVANT l'échéance
    m.payer(m.users[0], 10_000, e.limite(1) - 50)
    assert (m.users[0], 1) not in m.etat().retards
    assert any(t == "annulation" and d["cible"] == "retard" for t, d in m.evs)
    assert any(t == "retard" for t, _ in m.evs)     # l'événement d'origine n'est pas effacé (F12)


def test_paiement_apres_la_fin_est_rembourse():
    m = Monde()
    m.remplir()
    e = m.etat()
    for k in range(1, 6):
        m.echeance(e.limite(k) + 60)
    # Plus de déclaration possible après la fin...
    with pytest.raises(T.Refus):
        T.declarer(m.etat(), "d", m.users[0], "MP0000000001", e.limite(5) + 100)


def test_credit_declare_avant_la_fin_et_confirme_apres_est_rembourse():
    m = Monde()
    m.remplir()
    e = m.etat()
    for k in range(1, 5):
        m.echeance(e.limite(k) + 60)
    did = str(uuid.uuid4())
    m.appliquer(T.declarer(m.etat(), did, m.users[1], "MPTARDIF0001", e.limite(5) - 10))
    m.echeance(e.limite(5) + 60)
    assert m.etat().statut == "terminee"
    obs = TransactionVola("MPTARDIF0001", "SUCCEEDED", 7_000, m.email[m.users[1]], e.limite(5) - 10, 0)
    r = m.appliquer(T.observer_vola(m.etat(), did, obs, m.email[m.users[1]], None, e.limite(5) + 7200))
    assert ("ordre_remboursement", {"declaration_id": did, "membre": m.users[1], "montant": 7_000,
                                    "at": e.limite(5) + 7200}) in r.evenements


def test_F7_la_reference_va_au_premier_declarant():
    """F7 est faible. Le voleur qui déclare en PREMIER la référence d'un autre est crédité :
    Vola ne dit pas qui a payé (risque accepté, docs/03-menaces.md)."""
    for premier, second in ((1, 2), (2, 1)):        # 1 = payeur, 2 = voleur : l'ordre seul décide
        m = Monde()
        m.remplir()
        quand = m.etat().limite(1) - 100
        r, ref, _ = m.payer(m.users[premier], 10_000, quand)
        assert [(t, d["membre"]) for t, d in r.evenements] == [("credit", m.users[premier])]
        r2, _, _ = m.payer(m.users[second], 10_000, quand, ref=ref)
        assert [(t, d["motif"], d["provisoire"]) for t, d in r2.evenements] == [("rejet", "deja_creditee", False)]


def test_F7_reponse_pour_un_autre_email_jamais_creditee():
    m = Monde()
    m.remplir()
    r, _, _ = m.payer(m.users[2], 10_000, m.etat().limite(1) - 100, payeur=m.email[m.users[1]])
    assert [(t, d["motif"]) for t, d in r.evenements] == [("rejet", "payeur_different")]


def test_F5_double_observation_ne_credite_qu_une_fois():
    m = Monde()
    m.remplir()
    e = m.etat()
    r, ref, did = m.payer(m.users[1], 10_000, e.limite(1) - 100)
    obs = TransactionVola(ref, "SUCCEEDED", 10_000, m.email[m.users[1]], 0, 0)
    r2 = T.observer_vola(m.etat(), did, obs, m.email[m.users[1]], "cette_declaration", e.limite(1))
    assert r2.evenements == []
    assert sum(1 for t, _ in m.evs if t == "credit") == 1


def test_confirmation_reception_par_le_seul_beneficiaire():
    m = Monde()
    m.remplir()
    e = m.etat()
    m.echeance(e.limite(1) + 60)
    v = m.etat().versements[0]
    with pytest.raises(T.Refus):
        T.confirmer_reception(m.etat(), 1, v.beneficiaire, e.limite(1) + 100)  # pas encore exécuté
    m.appliquer(T.enregistrer_execution(m.etat(), 1, "MPVERS000001", "admin", e.limite(1) + 100))
    autre = next(u for u in m.users if u != v.beneficiaire)
    with pytest.raises(T.Refus):
        T.confirmer_reception(m.etat(), 1, autre, e.limite(1) + 200)
    m.appliquer(T.confirmer_reception(m.etat(), 1, v.beneficiaire, e.limite(1) + 200))
    assert 1 in m.etat().confirmations


def test_annulation_d_une_execution_erronee():
    m = Monde()
    m.remplir()
    e = m.etat()
    m.echeance(e.limite(1) + 60)
    m.appliquer(T.enregistrer_execution(m.etat(), 1, "MPERREUR0001", "admin", e.limite(1) + 100))
    m.appliquer(T.annuler_execution(m.etat(), 1, "mauvaise référence saisie", "admin", e.limite(1) + 150))
    m.appliquer(T.enregistrer_execution(m.etat(), 1, "MPBONNE00001", "admin", e.limite(1) + 200))
    assert m.etat().executions[1] == "MPBONNE00001"


@settings(max_examples=60, deadline=None)
@given(st.integers(3, 10), st.lists(st.lists(st.integers(0, 30_000), min_size=10, max_size=10), min_size=10,
                                    max_size=10))
def test_propriete_cycle_complet_aleatoire(n, montants):
    """F1 + F2 sur des tontines aléatoires de 3 à 10 membres avec paiements irréguliers."""
    m = Monde(n=n, montant_min=5_000)
    m.remplir()
    e = m.etat()
    for k in range(1, n + 1):
        for i, u in enumerate(m.users):
            if montants[k - 1][i]:
                m.payer(u, montants[k - 1][i], e.limite(k) - 1000)
        m.echeance(e.limite(k) + 60)
    e = m.etat()
    assert Counter(v.beneficiaire for v in e.versements) == Counter(m.users)
    total = sum(c.montant for c in e.credits)
    assert total == sum(v.net + v.frais for v in e.versements)
    for v in e.versements:
        assert v.frais == v.brut * n // 100


@pytest.mark.parametrize("duree", [3, 7, 30])
def test_cycle_complet_a_duree_courte(duree):
    """F1, F2, F3, F9 quand les échéances se suivent vite : un versement par échéance, jamais avant."""
    m = Monde(n=4, duree=duree)
    m.remplir()
    e = m.etat()
    assert e.duree_echeance == duree
    for k in range(1, 5):
        assert e.limite(k) == e.limite(1) + (k - 1) * duree * T.JOUR
        for u in m.users:
            m.payer(u, 10_000, e.limite(k) - 1000)
        m.echeance(e.limite(k) - 1)
        assert len(m.etat().versements) == k - 1
        m.echeance(e.limite(k) + 60)
    e = m.etat()
    assert e.statut == "terminee" and Counter(v.beneficiaire for v in e.versements) == Counter(m.users)
    assert all((v.brut, v.frais) == (40_000, 1_600) for v in e.versements)


def test_ancienne_tontine_sans_duree_reste_mensuelle():
    m = Monde()
    del m.evs[0][1]["duree_echeance"]
    assert m.etat().echeances() == calendrier.echeances(date(2026, 12, 15), 5)


def test_duree_invalide_refusee():
    with pytest.raises(T.Refus, match="duree_invalide"):
        Monde(duree=2)


def _payer_tout(m, sauf_tour=None):
    e = m.etat()
    for k in range(1, e.nb_membres + 1):
        for u in m.users:
            if k != sauf_tour:
                m.payer(u, 10_000, e.limite(k) - 1000)
        m.echeance(e.limite(k) + 60)


def test_F8_ordre_connu_au_depart_puis_suivi():
    m = Monde(n=5)
    m.remplir()
    e = m.etat()
    assert e.tirages == {}
    publiee = tirage.instant_ronde(tirage.ronde_du_demarrage(e.demarree_le, GEN, PER), GEN, PER)
    m.echeance(publiee - 1)
    assert m.etat().tirages == {}                      # la valeur n'existe pas encore
    m.echeance(publiee)
    ordre = [t["beneficiaire"] for _, t in sorted(m.etat().tirages.items())]
    assert sorted(ordre) == sorted(m.users) and m.etat().versements == []
    m.echeance(publiee + 300)
    _payer_tout(m, sauf_tour=3)                        # un tour sans cotisation ne change pas l'ordre
    e = m.etat()
    assert [v.beneficiaire for v in e.versements] == ordre and e.statut == "terminee"
    assert sum(t == "tirage" for t, _ in m.evs) == 5   # jamais retiré


def test_F8_balise_muette_rien_n_est_tire_ni_verse():
    m = Monde(n=3)
    m.remplir()
    e = m.etat()
    r = T.traiter_echeances(e, e.limite(1) + 60, lambda ronde: None, GEN, PER)
    assert not any(t in ("tirage", "ordre_versement") for t, _ in r.evenements)
    m.echeance(e.limite(1) + 3600)                     # la balise revient : l'ordre, puis le versement dû
    e = m.etat()
    assert len(e.tirages) == 3 and [v.beneficiaire for v in e.versements] == [e.tirages[1]["beneficiaire"]]
