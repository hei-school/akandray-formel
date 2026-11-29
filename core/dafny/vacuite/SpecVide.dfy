// Démonstration (séance 3) : une précondition contradictoire rend tout prouvable.
// Ce lemme « prouve » qu'on peut verser plus que ce qui a été collecté.
// Dafny l'accepte sans broncher... sauf avec --warn-contradictory-assumptions,
// qui le signale. scripts/verify.sh EXIGE que ce fichier soit signalé.
include "../Akandray.dfy"
module Vide {
  import opened Akandray
  lemma VerserPlusQueCollecte(L: Ledger)
    requires Valid(L) && |L.members| != L.n      // contradictoire avec Valid
    ensures SumNetPlusFee(L.payouts) > SumAmounts(L.credits)
  {
  }
}
