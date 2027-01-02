"""Le vérificateur de traces n'est pas vide de sens : chaque formule détecte une trace qui la viole."""
import json
import os
import sys

RACINE = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(RACINE, "scripts"))
import verifier_traces as V  # noqa: E402

from akandray.core.canon import canonique  # noqa: E402
from akandray.core.chaine import GENESE, empreinte  # noqa: E402

CH = "tontine:00000000-0000-0000-0000-000000000001"


def trace(evs, chaine=CH):
    rows, prec = [], GENESE
    for i, (t, d) in enumerate(evs):
        c = canonique(d)
        h = empreinte(prec, i + 1, chaine, t, c)
        rows.append((chaine, i + 1, t, c, prec, h, 1000 + i))
        prec = h
    return rows


BASE = [("creation", {"nb_membres": 5}), ("admission", {"membre": "a"}),
        ("declaration", {"declaration_id": "d1", "membre": "a", "reference": "R1", "at": 0}),
        ("credit", {"declaration_id": "d1", "membre": "a", "reference": "R1", "montant": 100, "tour": 1, "at": 1}),
        *(("tirage", {"tour": k, "beneficiaire": b}) for k, b in enumerate("abcde", 1)),
        ("ordre_versement", {"tour": 1, "beneficiaire": "a", "brut": 100, "frais": 5, "net": 95})]


def test_trace_correcte():
    assert V.verifier(trace(BASE)) == []


def test_F5_double_credit_detecte():
    t = BASE[:4] + [("declaration", {"declaration_id": "d2", "membre": "a", "reference": "R1", "at": 2}),
                    ("credit", {"declaration_id": "d2", "membre": "a", "reference": "R1", "montant": 100, "tour": 1})]
    assert any(e.startswith("F5") for e in V.verifier(trace(t)))


def test_F7_credit_sans_declaration_detecte():
    t = BASE[:2] + [("credit", {"declaration_id": "dX", "membre": "a", "reference": "R9", "montant": 5, "tour": 1})]
    assert any(e.startswith("F7") for e in V.verifier(trace(t)))


def test_F7_credit_au_second_declarant_detecte():
    t = BASE[:2] + [("declaration", {"declaration_id": "d0", "membre": "b", "reference": "R1", "at": 0})] + BASE[2:]
    assert any("antérieure" in e for e in V.verifier(trace(t)))
    # ... sauf si la première déclaration a été abandonnée avant
    t.insert(3, ("rejet", {"declaration_id": "d0", "motif": "non_confirme", "provisoire": False}))
    assert V.verifier(trace(t)) == []


def test_F3_frais_faux_detectes():
    t = BASE[:4] + [("ordre_versement", {"tour": 1, "beneficiaire": "a", "brut": 100, "frais": 4, "net": 96})]
    assert any(e.startswith("F3") for e in V.verifier(trace(t)))


def test_F2_argent_disparu_detecte():
    t = BASE[:4] + [("ordre_versement", {"tour": 1, "beneficiaire": "a", "brut": 90, "frais": 4, "net": 86})]
    assert any(e.startswith("F2") for e in V.verifier(trace(t)))


def test_F13_falsification_detectee():
    rows = trace(BASE)
    r = list(rows[3])
    r[3] = r[3].replace("100", "10")
    rows[3] = tuple(r)
    assert any(e.startswith("F13") for e in V.verifier(rows))


def test_F16_appel_vola_sans_declaration_detecte():
    assert any(e.startswith("F16") for e in V.verifier(trace(BASE), [{"reference": "R7", "instant": 5000}]))


def test_F6_bornee_detectee():
    t = BASE[:3]
    assert any(e.startswith("F6") for e in V.verifier(trace(t), maintenant=31 * 86400))


def test_F8_versement_hors_de_l_ordre_detecte():
    t = BASE[:-1] + [("ordre_versement", {**BASE[-1][1], "beneficiaire": "b"})]
    assert any("hors de l'ordre" in e for e in V.verifier(trace(t)))
    assert any("hors de l'ordre" in e for e in V.verifier(trace(BASE[:4] + BASE[-1:])))    # aucun ordre tiré


def test_F8_ordre_incomplet_ou_retire_apres_versement_detecte():
    assert any("incomplet" in e for e in V.verifier(trace(BASE[:-2] + BASE[-1:])))
    assert any("incomplet" in e for e in V.verifier(trace(BASE[:-2] + [BASE[-1], BASE[-2]])))
