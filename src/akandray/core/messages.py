"""Textes des SMS, en français et en malgache.

Classement (grille) : exigence floue (« ton poli et bienveillant », « personne ne
doit se sentir humilié ») => exemples + REVUE HUMAINE. Les tests
(tests/unit/test_messages.py) ne vérifient que ce qui est vérifiable : tous
les modèles existent dans les deux langues, aucun paramètre ne manque, aucun
mot de la liste des termes humiliants n'apparaît, et la longueur reste
raisonnable pour un SMS. La traduction malgache DOIT être relue par un
locuteur natif avant mise en production.
"""
from __future__ import annotations

MODELES = {
    "fr": {
        "rappel": "Akandray : bonjour {nom}, petit rappel amical : la cotisation de « {tontine} » est attendue "
                  "d'ici le {date} (minimum {montant_min} Ar). Merci et bonne journée !",
        "rappel_a_jour": "Akandray : bonjour {nom}, la date limite de « {tontine} » est le {date}. "
                         "Votre cotisation est déjà bien reçue, merci !",
        "paiement_confirme": "Akandray : votre cotisation de {montant} Ar pour « {tontine} » est bien confirmée. "
                             "Merci {nom} !",
        "paiement_non_confirme": "Akandray : bonjour {nom}, nous n'arrivons pas encore à confirmer le paiement "
                                 "{reference} pour « {tontine} ». Vous pouvez vérifier la référence dans "
                                 "l'application. Nous restons à votre écoute.",
        "retard": "Akandray : bonjour {nom}, nous n'avons pas encore reçu votre cotisation pour « {tontine} » "
                  "(échéance du {date}). Cela peut arriver à tout le monde : vous pourrez régulariser avec la "
                  "prochaine cotisation, en ajoutant {manque} Ar. Merci de votre confiance.",
        "tire_au_sort": "Akandray : bonne nouvelle {nom} ! Vous recevez la cagnotte de « {tontine} » pour ce tour : "
                        "{net} Ar, envoyés par Orange Money depuis le numéro d'Akandray. Pensez à confirmer la "
                        "réception dans l'application.",
        "invitation": "Akandray : vous êtes invité(e) à rejoindre la tontine « {tontine} » ({nb_membres} membres). "
                      "Inscrivez-vous sur l'application Akandray pour répondre.",
    },
    "mg": {
        "rappel": "Akandray: Manao ahoana {nom}. Fampahatsiahivana kely: ny anjara ho an'ny « {tontine} » dia "
                  "andrasana alohan'ny {date} (farafahakeliny {montant_min} Ar). Misaotra!",
        "rappel_a_jour": "Akandray: Manao ahoana {nom}. Ny daty farany ho an'ny « {tontine} » dia ny {date}. "
                         "Efa voaray ny anjaranao, misaotra!",
        "paiement_confirme": "Akandray: Voamarina ny anjaranao {montant} Ar ho an'ny « {tontine} ». "
                             "Misaotra betsaka {nom}!",
        "paiement_non_confirme": "Akandray: Manao ahoana {nom}. Mbola tsy voamarinay ny fandoavana {reference} "
                                 "ho an'ny « {tontine} ». Azonao jerena ao amin'ny fampiharana ny laharana. "
                                 "Vonona hanampy anao foana izahay.",
        "retard": "Akandray: Manao ahoana {nom}. Mbola tsy voaray ny anjaranao ho an'ny « {tontine} » "
                  "(daty farany {date}). Mety mitranga amin'ny rehetra izany: azonao atao ny manonitra "
                  "miaraka amin'ny anjara manaraka, manampy {manque} Ar. Misaotra amin'ny fitokisanao.",
        "tire_au_sort": "Akandray: Vaovao tsara {nom}! Ianao no mahazo ny vola iombonana amin'ny « {tontine} » "
                        "amin'ity fihodinana ity: {net} Ar, alefa amin'ny Orange Money avy amin'ny laharan'i Akandray. "
                        "Aza adino ny manamarina ny fahazoana ao amin'ny fampiharana.",
        "invitation": "Akandray: Nasaina hiditra ao amin'ny akandray « {tontine} » ({nb_membres} mpikambana) "
                      "ianao. Misoratra anarana amin'ny fampiharana Akandray mba hamaly.",
    },
}

TERMES_INTERDITS = ["dette", "mauvais payeur", "sanction", "pénalité", "exclu", "honte", "défaut",
                    "trosa", "sazy", "henatra"]


def rendre(modele: str, langue: str, params: dict) -> str:
    langue = langue if langue in MODELES else "fr"
    return MODELES[langue][modele].format(**params)
