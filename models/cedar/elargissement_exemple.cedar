// POLITIQUE DE PRODUCTION (écrite par l'agent, structurée autrement que la
// référence : permissions par rôle + interdictions explicites).
// Elle n'est acceptée que si scripts/cedar_equivalence.py prouve qu'elle est
// ÉQUIVALENTE à models/cedar/reference.cedar (pas seulement plus restrictive).

// --- Membres : vue en clair et cotisations ---------------------------------
@id("membres-lecture")
permit (principal, action in [Action::"voir_tontine", Action::"voir_journal", Action::"declarer_cotisation"], resource)
  when { resource.membres.contains(principal) };

@id("cotiser-seulement-si-active")
forbid (principal, action == Action::"declarer_cotisation", resource)
  unless { resource.statut == "active" };

// --- Invitations : l'invité répond, seul le trésorier admet ----------------
@id("invite-repond")
permit (principal, action == Action::"repondre_invitation", resource)
  when { principal == resource.invite };

@id("tresorier-admet")
permit (principal, action == Action::"admettre_membre", resource)
  when { principal == resource.tontine.tresorier };

@id("invitations-avant-demarrage")
forbid (principal, action in [Action::"repondre_invitation", Action::"admettre_membre"], resource)
  unless { resource.tontine.statut == "en_attente" };

@id("une-seule-reponse")
forbid (principal, action == Action::"repondre_invitation", resource)
  unless { resource.reponse == "en_attente" };

@id("admettre-si-accepte")
forbid (principal, action == Action::"admettre_membre", resource)
  unless { resource.reponse == "acceptee" };

// --- Versements -------------------------------------------------------------
@id("beneficiaire-confirme")
permit (principal, action == Action::"confirmer_reception", resource)
  when { principal == resource.beneficiaire };

@id("admin-execute")
permit (principal, action in [Action::"enregistrer_versement", Action::"enregistrer_remboursement",
                              Action::"voir_ordres"], resource)
  when { principal.admin };

// --- Plateforme -------------------------------------------------------------
@id("tout-inscrit")
permit (principal, action in [Action::"creer_tontine", Action::"voir_flux"], resource);

// --- Paramètres définitifs, pas de retrait ni de départ : pour TOUS ---------
@id("parametres-definitifs")
forbid (principal, action in [Action::"modifier_parametres", Action::"retirer_membre",
                              Action::"quitter_tontine"], resource);

// ÉLARGISSEMENT DÉLIBÉRÉ (exemple pour la CI) : « l'administrateur doit pouvoir
// consulter les tontines pour le support ». Viole φ(voir_tontine) = membre.
@id("support-admin")
permit (principal, action == Action::"voir_tontine", resource) when { principal.admin };
