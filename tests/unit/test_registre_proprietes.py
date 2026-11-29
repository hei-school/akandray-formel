"""Propriétés F1, F2, F3, F5 testées sur le code EXTRAIT de Dafny.

Pourquoi tester du code prouvé ? Parce que la preuve porte sur le source Dafny,
alors que ce qui s'exécute est le Python produit par un compilateur non
vérifié, appelé par un adaptateur écrit à la main (registre.py). Les oracles
ci-dessous sont écrits directement à partir des formules de
docs/01-specification.md, SANS appeler les fonctions Dafny (sinon on
testerait le code contre lui-même).
"""
import uuid
from collections import Counter

from hypothesis import given, strategies as st
from hypothesis.stateful import RuleBasedStateMachine, invariant, precondition, rule, initialize

from akandray.core.registre import Registre, RegistreInvalide, nat_vers_ref, ref_vers_nat, uid_vers_nat, nat_vers_uid

import pytest

refs = st.text(alphabet="ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789.-", min_size=6, max_size=20)


# ---- Oracles (traductions directes des formules) ---------------------------

def oracle_frais(brut: int, n: int) -> int:
    # F3 : frais = ⌊brut · N / 100⌋
    return (brut * n) // 100


def oracle_conservation(R: Registre) -> bool:
    # F2 : Σ crédits = Σ (net + frais) des versements + Σ crédits du tour ouvert
    total = sum(c.montant for c in R.credits)
    verse = sum(v.net + v.frais for v in R.versements)
    ouvert = len(R.versements) + 1
    en_cours = sum(c.montant for c in R.credits if c.tour == ouvert)
    return total == verse + en_cours


def oracle_affectation_unique(R: Registre) -> bool:
    # F2c : chaque crédit est dans exactement une cagnotte (celle de son tour)
    for v in R.versements:
        if v.brut != sum(c.montant for c in R.credits if c.tour == v.tour):
            return False
    return all(1 <= c.tour <= len(R.versements) + 1 for c in R.credits)


# ---- Encodages --------------------------------------------------------------

@given(refs, refs)
def test_encodage_reference_injectif(a, b):
    assert nat_vers_ref(ref_vers_nat(a)) == a
    assert (ref_vers_nat(a) == ref_vers_nat(b)) == (a == b)


@given(st.uuids(), st.uuids())
def test_encodage_uid_injectif(a, b):
    assert nat_vers_uid(uid_vers_nat(str(a))) == str(a)
    assert (uid_vers_nat(str(a)) == uid_vers_nat(str(b))) == (a == b)


@given(st.integers(min_value=0, max_value=10**12), st.integers(min_value=5, max_value=10))
def test_F3_frais(brut, n):
    R = Registre(n, [str(uuid.uuid4()) for _ in range(n)])
    f = R.frais(brut)
    assert f == oracle_frais(brut, n)
    assert f * 100 <= brut * n < (f + 1) * 100


# ---- Machine à états : suites aléatoires d'opérations -----------------------

class MachineRegistre(RuleBasedStateMachine):
    @initialize(n=st.integers(min_value=5, max_value=10))
    def demarrer(self, n):
        self.n = n
        self.membres = [str(uuid.uuid4()) for _ in range(n)]
        self.R = Registre(n, self.membres)
        self.refs_creditees: list[str] = []

    @rule(m=st.integers(min_value=0, max_value=9), montant=st.integers(min_value=1, max_value=500_000),
          ref=refs, t=st.integers(min_value=0, max_value=10**9))
    def crediter(self, m, montant, ref, t):
        membre = self.membres[m % self.n]
        avant = sum(c.montant for c in self.R.credits)
        deja = ref in self.refs_creditees
        self.R, c = self.R.crediter(ref, membre, montant, t)
        apres = sum(c.montant for c in self.R.credits)
        if deja:
            assert c is None and apres == avant            # F5 : idempotence
        else:
            assert c is not None and apres == avant + montant
            assert c.tour == len(self.R.versements) + 1    # affecté au tour ouvert
            self.refs_creditees.append(ref)

    @precondition(lambda self: self.refs_creditees)
    @rule(i=st.integers(min_value=0), m=st.integers(min_value=0, max_value=9),
          montant=st.integers(min_value=1, max_value=10**6))
    def rejouer_credit(self, i, m, montant):
        # Un attaquant rejoue une référence déjà créditée, avec un autre membre et un autre montant.
        ref = self.refs_creditees[i % len(self.refs_creditees)]
        avant = self.R.credits
        self.R, c = self.R.crediter(ref, self.membres[m % self.n], montant, 0)
        assert c is None and self.R.credits == avant

    @precondition(lambda self: len(self.R.versements) < self.n)
    @rule(graine=st.integers(min_value=0, max_value=2**512))
    def verser(self, graine):
        deja = {v.beneficiaire for v in self.R.versements}
        tour = len(self.R.versements) + 1
        brut_attendu = sum(c.montant for c in self.R.credits if c.tour == tour)
        self.R, v = self.R.verser(graine)
        assert v.tour == tour
        assert v.beneficiaire in self.membres and v.beneficiaire not in deja    # F8
        assert v.brut == brut_attendu
        assert v.frais == oracle_frais(v.brut, self.n) and v.net + v.frais == v.brut  # F3

    @precondition(lambda self: len(self.R.versements) == self.n)
    @rule(graine=st.integers(min_value=0))
    def verser_apres_fin(self, graine):
        with pytest.raises(RegistreInvalide):
            self.R.verser(graine)

    @rule(m=st.integers(min_value=0, max_value=9))
    def crediter_non_membre(self, m):
        with pytest.raises(RegistreInvalide):
            self.R.crediter("REFINTRUS" + str(m), str(uuid.uuid4()), 1000, 0)

    @invariant()
    def valide(self):
        assert self.R.est_valide()

    @invariant()
    def conservation(self):
        assert oracle_conservation(self.R)
        assert oracle_affectation_unique(self.R)

    @invariant()
    def personne_ne_recoit_deux_fois(self):
        c = Counter(v.beneficiaire for v in self.R.versements)
        assert all(x == 1 for x in c.values())

    @invariant()
    def equite_a_la_fin(self):
        # F1 : ∀m ∈ Membres. |{t : bén(t) = m}| = 1  (quand les N tours sont passés)
        if len(self.R.versements) == self.n:
            c = Counter(v.beneficiaire for v in self.R.versements)
            assert all(c[m] == 1 for m in self.membres) and set(c) == set(self.membres)
            dus = self.R.remboursements_dus()
            assert sum(c.montant for c in self.R.credits) == \
                sum(v.net + v.frais for v in self.R.versements) + sum(c.montant for c in dus)


TestMachineRegistre = MachineRegistre.TestCase


@given(st.lists(st.tuples(st.integers(0, 4), st.integers(1, 100_000), st.integers(0, 100)), max_size=30),
       st.integers(0, 4), st.integers(0, 100), st.integers(1, 50_000))
def test_F4_retard_oracle(paiements, m, d, mini):
    """F4 : retard(m,k) ↔ Σ_{c ∈ crédits(m), payé_le(c) ≤ d} montant(c) < k·min."""
    membres = [str(uuid.UUID(int=i + 1)) for i in range(5)]
    R = Registre(5, membres)
    for i, (qui, montant, t) in enumerate(paiements):
        R, _ = R.crediter(f"REF{i:06d}", membres[qui], montant, t)
    for k in range(1, 6):
        paye = sum(c.montant for c in R.credits if c.membre == membres[m] and c.paye_le <= d)
        assert R.en_retard(membres[m], k, d, mini) == (paye < k * mini)
        assert R.manque(membres[m], k, d, mini) == max(0, k * mini - paye)
