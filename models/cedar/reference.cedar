// POLITIQUE DE RÉFÉRENCE : transcription LITTÉRALE de la formule φ de
// docs/01-specification.md (§ F10), un « permit » par action, sans « forbid ».
//   ∀p,a,r. autorisé(p,a,r) ↔ φ(p,a,r)
// Une action absente (modifier_parametres, retirer_membre, quitter_tontine) n'est
// jamais autorisée : φ = ⊥.

permit (principal, action == Action::"voir_tontine", resource)
  when { resource.membres.contains(principal) };

permit (principal, action == Action::"voir_journal", resource)
  when { resource.membres.contains(principal) };

permit (principal, action == Action::"declarer_cotisation", resource)
  when { resource.membres.contains(principal) && resource.statut == "active" };

permit (principal, action == Action::"repondre_invitation", resource)
  when { principal == resource.invite && resource.reponse == "en_attente"
         && resource.tontine.statut == "en_attente" };

permit (principal, action == Action::"admettre_membre", resource)
  when { principal == resource.tontine.tresorier && resource.reponse == "acceptee"
         && resource.tontine.statut == "en_attente" };

permit (principal, action == Action::"confirmer_reception", resource)
  when { principal == resource.beneficiaire };

permit (principal, action == Action::"enregistrer_versement", resource)
  when { principal.admin };

permit (principal, action == Action::"enregistrer_remboursement", resource)
  when { principal.admin };

permit (principal, action == Action::"creer_tontine", resource);

permit (principal, action == Action::"voir_flux", resource);

permit (principal, action == Action::"voir_ordres", resource)
  when { principal.admin };
