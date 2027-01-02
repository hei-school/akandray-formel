"""État d'une tontine et commandes métier (pur : aucune entrée-sortie).

L'état n'est jamais stocké : il est RECALCULÉ à partir des événements de la
chaîne de la tontine (table `evenement`, en ajout seul, F12). Chaque commande
reçoit l'état courant et renvoie les événements à ajouter (ou lève Refus).
L'appelant (Lambda) tient le verrou de la chaîne pendant lecture + écriture,
ce qui rend « vérifier puis écrire » atomique.

Toute décision sur l'argent (affectation d'un crédit à un tour, montant de la
cagnotte, frais, choix du bénéficiaire) est déléguée au module prouvé via
`Registre` (registre.py).
"""
from __future__ import annotations

import os
import re
import unicodedata
from dataclasses import dataclass, field
from datetime import date, timedelta

from . import calendrier, tirage
from .decision_sync import Attendre, Crediter, Rejeter, Terminer, decider
from .registre import Credit, Registre, Versement
from .vola import Inconnue, TransactionVola, normaliser_msisdn, reference_valide

JOUR = 86400

# ---------------------------------------------------------------------------
# !!! CHOIX HUMAIN, FAIT MANUELLEMENT — NE PAS LE « DÉDUIRE » DU CODE NI DE LA SPEC !!!
# Bug B3 (leçon inaugurale) : le dernier ami admis le soir de la 1re échéance ⇒ cagnotte de 0 Ar.
# Formule :  ∀T. Démarrée(T) → démarrage(T) ≤ échéance(T, 1) − Δ
# Δ = 14 jours a été CHOISI À LA MAIN par l'enseignant jouant le client (séance 2).
# Aucun outil, aucune preuve, aucun agent ne peut fixer cette valeur : c'est une décision
# dépendante de l'humain (human-dependent), comme le ton des SMS ou la sanction d'un impayé.
# La changer, c'est changer la spécification : la faire valider par le client.
# Elle se règle au déploiement, par variable d'environnement.
# Une valeur incorrecte arrête tout au chargement : jamais de repli silencieux sur la valeur d'usine.
# Minimum 1 jour : avec 0, le bug B3 reviendrait.
# ---------------------------------------------------------------------------
def limite_reglable(nom: str, defaut: int, mini: int, maxi: int) -> int:
    v = os.environ.get(nom, str(defaut)).strip()
    if not re.fullmatch(r"[0-9]{1,4}", v) or not (mini <= int(v) <= maxi):
        raise ValueError(f"{nom} : nombre entier de {mini} à {maxi} attendu, reçu {v!r}")
    return int(v)


ECHEANCE_MIN_JOURS = limite_reglable("PREMIERE_ECHEANCE_MIN_JOURS", 14, 1, 90)
DELAI_DEMARRAGE = ECHEANCE_MIN_JOURS * JOUR

# Nombre de membres N, réglable DANS le domaine prouvé 2..20 (ValidN, Akandray.dfy).
# Attention : N est aussi le pourcentage de frais (F3), quelle que soit la durée
# entre deux échéances (choix humain, docs/00-exigences.md). Ne vaut qu'à la création.
NB_MEMBRES_MIN = limite_reglable("NB_MEMBRES_MIN", 3, 2, 20)
NB_MEMBRES_MAX = limite_reglable("NB_MEMBRES_MAX", 10, 2, 20)
if NB_MEMBRES_MIN > NB_MEMBRES_MAX:
    raise ValueError(f"NB_MEMBRES_MIN ({NB_MEMBRES_MIN}) dépasse NB_MEMBRES_MAX ({NB_MEMBRES_MAX})")

# Valeurs en vigueur, sous le nom de leur variable : recopiées telles quelles au déploiement.
REGLAGES = {"PREMIERE_ECHEANCE_MIN_JOURS": ECHEANCE_MIN_JOURS,
            "NB_MEMBRES_MIN": NB_MEMBRES_MIN, "NB_MEMBRES_MAX": NB_MEMBRES_MAX}

MONTANT_MIN_PLANCHER = 100
MONTANT_MIN_PLAFOND = 10_000_000
RE_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,190}\.[^@\s]{2,}$")


class Refus(Exception):
    def __init__(self, code: str, message: str = ""):
        super().__init__(message or code)
        self.code = code


@dataclass(frozen=True)
class Notification:
    cle: str            # clé d'idempotence : une notification par clé, jamais deux
    destinataire: str   # "user:<uuid>" ou "invitation:<uuid>"
    modele: str
    params: dict


@dataclass
class Resultat:
    evenements: list[tuple[str, dict]] = field(default_factory=list)
    notifications: list[Notification] = field(default_factory=list)

    def ev(self, type_: str, donnees: dict):
        self.evenements.append((type_, donnees))

    def notif(self, n: Notification):
        self.notifications.append(n)


# --------------------------------------------------------------------------
# État
# --------------------------------------------------------------------------

@dataclass
class Invitation:
    id: str
    reponse: bool | None = None
    utilisateur: str | None = None
    admis: bool = False


@dataclass
class Declaration:
    id: str
    membre: str
    reference: str
    at: int
    credit: bool = False
    rejet_provisoire: bool = False
    rejet_definitif: str | None = None

    @property
    def finalisee(self) -> bool:
        return self.credit or self.rejet_definitif is not None


@dataclass
class EtatTontine:
    id: str
    nom: str
    montant_min: int
    premiere_echeance: date
    nb_membres: int
    tresorier: str
    cree_le: int
    duree_echeance: int | str = calendrier.MOIS      # jours entre deux échéances, ou « mois »
    invitations: dict[str, Invitation] = field(default_factory=dict)
    membres: list[str] = field(default_factory=list)
    statut: str = "en_attente"   # en_attente | active | terminee | expiree
    declarations: dict[str, Declaration] = field(default_factory=dict)
    credits: list[Credit] = field(default_factory=list)
    credit_declaration: dict[str, str] = field(default_factory=dict)   # référence -> declaration_id
    demarree_le: int | None = None
    tirages: dict[int, dict] = field(default_factory=dict)              # tour -> tirage, tous au démarrage
    versements: list[Versement] = field(default_factory=list)
    executions: dict[int, str] = field(default_factory=dict)            # tour -> référence Orange
    confirmations: set[int] = field(default_factory=set)
    retards: dict[tuple[str, int], int] = field(default_factory=dict)  # (membre, tour) -> manque
    remboursements: dict[str, tuple[str, int]] = field(default_factory=dict)
    remboursements_executes: dict[str, str] = field(default_factory=dict)

    def echeances(self) -> list[date]:
        return calendrier.echeances(self.premiere_echeance, self.nb_membres, self.duree_echeance)

    def limite(self, tour: int) -> int:
        # Précondition explicite : sans elle, limite(0) lisait echeances()[-1] (valide en Python)
        # et rendait SILENCIEUSEMENT l'échéance du dernier tour (trouvé en séance 2).
        if not (type(tour) is int and 1 <= tour <= self.nb_membres):
            raise IndexError(f"tour {tour!r} hors de 1..{self.nb_membres}")
        return calendrier.instant_limite(self.echeances()[tour - 1])

    def registre(self) -> Registre:
        if self.statut in ("en_attente", "expiree"):
            raise Refus("tontine_non_demarree")  # pas d'argent tant que la tontine n'a pas démarré
        R = Registre(self.nb_membres, self.membres, self.credits, self.versements)
        R.verifier()
        return R


def etat_depuis_evenements(evenements: list[tuple[str, dict]]) -> EtatTontine:
    """Repli (fold) des événements d'une chaîne de tontine. L'ordre est celui de `seq`."""
    if not evenements or evenements[0][0] != "creation":
        raise ValueError("une chaîne de tontine commence par sa création")
    _, c = evenements[0]
    e = EtatTontine(c["tontine_id"], c["nom"], c["montant_min"], date.fromisoformat(c["premiere_echeance"]),
                    c["nb_membres"], c["tresorier"], c["at"],
                    c.get("duree_echeance", calendrier.MOIS))   # absente des anciennes tontines : mensuelles
    for i in c["invitations"]:
        e.invitations[i] = Invitation(i)
    for type_, d in evenements[1:]:
        if type_ == "admission":
            e.membres.append(d["membre"])
            if d.get("invitation_id"):
                e.invitations[d["invitation_id"]].admis = True
        elif type_ == "reponse_invitation":
            inv = e.invitations[d["invitation_id"]]
            inv.reponse, inv.utilisateur = d["accepte"], d["utilisateur"]
        elif type_ == "demarrage":
            e.statut, e.demarree_le = "active", d["at"]
        elif type_ == "expiration":
            e.statut = "expiree"
        elif type_ == "terminaison":
            e.statut = "terminee"
        elif type_ == "declaration":
            e.declarations[d["declaration_id"]] = Declaration(d["declaration_id"], d["membre"], d["reference"], d["at"])
        elif type_ == "credit":
            e.credits.append(Credit(d["reference"], d["membre"], d["montant"], d["tour"], d["paye_le"]))
            e.credit_declaration[d["reference"]] = d["declaration_id"]
            e.declarations[d["declaration_id"]].credit = True
        elif type_ == "rejet":
            decl = e.declarations[d["declaration_id"]]
            if d["provisoire"]:
                decl.rejet_provisoire = True
            else:
                decl.rejet_definitif = d["motif"]
        elif type_ == "tirage":
            e.tirages[d["tour"]] = d
        elif type_ == "ordre_versement":
            e.versements.append(Versement(d["tour"], d["beneficiaire"], d["brut"], d["frais"], d["net"]))
        elif type_ == "versement_execute":
            e.executions[d["tour"]] = d["reference_orange"]
        elif type_ == "annulation":
            if d["cible"] == "versement_execute":
                e.executions.pop(d["tour"], None)
            elif d["cible"] == "retard":
                e.retards.pop((d["membre"], d["tour"]), None)
        elif type_ == "reception_confirmee":
            e.confirmations.add(d["tour"])
        elif type_ == "retard":
            e.retards[(d["membre"], d["tour"])] = d["manque"]
        elif type_ == "ordre_remboursement":
            e.remboursements[d["declaration_id"]] = (d["membre"], d["montant"])
        elif type_ == "remboursement_execute":
            e.remboursements_executes[d["declaration_id"]] = d["reference_orange"]
        elif type_ == "frais":
            pass
        else:
            raise ValueError(f"type d'événement inconnu {type_}")
    return e


# --------------------------------------------------------------------------
# Validation des entrées
# --------------------------------------------------------------------------

def normaliser_contact(contact: str) -> str:
    if not isinstance(contact, str) or len(contact) > 254:
        raise Refus("contact_invalide")
    c = contact.strip()
    if "@" in c:
        c = c.lower()
        if not RE_EMAIL.match(c):
            raise Refus("contact_invalide")
        return c
    try:
        return normaliser_msisdn(c)
    except ValueError:
        raise Refus("contact_invalide")


def valider_nom(nom: str) -> str:
    if not isinstance(nom, str):
        raise Refus("nom_invalide")
    n = unicodedata.normalize("NFC", nom.strip())
    if not (1 <= len(n) <= 60) or any(unicodedata.category(ch).startswith("C") for ch in n):
        raise Refus("nom_invalide")
    return n


# --------------------------------------------------------------------------
# Commandes
# --------------------------------------------------------------------------

def dates_possibles(aujourd_hui: date, duree: int | str) -> tuple[date, date]:
    """Première échéance : Δ jours au plus tôt (B3), puis au plus une durée d'attente en plus."""
    au_plus_tot = aujourd_hui + timedelta(days=ECHEANCE_MIN_JOURS)
    return au_plus_tot, calendrier.ajouter_durees(au_plus_tot, duree, 1)


def creer_tontine(tontine_id: str, tresorier: str, contacts_tresorier: set[str], nom: str, montant_min: int,
                  premiere_echeance: date, nb_membres: int, invitations: list[tuple[str, str]],
                  maintenant: int, duree_echeance: int | str = calendrier.MOIS) -> tuple[Resultat, dict[str, str]]:
    """Renvoie le résultat et la table invitation_id -> contact normalisé (données personnelles)."""
    nom = valider_nom(nom)
    if type(montant_min) is not int or not (MONTANT_MIN_PLANCHER <= montant_min <= MONTANT_MIN_PLAFOND):
        raise Refus("montant_invalide")
    if type(nb_membres) is not int or not (NB_MEMBRES_MIN <= nb_membres <= NB_MEMBRES_MAX):
        raise Refus("nb_membres_invalide")
    if not calendrier.duree_valide(duree_echeance):
        raise Refus("duree_invalide")
    au_plus_tot, au_plus_tard = dates_possibles(calendrier.date_locale(maintenant), duree_echeance)
    if not (au_plus_tot <= premiere_echeance <= au_plus_tard):
        raise Refus("echeance_invalide")   # trop tôt, la tontine ne pourrait jamais démarrer à temps (B3)
    if not (nb_membres - 1 <= len(invitations) <= 30):
        raise Refus("invitations_insuffisantes")
    contacts: dict[str, str] = {}
    for inv_id, contact in invitations:
        c = normaliser_contact(contact)
        if c in contacts.values() or c in contacts_tresorier:
            raise Refus("invitation_en_double")
        contacts[inv_id] = c
    r = Resultat()
    r.ev("creation", {"tontine_id": tontine_id, "nom": nom, "montant_min": montant_min,
                      "premiere_echeance": premiere_echeance.isoformat(),
                      "duree_echeance": duree_echeance, "nb_membres": nb_membres,
                      "tresorier": tresorier, "invitations": list(contacts), "at": maintenant})
    r.ev("admission", {"invitation_id": None, "membre": tresorier, "rang": 1, "at": maintenant})
    for inv_id in contacts:
        r.notif(Notification(f"invitation:{inv_id}", f"invitation:{inv_id}", "invitation",
                             {"tontine": nom, "nb_membres": nb_membres}))
    return r, contacts


def repondre_invitation(e: EtatTontine, invitation_id: str, utilisateur: str, accepte: bool,
                        maintenant: int) -> Resultat:
    if e.statut != "en_attente":
        raise Refus("tontine_deja_demarree")
    if maintenant > e.limite(1) - DELAI_DEMARRAGE:
        # B4 (séance 2) : le statut ne passe à « expirée » qu'au passage périodique de l'échéancier ;
        # on ne s'y fie pas, on vérifie la date, comme dans `admettre`.
        raise Refus("admissions_closes")
    inv = e.invitations.get(invitation_id)
    if inv is None or inv.reponse is not None:
        raise Refus("invitation_indisponible")
    if utilisateur in e.membres:
        raise Refus("deja_membre")
    r = Resultat()
    r.ev("reponse_invitation", {"invitation_id": invitation_id, "utilisateur": utilisateur,
                                "accepte": bool(accepte), "at": maintenant})
    return r


def admettre(e: EtatTontine, invitation_id: str, demandeur: str, maintenant: int) -> Resultat:
    if demandeur != e.tresorier:
        raise Refus("interdit")
    if e.statut != "en_attente":
        raise Refus("tontine_deja_demarree")
    if maintenant > e.limite(1) - DELAI_DEMARRAGE:
        raise Refus("admissions_closes")   # B3 : démarrage(T) ≤ échéance(T, 1) − Δ
    inv = e.invitations.get(invitation_id)
    if inv is None or inv.reponse is not True or inv.admis:
        raise Refus("invitation_indisponible")
    if inv.utilisateur in e.membres:
        raise Refus("deja_membre")
    if len(e.membres) >= e.nb_membres:
        raise Refus("complet")
    r = Resultat()
    rang = len(e.membres) + 1
    r.ev("admission", {"invitation_id": invitation_id, "membre": inv.utilisateur, "rang": rang, "at": maintenant})
    if rang == e.nb_membres:
        r.ev("demarrage", {"at": maintenant})
    return r


def declarer(e: EtatTontine, declaration_id: str, membre: str, reference: str, maintenant: int) -> Resultat:
    if e.statut != "active":
        raise Refus("tontine_non_active")
    if membre not in e.membres:
        raise Refus("interdit")
    if not reference_valide(reference):
        raise Refus("reference_invalide")
    for d in e.declarations.values():
        if d.membre == membre and d.reference == reference and not d.rejet_definitif:
            raise Refus("deja_declaree")
    r = Resultat()
    r.ev("declaration", {"declaration_id": declaration_id, "membre": membre, "reference": reference,
                         "at": maintenant})
    return r


def observer_vola(e: EtatTontine, declaration_id: str, observation: TransactionVola | Inconnue | None,
                  email_declarant: str, credit_existant: str | None, maintenant: int) -> Resultat:
    """Applique la décision de synchronisation (decision_sync.decider) à une déclaration."""
    decl = e.declarations[declaration_id]
    r = Resultat()
    if decl.finalisee:
        return r
    d = decider(maintenant - decl.at, observation, email_declarant, credit_existant, decl.rejet_provisoire)
    if isinstance(d, (Attendre, Terminer)):
        return r
    if isinstance(d, Rejeter):
        r.ev("rejet", {"declaration_id": declaration_id, "reference": decl.reference, "motif": d.motif,
                       "provisoire": d.provisoire, "at": maintenant})
        r.notif(Notification(f"rejet:{declaration_id}:{d.provisoire}", f"user:{decl.membre}", "paiement_non_confirme",
                             {"tontine": e.nom, "reference": decl.reference, "motif": d.motif}))
        return r
    assert isinstance(d, Crediter)
    R = e.registre()
    _, credit = R.crediter(decl.reference, decl.membre, d.montant, d.paye_le)
    if credit is None:      # déjà créditée dans cette tontine : idempotence (F5)
        return r
    r.ev("credit", {"declaration_id": declaration_id, "reference": decl.reference, "membre": decl.membre,
                    "montant": credit.montant, "tour": credit.tour, "paye_le": credit.paye_le, "at": maintenant})
    r.notif(Notification(f"confirme:{decl.reference}", f"user:{decl.membre}", "paiement_confirme",
                         {"tontine": e.nom, "montant": credit.montant}))
    if credit.tour > e.nb_membres:
        r.ev("ordre_remboursement", {"declaration_id": declaration_id, "membre": decl.membre,
                                     "montant": credit.montant, "at": maintenant})
    # Contre-écriture : un retard signalé à tort (paiement antérieur à l'échéance,
    # confirmé tardivement par Vola) est annulé, jamais effacé.
    R2 = Registre(e.nb_membres, e.membres, e.credits + [credit], e.versements)
    for (m, k) in list(e.retards):
        if m == decl.membre and not R2.en_retard(m, k, e.limite(k), e.montant_min):
            r.ev("annulation", {"cible": "retard", "membre": m, "tour": k, "motif": "paiement_confirme_tardivement",
                                "at": maintenant})
    return r


def traiter_echeances(e: EtatTontine, maintenant: int, balise, genese: int, periode: int) -> Resultat:
    """Expiration, ordre des tours, versements dus, retards, rappels. `balise(ronde)` renvoie l'aléa hex ou None."""
    r = Resultat()
    if e.statut == "en_attente":
        if maintenant > e.limite(1) - DELAI_DEMARRAGE:   # B3 : elle ne peut plus démarrer à temps
            r.ev("expiration", {"at": maintenant})
        return r
    if e.statut != "active" and e.statut != "terminee":
        return r
    R = e.registre()
    ordre = {k: t["beneficiaire"] for k, t in e.tirages.items()}
    # 0. Ordre des tours : tiré une seule fois, juste après le démarrage (F8)
    if e.statut == "active" and not ordre:
        ronde = tirage.ronde_du_demarrage(e.demarree_le, genese, periode)
        alea = balise(ronde) if maintenant >= tirage.instant_ronde(ronde, genese, periode) else None
        if alea is not None:       # sinon la balise n'a pas encore publié : on réessaiera
            for k, (b, restants) in enumerate(tirage.ordre_des_tours(e.id, e.membres, ronde, alea), 1):
                ordre[k] = b
                r.ev("tirage", {"tour": k, "beneficiaire": b, "ronde_balise": ronde, "alea": alea,
                                "restants": restants, "at": maintenant})
    # 1. Versements dus (dans l'ordre des tours)
    if e.statut == "active" and ordre:
        while len(R.versements) < e.nb_membres:
            k = R.tour_ouvert()
            lim = e.limite(k)
            if maintenant < lim:
                break
            # Le module prouvé paie restants[graine mod |restants|] : la position du membre prévu le désigne,
            # et F1 (jamais deux fois le même) reste garantie par la preuve, pas par la liste.
            restants = [m for m in e.membres if m not in {v.beneficiaire for v in R.versements}]
            R, v = R.verser(restants.index(ordre[k]))
            if v.beneficiaire != ordre[k]:
                raise AssertionError("le bénéficiaire payé n'est pas celui de l'ordre des tours")
            r.ev("ordre_versement", {"tour": k, "beneficiaire": v.beneficiaire, "brut": v.brut, "frais": v.frais,
                                     "net": v.net, "at": maintenant})
            r.ev("frais", {"tour": k, "montant": v.frais, "at": maintenant})
            r.notif(Notification(f"tirage:{e.id}:{k}", f"user:{v.beneficiaire}", "tire_au_sort",
                                 {"tontine": e.nom, "net": v.net}))
        if len(R.versements) == e.nb_membres:
            r.ev("terminaison", {"at": maintenant})
    # 2. Retards : évalués une fois passé le délai de confirmation de Vola (H-VOLA-2)
    for k in range(1, e.nb_membres + 1):
        lim = e.limite(k)
        if maintenant < lim + JOUR:
            break
        for m in e.membres:
            if (m, k) in e.retards or any(t == "retard" and d["membre"] == m and d["tour"] == k
                                          for t, d in r.evenements):
                continue
            if R.en_retard(m, k, lim, e.montant_min):
                manque = R.manque(m, k, lim, e.montant_min)
                r.ev("retard", {"tour": k, "membre": m, "manque": manque, "at": maintenant})
                r.notif(Notification(f"retard:{e.id}:{k}:{m}", f"user:{m}", "retard",
                                     {"tontine": e.nom, "date": e.echeances()[k - 1].isoformat(),
                                      "manque": manque, "montant_min": e.montant_min}))
    # 3. Rappels deux jours avant chaque date limite
    if e.statut == "active":
        for k in range(1, e.nb_membres + 1):
            lim = e.limite(k)
            if lim - 2 * JOUR <= maintenant < lim:
                for m in e.membres:
                    a_jour = not R.en_retard(m, k, maintenant, e.montant_min)
                    r.notif(Notification(f"rappel:{e.id}:{k}:{m}", f"user:{m}",
                                         "rappel_a_jour" if a_jour else "rappel",
                                         {"tontine": e.nom, "date": e.echeances()[k - 1].isoformat(),
                                          "montant_min": e.montant_min}))
    return r


def enregistrer_execution(e: EtatTontine, tour: int, reference_orange: str, admin: str, maintenant: int) -> Resultat:
    if not any(v.tour == tour for v in e.versements):
        raise Refus("ordre_inexistant")
    if tour in e.executions:
        raise Refus("deja_execute")
    if not reference_valide(reference_orange):
        raise Refus("reference_invalide")
    r = Resultat()
    r.ev("versement_execute", {"tour": tour, "reference_orange": reference_orange, "admin": admin, "at": maintenant})
    return r


def annuler_execution(e: EtatTontine, tour: int, motif: str, admin: str, maintenant: int) -> Resultat:
    if tour not in e.executions or tour in e.confirmations:
        raise Refus("annulation_impossible")
    r = Resultat()
    r.ev("annulation", {"cible": "versement_execute", "tour": tour, "motif": valider_nom(motif), "admin": admin,
                        "at": maintenant})
    return r


def confirmer_reception(e: EtatTontine, tour: int, membre: str, maintenant: int) -> Resultat:
    v = next((v for v in e.versements if v.tour == tour), None)
    if v is None or tour not in e.executions:
        raise Refus("versement_non_execute")
    if v.beneficiaire != membre:
        raise Refus("interdit")
    if tour in e.confirmations:
        raise Refus("deja_confirme")
    r = Resultat()
    r.ev("reception_confirmee", {"tour": tour, "membre": membre, "at": maintenant})
    return r


def enregistrer_remboursement(e: EtatTontine, declaration_id: str, reference_orange: str, admin: str,
                              maintenant: int) -> Resultat:
    if declaration_id not in e.remboursements:
        raise Refus("ordre_inexistant")
    if declaration_id in e.remboursements_executes:
        raise Refus("deja_execute")
    if not reference_valide(reference_orange):
        raise Refus("reference_invalide")
    r = Resultat()
    r.ev("remboursement_execute", {"declaration_id": declaration_id, "reference_orange": reference_orange,
                                   "admin": admin, "at": maintenant})
    return r
