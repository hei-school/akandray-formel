// Akandray — module de calcul (partie I du cours, séance 3).
//
// Ce fichier est la TRADUCTION en Dafny des formules F1 à F5 de
// docs/01-specification.md. Chaque prédicat ou lemme cite la formule qu'il
// traduit. L'humain relit la correspondance formule <-> Dafny ; Dafny
// vérifie que le code respecte la traduction.
//
// Ce qui est prouvé ici (sous les hypothèses de docs/02-hypotheses.md) :
//   F1  équité des tours        : chaque membre reçoit la cagnotte exactement une fois
//   F2  conservation de l'argent : crédits = versements bruts + cagnotte ouverte
//   F3  frais                    : frais = floor(brut * N / 100), net + frais = brut
//   F4  impayés                  : définition du retard + régularisation
//   F5  idempotence du crédit    : créditer deux fois la même référence ne change rien
//
// Les fonctions exportées (TryCredit, TryPayout, ...) sont TOTALES : elles
// vérifient elles-mêmes leurs préconditions et renvoient None sinon. C'est
// nécessaire car le code Python généré par `dafny translate py` ne vérifie
// AUCUNE précondition à l'exécution (le compilateur n'est pas vérifié, et
// l'appelant Python n'est pas prouvé).

module Akandray {

  datatype Option<T> = None | Some(value: T)

  // ------------------------------------------------------------------
  // Suites sans doublon
  // ------------------------------------------------------------------

  predicate Distinct<T(==)>(s: seq<T>) {
    forall i, j :: 0 <= i < |s| && 0 <= j < |s| && i != j ==> s[i] != s[j]
  }

  function Count<T(==)>(s: seq<T>, x: T): nat {
    if |s| == 0 then 0 else Count(s[..|s|-1], x) + (if s[|s|-1] == x then 1 else 0)
  }

  lemma CountZeroIfAbsent<T>(s: seq<T>, x: T)
    requires x !in s
    ensures Count(s, x) == 0
  {
    if |s| > 0 {
      var p := s[..|s|-1];
      assert forall i :: 0 <= i < |p| ==> p[i] == s[i] && p[i] != x;
      CountZeroIfAbsent(p, x);
    }
  }

  lemma CountOneIfDistinctAndPresent<T>(s: seq<T>, x: T)
    requires Distinct(s) && x in s
    ensures Count(s, x) == 1
  {
    var p := s[..|s|-1];
    assert Distinct(p);
    if s[|s|-1] == x {
      assert forall i :: 0 <= i < |p| ==> p[i] == s[i] && p[i] != x;
      CountZeroIfAbsent(p, x);
    } else {
      assert x in p by { var i :| 0 <= i < |s| && s[i] == x; assert i != |s|-1; assert p[i] == x; }
      CountOneIfDistinctAndPresent(p, x);
    }
  }

  lemma DistinctSetCard<T>(s: seq<T>)
    requires Distinct(s)
    ensures |set x: T | x in s| == |s|
  {
    if |s| > 0 {
      var p := s[..|s|-1];
      assert Distinct(p);
      DistinctSetCard(p);
      var last := s[|s|-1];
      assert forall i :: 0 <= i < |p| ==> p[i] == s[i] && p[i] != last;
      assert (set x: T | x in s) == (set x: T | x in p) + {last} by {
        forall x | x in s ensures x in p || x == last {
          var i :| 0 <= i < |s| && s[i] == x;
          if i < |s|-1 { assert p[i] == x; }
        }
      }
    }
  }

  lemma SubsetCard<T>(A: set<T>, B: set<T>)
    requires A <= B
    ensures |A| <= |B|
    decreases |B|
  {
    if A != {} {
      var x :| x in A;
      SubsetCard(A - {x}, B - {x});
    }
  }

  // ------------------------------------------------------------------
  // F3 — Frais : pourcentage = nombre de membres N, quelle que soit la durée entre échéances
  // 2..20 est le domaine PROUVÉ ; la plage proposée aux membres (3..10 par défaut) est un
  // réglage de déploiement, toujours inclus dans ce domaine (src/akandray/core/tontine.py).
  // ------------------------------------------------------------------

  predicate ValidN(n: int) { 2 <= n <= 20 }

  function Fee(gross: nat, n: nat): nat
    requires ValidN(n)
  {
    gross * n / 100
  }

  // F3 : 100·frais <= N·brut < 100·(frais+1)   et   frais <= brut
  lemma FeeBounds(gross: nat, n: nat)
    requires ValidN(n)
    ensures Fee(gross, n) * 100 <= gross * n < (Fee(gross, n) + 1) * 100
    ensures Fee(gross, n) <= gross
  {
    var f := gross * n / 100;
    assert gross * n <= gross * 20 by { assert n <= 20; }
    assert f * 100 <= gross * n;
    assert f * 100 <= gross * 100;
  }

  // ------------------------------------------------------------------
  // Registre d'une tontine
  // ------------------------------------------------------------------

  // ref    : référence Orange Money encodée de façon injective en entier
  // member : identifiant du membre (UUID encodé en entier)
  // amount : montant en ariary confirmé par Vola
  // round  : tour auquel le crédit est affecté (1..N), N+1 = après la fin (à rembourser)
  // paidAt : instant du paiement Orange (secondes epoch), sert aux retards (F4)
  datatype Credit = Credit(ref: nat, member: nat, amount: nat, round: nat, paidAt: int)

  datatype Payout = Payout(round: nat, beneficiary: nat, gross: nat, fee: nat, net: nat)

  datatype Ledger = Ledger(n: nat, members: seq<nat>, credits: seq<Credit>, payouts: seq<Payout>)

  function SumAmounts(cs: seq<Credit>): nat {
    if |cs| == 0 then 0 else SumAmounts(cs[..|cs|-1]) + cs[|cs|-1].amount
  }

  // brut(T, k) = somme des crédits affectés au tour k
  function Pot(cs: seq<Credit>, k: nat): nat {
    if |cs| == 0 then 0
    else Pot(cs[..|cs|-1], k) + (if cs[|cs|-1].round == k then cs[|cs|-1].amount else 0)
  }

  function SumGross(ps: seq<Payout>): nat {
    if |ps| == 0 then 0 else SumGross(ps[..|ps|-1]) + ps[|ps|-1].gross
  }

  function SumNetPlusFee(ps: seq<Payout>): nat {
    if |ps| == 0 then 0 else SumNetPlusFee(ps[..|ps|-1]) + ps[|ps|-1].net + ps[|ps|-1].fee
  }

  function Beneficiaries(ps: seq<Payout>): seq<nat> {
    if |ps| == 0 then [] else Beneficiaries(ps[..|ps|-1]) + [ps[|ps|-1].beneficiary]
  }

  lemma BeneficiariesIndex(ps: seq<Payout>)
    ensures |Beneficiaries(ps)| == |ps|
    ensures forall i :: 0 <= i < |ps| ==> Beneficiaries(ps)[i] == ps[i].beneficiary
  {
    if |ps| > 0 { BeneficiariesIndex(ps[..|ps|-1]); }
  }

  // Le tour ouvert : celui qui reçoit les nouveaux crédits.
  function OpenRound(L: Ledger): nat { |L.payouts| + 1 }

  predicate RefCredited(cs: seq<Credit>, ref: nat) {
    exists i :: 0 <= i < |cs| && cs[i].ref == ref
  }

  // Invariant du registre. Chaque conjonction est commentée par la formule
  // de la spécification qu'elle porte.
  predicate Valid(L: Ledger) {
    ValidN(L.n)
    && |L.members| == L.n
    && Distinct(L.members)
    && |L.payouts| <= L.n
    // tout crédit vient d'un membre et est affecté à un tour déjà ouvert
    && (forall i :: 0 <= i < |L.credits| ==>
          L.credits[i].member in L.members && 1 <= L.credits[i].round <= OpenRound(L))
    // F5 : une référence Orange n'est créditée qu'une fois
    && (forall i, j :: 0 <= i < |L.credits| && 0 <= j < |L.credits| && i != j ==>
          L.credits[i].ref != L.credits[j].ref)
    // F2/F3 : le versement du tour k porte exactement la cagnotte du tour k, moins les frais
    && (forall i :: 0 <= i < |L.payouts| ==>
          L.payouts[i].round == i + 1
          && L.payouts[i].gross == Pot(L.credits, i + 1)
          && L.payouts[i].fee == Fee(L.payouts[i].gross, L.n)
          && L.payouts[i].net + L.payouts[i].fee == L.payouts[i].gross
          && L.payouts[i].beneficiary in L.members)
    // F1 (partie sûreté) : personne ne reçoit deux fois
    && Distinct(Beneficiaries(L.payouts))
  }

  // ------------------------------------------------------------------
  // F2 — Conservation de l'argent
  // ------------------------------------------------------------------

  function SumPots(cs: seq<Credit>, m: nat): nat {
    if m == 0 then 0 else SumPots(cs, m - 1) + Pot(cs, m)
  }

  lemma SumPotsAppend(cs: seq<Credit>, c: Credit, m: nat)
    ensures SumPots(cs + [c], m) == SumPots(cs, m) + (if 1 <= c.round <= m then c.amount else 0)
  {
    var cs' := cs + [c];
    assert cs'[..|cs'|-1] == cs;
    if m > 0 { SumPotsAppend(cs, c, m - 1); }
  }

  lemma SumAmountsIsSumPots(cs: seq<Credit>, m: nat)
    requires forall i :: 0 <= i < |cs| ==> 1 <= cs[i].round <= m
    ensures SumAmounts(cs) == SumPots(cs, m)
  {
    if |cs| > 0 {
      var p := cs[..|cs|-1];
      SumAmountsIsSumPots(p, m);
      assert p + [cs[|cs|-1]] == cs;
      SumPotsAppend(p, cs[|cs|-1], m);
    } else {
      SumPotsZero(cs, m);
    }
  }

  lemma SumPotsZero(cs: seq<Credit>, m: nat)
    requires |cs| == 0
    ensures SumPots(cs, m) == 0
  {
    if m > 0 { SumPotsZero(cs, m - 1); }
  }

  lemma SumGrossIsSumPots(ps: seq<Payout>, cs: seq<Credit>)
    requires forall i :: 0 <= i < |ps| ==> ps[i].gross == Pot(cs, i + 1)
    ensures SumGross(ps) == SumPots(cs, |ps|)
  {
    if |ps| > 0 { SumGrossIsSumPots(ps[..|ps|-1], cs); }
  }

  lemma SumNetPlusFeeIsSumGross(ps: seq<Payout>)
    requires forall i :: 0 <= i < |ps| ==> ps[i].net + ps[i].fee == ps[i].gross
    ensures SumNetPlusFee(ps) == SumGross(ps)
  {
    if |ps| > 0 { SumNetPlusFeeIsSumGross(ps[..|ps|-1]); }
  }

  // THÉORÈME F2 : à tout état valide, l'argent crédité est exactement réparti
  // entre ce qui a été versé (net + frais) et la cagnotte du tour ouvert.
  // Rien n'est perdu, rien n'est compté deux fois.
  lemma Conservation(L: Ledger)
    requires Valid(L)
    ensures SumAmounts(L.credits) == SumNetPlusFee(L.payouts) + Pot(L.credits, OpenRound(L))
  {
    SumAmountsIsSumPots(L.credits, OpenRound(L));
    SumGrossIsSumPots(L.payouts, L.credits);
    SumNetPlusFeeIsSumGross(L.payouts);
  }

  // ------------------------------------------------------------------
  // Opérations (totales) : crédit d'une cotisation
  // ------------------------------------------------------------------

  lemma PotAppendOther(cs: seq<Credit>, c: Credit, k: nat)
    requires c.round != k
    ensures Pot(cs + [c], k) == Pot(cs, k)
  {
    var cs' := cs + [c];
    assert cs'[..|cs'|-1] == cs;
  }

  function CreditRound(L: Ledger): nat { OpenRound(L) }

  // Renvoie Some(L') si le crédit est accepté (ou déjà présent : idempotence),
  // None si le registre est invalide, si le payeur n'est pas membre ou si le montant est nul.
  function TryCredit(L: Ledger, ref: nat, member: nat, amount: nat, paidAt: int): Option<Ledger>
  {
    if !Valid(L) || member !in L.members || amount == 0 then None
    else if RefCredited(L.credits, ref) then Some(L)
    else Some(L.(credits := L.credits + [Credit(ref, member, amount, OpenRound(L), paidAt)]))
  }

  lemma TryCreditPreservesValid(L: Ledger, ref: nat, member: nat, amount: nat, paidAt: int)
    requires TryCredit(L, ref, member, amount, paidAt).Some?
    ensures Valid(TryCredit(L, ref, member, amount, paidAt).value)
  {
    if !RefCredited(L.credits, ref) {
      var c := Credit(ref, member, amount, OpenRound(L), paidAt);
      var L' := L.(credits := L.credits + [c]);
      forall i | 0 <= i < |L'.payouts| ensures L'.payouts[i].gross == Pot(L'.credits, i + 1) {
        PotAppendOther(L.credits, c, i + 1);
      }
    }
  }

  // F5 — Idempotence : appliquer deux fois le même crédit = l'appliquer une fois.
  lemma TryCreditIdempotent(L: Ledger, ref: nat, member: nat, amount: nat, paidAt: int)
    requires TryCredit(L, ref, member, amount, paidAt).Some?
    ensures var L1 := TryCredit(L, ref, member, amount, paidAt).value;
            TryCredit(L1, ref, member, amount, paidAt) == Some(L1)
  {
    var L1 := TryCredit(L, ref, member, amount, paidAt).value;
    TryCreditPreservesValid(L, ref, member, amount, paidAt);
    if !RefCredited(L.credits, ref) {
      assert L1.credits[|L1.credits|-1].ref == ref;
    }
  }

  // Un crédit rejoué avec d'autres données (montant falsifié...) ne change rien non plus.
  lemma TryCreditSameRefNoChange(L: Ledger, ref: nat, member: nat, amount: nat, paidAt: int,
                                 member2: nat, amount2: nat, paidAt2: int)
    requires TryCredit(L, ref, member, amount, paidAt).Some?
    requires member2 in L.members && amount2 > 0
    ensures var L1 := TryCredit(L, ref, member, amount, paidAt).value;
            TryCredit(L1, ref, member2, amount2, paidAt2) == Some(L1)
  {
    var L1 := TryCredit(L, ref, member, amount, paidAt).value;
    TryCreditPreservesValid(L, ref, member, amount, paidAt);
    if !RefCredited(L.credits, ref) {
      assert L1.credits[|L1.credits|-1].ref == ref;
    }
  }

  // Le montant total crédité augmente exactement du montant (ou de 0 si doublon).
  lemma TryCreditAddsAmount(L: Ledger, ref: nat, member: nat, amount: nat, paidAt: int)
    requires TryCredit(L, ref, member, amount, paidAt).Some?
    ensures var L1 := TryCredit(L, ref, member, amount, paidAt).value;
            SumAmounts(L1.credits) == SumAmounts(L.credits) + (if RefCredited(L.credits, ref) then 0 else amount)
  {
    if !RefCredited(L.credits, ref) {
      var L1 := TryCredit(L, ref, member, amount, paidAt).value;
      assert L1.credits[..|L1.credits|-1] == L.credits;
    }
  }

  // ------------------------------------------------------------------
  // F1 / F8 — Tirage du bénéficiaire et versement
  // ------------------------------------------------------------------

  // Membres qui n'ont pas encore reçu la cagnotte, dans l'ordre des membres.
  function Remaining(members: seq<nat>, done: seq<nat>): seq<nat> {
    if |members| == 0 then []
    else Remaining(members[..|members|-1], done)
         + (if members[|members|-1] in done then [] else [members[|members|-1]])
  }

  lemma RemainingSpec(members: seq<nat>, done: seq<nat>)
    ensures forall x :: x in Remaining(members, done) <==> (x in members && x !in done)
  {
    if |members| > 0 {
      RemainingSpec(members[..|members|-1], done);
      forall x | x in members ensures x in members[..|members|-1] || x == members[|members|-1] {
        var i :| 0 <= i < |members| && members[i] == x;
        if i < |members|-1 { assert members[..|members|-1][i] == x; }
      }
    }
  }

  // Pigeonhole : s'il y a moins de bénéficiaires que de membres, il reste quelqu'un.
  lemma RemainingNonEmpty(members: seq<nat>, done: seq<nat>)
    requires Distinct(members) && Distinct(done)
    requires forall x :: x in done ==> x in members
    requires |done| < |members|
    ensures |Remaining(members, done)| > 0
  {
    RemainingSpec(members, done);
    DistinctSetCard(members);
    DistinctSetCard(done);
    var M := set x: nat | x in members;
    var D := set x: nat | x in done;
    assert D <= M;
    // |M - D| = |M| - |M ∩ D| >= |M| - |D| > 0 : on exhibe un membre restant.
    SubsetCard(M * D, D);
    assert |M - D| == |M| - |M * D|;
    assert |M - D| > 0;
    var y :| y in M - D;
    assert y in Remaining(members, done);
  }

  // Index tiré : seed désigne le membre prévu par l'ordre des tours (voir F8), réduit modulo |restants|.
  function DrawIndex(seed: nat, count: nat): nat
    requires count > 0
  {
    seed % count
  }

  // Versement à la date limite du tour ouvert.
  function TryPayout(L: Ledger, seed: nat): Option<Ledger>
  {
    if !Valid(L) || |L.payouts| >= L.n then None
    else
      var rem := Remaining(L.members, Beneficiaries(L.payouts));
      if |rem| == 0 then None
      else
        var k := OpenRound(L);
        var gross := Pot(L.credits, k);
        var fee := Fee(gross, L.n);
        var b := rem[DrawIndex(seed, |rem|)];
        Some(L.(payouts := L.payouts + [Payout(k, b, gross, fee, gross - fee)]))
  }

  // Tant que la tontine n'est pas finie, le versement est toujours possible.
  lemma TryPayoutDefined(L: Ledger, seed: nat)
    requires Valid(L) && |L.payouts| < L.n
    ensures TryPayout(L, seed).Some?
  {
    BeneficiariesIndex(L.payouts);
    var bs := Beneficiaries(L.payouts);
    forall x | x in bs ensures x in L.members {
      var i :| 0 <= i < |bs| && bs[i] == x;
    }
    RemainingNonEmpty(L.members, bs);
  }

  lemma TryPayoutPreservesValid(L: Ledger, seed: nat)
    requires TryPayout(L, seed).Some?
    ensures Valid(TryPayout(L, seed).value)
  {
    var L' := TryPayout(L, seed).value;
    var bs := Beneficiaries(L.payouts);
    var rem := Remaining(L.members, bs);
    var b := rem[DrawIndex(seed, |rem|)];
    RemainingSpec(L.members, bs);
    assert b in rem;
    assert b in L.members && b !in bs;
    FeeBounds(Pot(L.credits, OpenRound(L)), L.n);
    assert L'.payouts[..|L'.payouts|-1] == L.payouts;
    assert Beneficiaries(L'.payouts) == bs + [b];
    var bs' := bs + [b];
    assert Distinct(bs') by {
      forall i, j | 0 <= i < |bs'| && 0 <= j < |bs'| && i != j ensures bs'[i] != bs'[j] {
        if i < |bs| && j < |bs| { } else if i == |bs| { assert bs'[j] in bs; } else { assert bs'[i] in bs; }
      }
    }
  }

  // Le bénéficiaire tiré est un membre qui n'a pas encore reçu la cagnotte (F8).
  lemma TryPayoutBeneficiaryFresh(L: Ledger, seed: nat)
    requires TryPayout(L, seed).Some?
    ensures var p := TryPayout(L, seed).value.payouts[|L.payouts|];
            p.beneficiary in L.members && p.beneficiary !in Beneficiaries(L.payouts)
            && p.round == OpenRound(L) && p.gross == Pot(L.credits, OpenRound(L))
            && p.fee == Fee(p.gross, L.n) && p.net + p.fee == p.gross
  {
    var bs := Beneficiaries(L.payouts);
    RemainingSpec(L.members, bs);
    FeeBounds(Pot(L.credits, OpenRound(L)), L.n);
  }

  // THÉORÈME F1 : quand les N versements ont eu lieu, chaque membre a reçu
  // la cagnotte exactement une fois :  ∀m ∈ Membres. |{t : bén(t) = m}| = 1.
  lemma FairnessAtEnd(L: Ledger)
    requires Valid(L) && |L.payouts| == L.n
    ensures forall m :: m in L.members ==> Count(Beneficiaries(L.payouts), m) == 1
    ensures forall m :: m !in L.members ==> Count(Beneficiaries(L.payouts), m) == 0
  {
    var bs := Beneficiaries(L.payouts);
    BeneficiariesIndex(L.payouts);
    DistinctSetCard(bs);
    DistinctSetCard(L.members);
    var B := set x: nat | x in bs;
    var M := set x: nat | x in L.members;
    assert B <= M by {
      forall x | x in B ensures x in M { var i :| 0 <= i < |bs| && bs[i] == x; }
    }
    assert |B| == |M|;
    // |M - B| = |M| - |M ∩ B| = |M| - |B| = 0, donc M ⊆ B.
    assert M * B == B;
    assert |M - B| == 0;
    assert M - B == {};
    assert B == M;
    forall m | m in L.members ensures Count(bs, m) == 1 {
      assert m in B;
      CountOneIfDistinctAndPresent(bs, m);
    }
    forall m | m !in L.members ensures Count(bs, m) == 0 {
      assert m !in B;
      CountZeroIfAbsent(bs, m);
    }
  }

  // ------------------------------------------------------------------
  // Remboursements : un crédit arrivé après le dernier versement (tour N+1)
  // n'est perdu pour personne, il est remboursé à son payeur.
  // ------------------------------------------------------------------

  function RefundsDue(L: Ledger): seq<Credit>
  {
    if |L.payouts| < L.n then [] else FilterRound(L.credits, L.n + 1)
  }

  function FilterRound(cs: seq<Credit>, k: nat): seq<Credit> {
    if |cs| == 0 then []
    else FilterRound(cs[..|cs|-1], k) + (if cs[|cs|-1].round == k then [cs[|cs|-1]] else [])
  }

  lemma FilterRoundSum(cs: seq<Credit>, k: nat)
    ensures SumAmounts(FilterRound(cs, k)) == Pot(cs, k)
  {
    if |cs| > 0 {
      FilterRoundSum(cs[..|cs|-1], k);
      var f := FilterRound(cs[..|cs|-1], k);
      if cs[|cs|-1].round == k {
        var f' := f + [cs[|cs|-1]];
        assert f'[..|f'|-1] == f;
        assert FilterRound(cs, k) == f';
        assert SumAmounts(f') == SumAmounts(f) + cs[|cs|-1].amount;
      } else {
        assert FilterRound(cs, k) == f;
      }
    }
  }

  // Quand la tontine est finie : crédits = versements + remboursements dus.
  lemma ConservationAtEnd(L: Ledger)
    requires Valid(L) && |L.payouts| == L.n
    ensures SumAmounts(L.credits) == SumNetPlusFee(L.payouts) + SumAmounts(RefundsDue(L))
  {
    Conservation(L);
    FilterRoundSum(L.credits, L.n + 1);
  }

  // ------------------------------------------------------------------
  // F4 — Impayés et régularisation
  // ------------------------------------------------------------------

  // Somme versée par m avec un paiement Orange antérieur ou égal à l'instant d.
  function PaidBy(cs: seq<Credit>, m: nat, d: int): nat {
    if |cs| == 0 then 0
    else PaidBy(cs[..|cs|-1], m, d)
         + (if cs[|cs|-1].member == m && cs[|cs|-1].paidAt <= d then cs[|cs|-1].amount else 0)
  }

  function Due(k: nat, minAmount: nat): nat { k * minAmount }

  // retard(m, k) <-> payé(m, échéance k) < k · min
  predicate Late(cs: seq<Credit>, m: nat, k: nat, deadline: int, minAmount: nat) {
    PaidBy(cs, m, deadline) < Due(k, minAmount)
  }

  // manque(m, k) = max(0, k·min − payé(m, échéance k))
  function Shortfall(cs: seq<Credit>, m: nat, k: nat, deadline: int, minAmount: nat): nat {
    var paid := PaidBy(cs, m, deadline);
    if paid < Due(k, minAmount) then Due(k, minAmount) - paid else 0
  }

  lemma PaidByMonotone(cs: seq<Credit>, m: nat, d1: int, d2: int)
    requires d1 <= d2
    ensures PaidBy(cs, m, d1) <= PaidBy(cs, m, d2)
  {
    if |cs| > 0 { PaidByMonotone(cs[..|cs|-1], m, d1, d2); }
  }

  // Régularisation : un membre en retard au tour k qui verse, avant l'échéance
  // k+1, le minimum manqué EN PLUS du minimum suivant n'est plus en retard au tour k+1.
  lemma RegularizationClearsArrears(cs: seq<Credit>, m: nat, k: nat, dk: int, dk1: int, minAmount: nat)
    requires dk <= dk1
    requires PaidBy(cs, m, dk1) >= PaidBy(cs, m, dk) + Shortfall(cs, m, k, dk, minAmount) + minAmount
    ensures !Late(cs, m, k + 1, dk1, minAmount)
  {
  }

  // Un retard n'est jamais "effacé" par le temps seul : sans nouveau paiement
  // entre dk et dk1, un membre en retard au tour k l'est encore au tour k+1.
  lemma ArrearsPersistWithoutPayment(cs: seq<Credit>, m: nat, k: nat, dk: int, dk1: int, minAmount: nat)
    requires dk <= dk1
    requires PaidBy(cs, m, dk1) == PaidBy(cs, m, dk)
    requires Late(cs, m, k, dk, minAmount)
    ensures Late(cs, m, k + 1, dk1, minAmount)
  {
  }

  // Non-vacuité : il existe un registre valide non trivial (5 membres, 1 crédit,
  // 1 versement). Si Valid était contradictoire, ce lemme ne passerait pas.
  lemma ValidIsSatisfiable()
    ensures exists L :: Valid(L) && |L.credits| > 0 && |L.payouts| > 0 && Pot(L.credits, 1) > 0
  {
    var ms := [1, 2, 3, 4, 5];
    var cs := [Credit(42, 1, 10000, 1, 0)];
    assert Pot(cs, 1) == 10000 by { assert cs[..0] == []; }
    var ps := [Payout(1, 3, 10000, 500, 9500)];
    var L := Ledger(5, ms, cs, ps);
    assert Beneficiaries(ps) == [3] by { assert ps[..0] == []; }
    assert Valid(L);
  }
}
