"""Lambda « notifications » : vide la boîte d'envoi (SMS par SNS, e-mail par SES).

Garantie : chaque notification (clé unique) est envoyée AU MOINS une fois.
Si la Lambda meurt entre l'envoi et l'enregistrement de `notification_envoyee`,
le SMS peut partir deux fois : limite assumée (docs/03-menaces.md), un SMS
en double est gênant mais ne touche pas à l'argent.
"""
from __future__ import annotations

import os

from ..core.messages import rendre
from ..infra import db
from ..infra.config import client, journaliser


def handler(evenement, contexte):
    envoyees = 0
    with db.transaction() as depot:
        for nid, dest, modele, params in depot.notifications_a_envoyer():
            genre, ident = dest.split(":", 1)
            if genre == "user":
                p = depot.personne(ident)
                if not p:
                    continue
                texte = rendre(modele, p["langue"], {"nom": p["nom"], **params})
                mid = client("sns").publish(PhoneNumber=p["telephone"], Message=texte)["MessageId"]
            else:
                inv = depot.invitation(ident)
                if not inv:
                    continue
                contact = inv[1]
                texte = rendre(modele, "mg", {"nom": "", **params}) + "\n\n" + rendre(modele, "fr", {"nom": "", **params})
                if contact.startswith("+"):
                    mid = client("sns").publish(PhoneNumber=contact, Message=texte)["MessageId"]
                else:
                    mid = client("ses").send_email(
                        Source=os.environ["EMAIL_EXPEDITEUR"], Destination={"ToAddresses": [contact]},
                        Message={"Subject": {"Data": "Akandray"}, "Body": {"Text": {"Data": texte}}})["MessageId"]
            depot.marquer_envoyee(nid, mid)
            journaliser(type="notification_envoyee", notification_id=nid, modele=modele)
            envoyees += 1
    return {"envoyees": envoyees}
