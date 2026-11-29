"""Séance 10 — règles d'accès Cedar.

1. La politique de production est équivalente à φ (preuve par exhaustion).
2. Tout ÉLARGISSEMENT (ou restriction) de droit est rejeté : c'est ce que la CI vérifie.
3. Une politique qui refuse tout est rejetée (on exige l'équivalence, pas l'implication).
4. Le contrôle de fragment refuse de conclure sur une politique qu'il ne sait pas énumérer.
5. Test différentiel sur des graphes d'entités CONCRETS aléatoires : moteur Cedar vs φ.
"""
import os
import sys

import cedarpy
import pytest
from hypothesis import given, strategies as st

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RACINE, "models", "cedar"))
import equivalence as EQ  # noqa: E402

PROD = open(EQ.PRODUCTION).read()


def test_production_equivalente_a_phi():
    assert EQ.valider_schema(PROD) == []
    assert EQ.verifier_fragment(PROD) == []
    assert EQ.comparer(PROD) == []


ELARGISSEMENTS = {
    "admin voit les tontines en clair": PROD + '\npermit (principal, action == Action::"voir_tontine", resource) '
                                               'when { principal.admin };',
    "trésorier voit sans être membre": PROD + '\npermit (principal, action == Action::"voir_tontine", resource) '
                                              'when { principal == resource.tresorier };',
    "paramètres modifiables par le trésorier": PROD.replace(
        'Action::"modifier_parametres", ', '') + '\npermit (principal, action == Action::"modifier_parametres", '
                                                 'resource) when { principal == resource.tresorier };',
    "admission sans acceptation": PROD.replace('unless { resource.reponse == "acceptee" }', 'unless { true }'),
    "un membre admet": PROD.replace('when { principal == resource.tontine.tresorier }',
                                    'when { resource.tontine.membres.contains(principal) }'),
    "cotiser avant le démarrage": PROD.replace('unless { resource.statut == "active" }',
                                               'unless { resource.statut != "terminee" }'),
    "retrait de membre": PROD.replace('Action::"retirer_membre",\n', '') +
                          '\npermit (principal, action == Action::"retirer_membre", resource);',
}


@pytest.mark.parametrize("nom", sorted(ELARGISSEMENTS))
def test_elargissement_de_droit_rejete(nom):
    texte = ELARGISSEMENTS[nom]
    assert EQ.verifier_fragment(texte) == []
    assert EQ.comparer(texte), f"l'élargissement « {nom} » n'a pas été détecté"


def test_refuser_tout_ne_satisfait_pas_la_specification():
    texte = 'forbid (principal, action, resource);\n' + PROD
    assert EQ.comparer(texte)


@pytest.mark.parametrize("texte", [
    'permit (principal, action == Action::"voir_tontine", resource) when { resource has statut };',
    'permit (principal, action == Action::"voir_tontine", resource) when { resource.statut like "act*" };',
    'permit (principal, action == Action::"voir_tontine", resource) when { resource.statut == "fermee" };',
    'permit (principal == Utilisateur::"alice", action, resource);',
    'permit (principal, action, resource) when { context.heure == "nuit" };',
])
def test_hors_fragment_pas_de_conclusion(texte):
    assert EQ.verifier_fragment(texte) != []


# ---------------------------------------------------------------------------
# Test différentiel sur des entités concrètes (valide le passage concret -> abstrait)
# ---------------------------------------------------------------------------

@st.composite
def requetes_concretes(draw):
    users = [f"u{i}" for i in range(draw(st.integers(2, 6)))]
    p = draw(st.sampled_from(users))
    membres = draw(st.sets(st.sampled_from(users)))
    tres = draw(st.sampled_from(users))
    statut = draw(st.sampled_from(EQ.STATUTS))
    admins = draw(st.sets(st.sampled_from(users)))
    typ = draw(st.sampled_from(sorted(EQ.ACTIONS)))
    a = draw(st.sampled_from(EQ.ACTIONS[typ]))
    invite = draw(st.sampled_from(users))
    reponse = draw(st.sampled_from(EQ.REPONSES))
    benef = draw(st.sampled_from(users))
    return users, p, membres, tres, statut, admins, typ, a, invite, reponse, benef


@given(requetes_concretes())
def test_differentiel_cedar_contre_phi(req):
    users, p, membres, tres, statut, admins, typ, a, invite, reponse, benef = req
    U = lambda u: {"type": "Utilisateur", "id": u}  # noqa: E731
    T = {"type": "Tontine", "id": "t"}
    es = [{"uid": U(u), "attrs": {"admin": u in admins}, "parents": []} for u in users]
    es.append({"uid": T, "attrs": {"tresorier": U(tres), "membres": [U(m) for m in membres], "statut": statut},
               "parents": []})
    es.append({"uid": {"type": "Plateforme", "id": "akandray"}, "attrs": {}, "parents": []})
    r = {"Tontine": T, "Plateforme": {"type": "Plateforme", "id": "akandray"},
         "Invitation": {"type": "Invitation", "id": "i"}, "Versement": {"type": "Versement", "id": "v"},
         "Remboursement": {"type": "Remboursement", "id": "rb"}}[typ]
    es.append({"uid": {"type": "Invitation", "id": "i"}, "attrs": {"tontine": T, "invite": U(invite),
                                                                   "reponse": reponse}, "parents": []})
    es.append({"uid": {"type": "Versement", "id": "v"}, "attrs": {"tontine": T, "beneficiaire": U(benef)},
               "parents": []})
    es.append({"uid": {"type": "Remboursement", "id": "rb"}, "attrs": {"tontine": T}, "parents": []})
    v = dict(membre=p in membres, tresorier=p == tres, admin=p in admins, statut=statut, invite=p == invite,
             reponse=reponse, beneficiaire=p == benef)
    res = cedarpy.is_authorized({"principal": U(p), "action": {"type": "Action", "id": a}, "resource": r,
                                 "context": {}}, PROD, es, schema=EQ.SCHEMA)
    assert (res.decision == cedarpy.Decision.Allow) == EQ.phi(a, v)
