"""Accès à PostgreSQL (Neon en production, PostgreSQL + PgBouncer en local).

Contrat d'usage de la brique (séance 6) :
  * PgBouncer est en mode TRANSACTION : pas d'instruction préparée côté serveur
    (prepare_threshold=None), pas d'état de session ; les verrous sont des
    verrous de TRANSACTION (pg_advisory_xact_lock), libérés au COMMIT/ROLLBACK.
  * Toute commande métier suit : BEGIN ; verrou de la chaîne ; relecture de
    l'état ; décision ; INSERT des événements ; COMMIT. C'est l'action atomique
    `Decider` du modèle TLA+ corrigé.
  * Requêtes TOUJOURS paramétrées (pas de concaténation : injection SQL).
"""
from __future__ import annotations

import json
import os
from contextlib import contextmanager
from datetime import date

import psycopg

from ..core.canon import canonique
from ..core.chaine import Maillon
from ..core.tontine import Notification
from .config import secret


def dsn() -> str:
    if os.environ.get("AKANDRAY_DSN"):
        return os.environ["AKANDRAY_DSN"]
    return secret("SECRET_BASE")["dsn"]


@contextmanager
def transaction():
    with psycopg.connect(dsn(), prepare_threshold=None, connect_timeout=5) as conn:
        with conn.transaction():
            yield Depot(conn)


def chaine_tontine(tontine_id: str) -> str:
    return f"tontine:{tontine_id}"


class Depot:
    def __init__(self, conn):
        self.c = conn

    def _q(self, sql, params=()):
        return self.c.execute(sql, params)

    # -- chaînes ---------------------------------------------------------------
    def verrouiller(self, chaine: str):
        self._q("SELECT pg_advisory_xact_lock(hashtextextended(%s, 0))", (chaine,))

    def ajouter(self, chaine: str, type_: str, donnees: dict) -> tuple[int, str]:
        row = self._q(
            "INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) "
            "VALUES (%s, 0, %s, %s, '', '') RETURNING seq, empreinte",
            (chaine, type_, canonique(donnees))).fetchone()
        return row[0], row[1]

    def evenements(self, chaine: str) -> list[tuple[str, dict]]:
        return [(t, json.loads(c)) for t, c in
                self._q("SELECT type, contenu FROM evenement WHERE chaine = %s ORDER BY seq", (chaine,))]

    def maillons(self, chaine: str) -> list[Maillon]:
        return [Maillon(*r) for r in self._q(
            "SELECT seq, chaine, type, contenu, empreinte_prec, empreinte FROM evenement "
            "WHERE chaine = %s ORDER BY seq", (chaine,))]

    def tete(self, chaine: str) -> tuple[int, str] | None:
        return self._q("SELECT seq, empreinte FROM evenement WHERE chaine = %s ORDER BY seq DESC LIMIT 1",
                       (chaine,)).fetchone()

    def existe(self, chaine: str) -> bool:
        return self._q("SELECT 1 FROM evenement WHERE chaine = %s AND type = 'creation'", (chaine,)).fetchone() \
            is not None

    def chaines_tontines(self) -> list[str]:
        return [r[0] for r in self._q(
            "SELECT chaine FROM evenement e WHERE type = 'creation' AND NOT EXISTS "
            "(SELECT 1 FROM evenement x WHERE x.chaine = e.chaine AND x.type = 'expiration') ORDER BY id")]

    def tontines_de(self, user_id: str) -> list[str]:
        return [r[0] for r in self._q(
            "SELECT chaine FROM evenement WHERE type = 'admission' AND donnees->>'membre' = %s ORDER BY id",
            (user_id,))]

    def declarations_en_cours(self) -> list[tuple[str, str, str]]:
        """(chaîne, declaration_id, référence) des déclarations ni créditées ni rejetées définitivement."""
        return list(self._q(
            "SELECT d.chaine, d.donnees->>'declaration_id', d.donnees->>'reference' FROM evenement d "
            "WHERE d.type = 'declaration' AND NOT EXISTS (SELECT 1 FROM evenement x WHERE x.type = 'credit' "
            "  AND x.donnees->>'declaration_id' = d.donnees->>'declaration_id') "
            "AND NOT EXISTS (SELECT 1 FROM evenement x WHERE x.type = 'rejet' AND x.donnees->>'provisoire' = 'false' "
            "  AND x.donnees->>'declaration_id' = d.donnees->>'declaration_id') ORDER BY d.id"))

    def declaration_creditee_pour(self, reference: str) -> str | None:
        r = self._q("SELECT donnees->>'declaration_id' FROM evenement WHERE type = 'credit' "
                    "AND donnees->>'reference' = %s", (reference,)).fetchone()
        return r[0] if r else None

    def est_admin(self, user_id: str) -> bool:
        return self._q("SELECT 1 FROM evenement WHERE chaine = 'global' AND type = 'admin_nomme' "
                       "AND donnees->>'user_id' = %s", (user_id,)).fetchone() is not None

    def flux(self) -> list[tuple[str, str, dict, int]]:
        return [(c.split(":", 1)[1], t, json.loads(x), int(at)) for c, t, x, at in self._q(
            "SELECT chaine, type, contenu, (donnees->>'at')::bigint FROM evenement "
            "WHERE chaine <> 'global' ORDER BY id")]

    # -- personnes -------------------------------------------------------------
    def creer_personne(self, user_id, nom, email, telephone, mdp_hash, langue):
        self._q("INSERT INTO personne (user_id, nom, email, telephone, mdp_hash, langue) "
                "VALUES (%s, %s, %s, %s, %s, %s)", (user_id, nom, email, telephone, mdp_hash, langue))

    def personne(self, user_id: str) -> dict | None:
        r = self._q("SELECT user_id::text, nom, email, telephone, langue FROM personne WHERE user_id = %s",
                    (user_id,)).fetchone()
        return dict(zip(("user_id", "nom", "email", "telephone", "langue"), r)) if r else None

    def personne_par_identifiant(self, identifiant: str) -> tuple[str, str] | None:
        return self._q("SELECT user_id::text, mdp_hash FROM personne WHERE email = %s OR telephone = %s",
                       (identifiant, identifiant)).fetchone()

    def noms(self, ids: list[str]) -> dict[str, str]:
        if not ids:
            return {}
        return dict(self._q("SELECT user_id::text, nom FROM personne WHERE user_id = ANY(%s::uuid[])", (ids,)))

    # -- invitations -----------------------------------------------------------
    def enregistrer_contacts(self, tontine_id: str, contacts: dict[str, str]):
        for inv, c in contacts.items():
            self._q("INSERT INTO invitation_contact (invitation_id, tontine_id, contact) VALUES (%s, %s, %s)",
                    (inv, tontine_id, c))

    def invitation(self, invitation_id: str) -> tuple[str, str] | None:
        r = self._q("SELECT tontine_id::text, contact FROM invitation_contact WHERE invitation_id = %s",
                    (invitation_id,)).fetchone()
        return (r[0], r[1]) if r else None

    def invitations_pour(self, contacts: set[str]) -> list[tuple[str, str]]:
        return [(a, b) for a, b in self._q(
            "SELECT invitation_id::text, tontine_id::text FROM invitation_contact WHERE contact = ANY(%s)",
            (list(contacts),))]

    # -- notifications (boîte d'envoi) -------------------------------------------
    def notifier(self, n: Notification):
        self._q("INSERT INTO notification (cle, destinataire, modele, params) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (cle) DO NOTHING", (n.cle, n.destinataire, n.modele, json.dumps(n.params)))

    def notifications_a_envoyer(self, limite=100) -> list[tuple]:
        # Pas de « FOR UPDATE » : il exige le droit UPDATE, que le rôle applicatif n'a pas
        # (tables en ajout seul ; bogue trouvé par le test de bout en bout). Les envois
        # sont sérialisés par un verrou consultatif de transaction.
        self.verrouiller("boite-d-envoi")
        return list(self._q(
            "SELECT n.id, n.destinataire, n.modele, n.params FROM notification n "
            "WHERE NOT EXISTS (SELECT 1 FROM notification_envoyee e WHERE e.notification_id = n.id) "
            "ORDER BY n.id LIMIT %s", (limite,)))

    def marquer_envoyee(self, notification_id: int, message_id: str):
        self._q("INSERT INTO notification_envoyee (notification_id, message_id) VALUES (%s, %s) "
                "ON CONFLICT DO NOTHING", (notification_id, message_id))

    # -- autorisation ------------------------------------------------------------
    def journaliser_decision(self, principal, action, ressource, decision, motif):
        self._q("INSERT INTO decision_autorisation (principal, action, ressource, decision, motif) "
                "VALUES (%s, %s, %s, %s, %s)", (principal, action, ressource, decision, motif))


def date_iso(s: str) -> date:
    return date.fromisoformat(s)
