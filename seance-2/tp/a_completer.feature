# language: fr
# TP séance 2, exercice 4 — à compléter. Les définitions d'étapes vont dans un fichier
# test_*.py sur le modèle de seance-2/corrige/test_fonctionnel.py.

Fonctionnalité: Ce que le client attend, dans ses mots

  # TODO 4a — F5 idempotence. Formule : ∀c₁,c₂ ∈ Crédits. ref(c₁) = ref(c₂) → c₁ = c₂
  # Écrire le scénario où Vola confirme DEUX fois la même référence (la Lambda a été relancée).
  Scénario: Une confirmation reçue deux fois ne crédite qu'une fois
    Soit une tontine démarrée de 5 membres au minimum de 10000 Ar
    # ...

  # TODO 4b — F9 calendrier, avec un Plan du scénario et des Exemples :
  #   première échéance le 31 janvier → 28 (ou 29) février → 31 mars ; le 30 → ... ; le 29 février d'une année bissextile → ...
  # Puis écrire la formule ∀ dont ces lignes sont des instances, et la propriété Hypothesis correspondante.

  # TODO 4c — Choisir une phrase du cahier des charges qui n'est PAS formalisable (ton des SMS, par exemple).
  # Écrire un scénario. Que vérifie réellement sa dernière définition d'étape ?
