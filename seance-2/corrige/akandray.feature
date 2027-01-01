# language: fr
# Scénarios d'acceptation d'Akandray, écrits comme le client pourrait les lire.
# Chaque scénario est UNE instance d'une formule de docs/01-specification.md :
# la formule est rappelée en commentaire au-dessus.

Fonctionnalité: Cotiser, être tiré au sort et recevoir la cagnotte

  # F3 : frais = ⌊brut · N / 100⌋ ∧ net = brut − frais
  # Un plan de scénario est une conjonction FINIE d'instances de la formule ∀.
  Plan du scénario: Les frais valent N % de la cagnotte, arrondis à l'ariary inférieur
    Soit une tontine démarrée de <n> membres au minimum de 1000 Ar
    Et le membre 2 a cotisé <brut> Ar pour le tour 1
    Quand la date limite du tour 1 est passée
    Alors les frais du tour 1 valent <frais> Ar
    Et le bénéficiaire du tour 1 reçoit <net> Ar

    Exemples:
      | n  | brut   | frais | net    |
      | 5  | 50000  | 2500  | 47500  |
      | 7  | 70001  | 4900  | 65101  |
      | 10 | 99999  | 9999  | 90000  |

  # F4 : retard(m,k) ↔ payé(m, échéance(k)) < k · min ; la régularisation efface le retard suivant.
  Scénario: Un membre en retard régularise avec la cotisation suivante
    Soit une tontine démarrée de 5 membres au minimum de 10000 Ar
    Quand la date limite du tour 1 est passée d'un jour
    Alors le membre 2 est signalé en retard de 10000 Ar au tour 1
    Quand le membre 2 cotise 20000 Ar avant la date limite du tour 2
    Et la date limite du tour 2 est passée d'un jour
    Alors le membre 2 n'est pas en retard au tour 2

  # F7 (faible) : crédit(m, r, t) → m est le premier déclarant de r ∧ ∃ m', t' < t. payé(m', r, t')
  # Vola ne dit pas QUI a payé : seul l'ordre des déclarations départage deux membres.
  Scénario: Déclarer après lui la référence d'un autre membre ne rapporte rien
    Soit une tontine démarrée de 5 membres au minimum de 10000 Ar
    Et le membre 2 a payé 10000 Ar par Orange Money sous la référence MP2612150001
    Quand le membre 2 déclare la référence MP2612150001
    Et le membre 3 déclare la référence MP2612150001
    Et Vola confirme la référence MP2612150001
    Alors le membre 2 est crédité de 10000 Ar
    Et le membre 3 n'est pas crédité
    Et la déclaration du membre 3 est rejetée définitivement pour « deja_creditee »

  # !!! RISQUE ACCEPTÉ (choix humain, 1er janvier 2027) : le vol réussit si le voleur déclare en premier.
  Scénario: Déclarer avant lui la référence d'un autre membre détourne sa cotisation
    Soit une tontine démarrée de 5 membres au minimum de 10000 Ar
    Et le membre 2 a payé 10000 Ar par Orange Money sous la référence MP2612150001
    Quand le membre 3 déclare la référence MP2612150001
    Et le membre 2 déclare la référence MP2612150001
    Et Vola confirme la référence MP2612150001
    Alors le membre 3 est crédité de 10000 Ar
    Et le membre 2 n'est pas crédité

  # Formule qui MANQUAIT dans la leçon inaugurale (bug B3) :
  #   ∀T. Démarrée(T) → démarrage(T) ≤ échéance(T, 1) − Δ
  # !!! Δ = 14 jours : CHOIX HUMAIN, fait manuellement (séance 2). Aucun outil ne peut le fixer :
  # !!! c'est une décision dépendante de l'humain, à faire valider par le client.
  Scénario: Le dernier ami admis le soir de la première échéance
    Soit une tontine de 5 membres au minimum de 10000 Ar, dont 4 membres admis
    Quand le dernier invité est admis 20 minutes avant la date limite du tour 1
    Alors l'admission est refusée
    Et la tontine laisse au moins 14 jours pour cotiser avant le premier tirage

  Scénario: Le dernier ami admis quinze jours avant la première échéance
    Soit une tontine de 5 membres au minimum de 10000 Ar, dont 4 membres admis
    Quand le dernier invité est admis 15 jours avant la date limite du tour 1
    Alors la tontine démarre
    Et la tontine laisse au moins 14 jours pour cotiser avant le premier tirage
