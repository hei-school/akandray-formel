"""F11 — non-interférence du flux public (séance 5) : test par PAIRES d'exécutions.

  ∀ s1, s2, k.  pub(s1) = pub(s2)  →  flux(s1, k) = flux(s2, k)

On fabrique s2 à partir de s1 en changeant TOUT ce qui est secret (identifiants
des membres et des tontines, noms, références) par une bijection aléatoire :
pub(s1) = pub(s2) par construction. La sortie doit être identique octet pour
octet. Un second test vérifie qu'aucun secret n'apparaît dans la sortie, et un
troisième que les pseudonymes changent avec la clé de session.
"""
import json
import uuid

from hypothesis import given, strategies as st

from akandray.core.pseudonymes import flux_anonyme

TYPES = ["creation", "admission", "demarrage", "credit", "tirage", "ordre_versement", "frais", "retard",
         "declaration", "rejet", "versement_execute", "terminaison"]


@st.composite
def mondes(draw):
    nt = draw(st.integers(1, 4))
    tontines = [str(uuid.UUID(int=draw(st.integers(1, 2**64)))) for _ in range(nt)]
    personnes = [str(uuid.UUID(int=draw(st.integers(1, 2**64)))) for _ in range(6)]
    evs = []
    t = 1_780_000_000
    for _ in range(draw(st.integers(1, 40))):
        tid = draw(st.sampled_from(tontines))
        typ = draw(st.sampled_from(TYPES))
        p = draw(st.sampled_from(personnes))
        d = {"membre": p, "beneficiaire": p, "montant": draw(st.integers(1, 10**6)), "tour": draw(st.integers(1, 10)),
             "net": draw(st.integers(0, 10**6)), "nb_membres": 5, "montant_min": 5000,
             # Secrets MARQUÉS (« § ») : un nom secret tiré au hasard pouvait coïncider avec un mot
             # légitime de la sortie (« mavo », couleur de pseudonyme) et faire échouer l'oracle
             # sans aucune fuite (trouvé en séance 2). Seul un secret marqué prouve une fuite.
             "nom": "§" + draw(st.text(max_size=10)), "reference": "§" + draw(st.text(max_size=10)),
             "tontine_id": tid}
        t += draw(st.integers(0, 3 * 86400))
        evs.append((tid, typ, d, t))
    return evs


def renommer(evs, graine):
    """Bijection sur tous les identifiants + changement de tous les champs secrets."""
    table = {}

    def f(x):
        if x not in table:
            table[x] = str(uuid.UUID(int=(hash((graine, x)) % 2**120) + len(table) + 1))
        return table[x]

    sortie = []
    for tid, typ, d, t in evs:
        d2 = dict(d, membre=f(d["membre"]), beneficiaire=f(d["beneficiaire"]), tontine_id=f(tid),
                  nom="SECRET-" + str(graine), reference="REF-" + str(graine))
        sortie.append((f(tid), typ, d2, t))
    return sortie


@given(mondes(), st.integers(), st.binary(min_size=16, max_size=32))
def test_F11_paires_d_executions(evs, graine, cle):
    assert flux_anonyme(evs, cle) == flux_anonyme(renommer(evs, graine), cle)


@given(mondes(), st.binary(min_size=16, max_size=32))
def test_aucun_secret_dans_la_sortie(evs, cle):
    texte = json.dumps(flux_anonyme(evs, cle), ensure_ascii=False)
    for tid, _, d, _ in evs:
        assert tid not in texte and d["membre"] not in texte
        assert d["nom"] not in texte and d["reference"] not in texte
    assert "§" not in texte
    for e in flux_anonyme(evs, cle):
        assert e["type"] not in ("retard", "declaration", "rejet")   # rien d'humiliant ni de privé


def test_pseudonymes_recalcules_a_chaque_connexion():
    evs = [("t1", "creation", {"nb_membres": 5, "montant_min": 1000}, 1_780_000_000),
           ("t1", "admission", {"membre": "u1"}, 1_780_000_000)]
    a = flux_anonyme(evs, b"k" * 16)
    b = flux_anonyme(evs, b"j" * 16)
    assert a[0]["tontine"] != b[0]["tontine"]
    assert a == flux_anonyme(evs, b"k" * 16)


@given(mondes(), st.binary(min_size=16, max_size=32))
def test_pseudonymes_distincts_dans_une_session(evs, cle):
    from akandray.core.pseudonymes import projection_publique
    f = flux_anonyme(evs, cle)
    p = projection_publique(evs)
    # bijection rang <-> pseudonyme : deux tontines distinctes n'ont jamais le même pseudonyme
    paires = {(a["tontine"], b["tontine"]) for a, b in zip(p, f)}
    assert len({r for r, _ in paires}) == len({n for _, n in paires}) == len(paires)
