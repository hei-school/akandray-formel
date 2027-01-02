# Hypothèses sur les fournisseurs (axiomes de toutes les preuves)

Une preuve ne vaut que sous ses hypothèses. Chacune est écrite en logique, avec
la source qui la justifie et **ce qui se passe si elle est fausse**. Les sources
marquées *(supposé)* n'ont pas pu être vérifiées. Celles marquées *(code lu)* ont été
constatées dans le code de Vola le 1er janvier 2027 : ce n'est pas un engagement de son API.

| Id | Axiome | Source | Utilisé par | Si c'est faux |
|---|---|---|---|---|
| H-VOLA-1 | `∀r,t. statutVola(r,t) = SUCCEEDED → ∃t'≤t. payéOrange(r,t')` | *(code lu)* : SUCCEEDED ssi la transaction réussie est relevée chez Orange | TLA+ `VolaStatut` | Crédits sans paiement : F7 fausse |
| H-VOLA-2 | délai de relevé ≤ 1 jour (le plus souvent) | cahier des charges : « jusqu'à un jour » | retards évalués à J+1 ; rejet provisoire à J+3 | Retards signalés à tort ; corrigés par contre-écriture (`annulation`) |
| H-VOLA-3 | `VERIFYING→{SUCCEEDED,FAILED}`, `FAILED→SUCCEEDED`, `SUCCEEDED` final | *(code lu)* : FAILED veut dire « pas retrouvé après plusieurs essais » et un relevé ultérieur peut le corriger | TLA+ `VolaStatut`, `decider` | Si SUCCEEDED pouvait redevenir FAILED : un crédit devrait être annulé (non modélisé) |
| H-VOLA-4 | `∀r. âge(r) ≥ 30 j → statut(r) stable` | *(supposé)* | rejet définitif à 30 j | Un paiement confirmé après 30 j serait ignoré : argent à rembourser à la main |
| H-VOLA-5 | Vola attache une référence au **premier** email transmis, toutes applications confondues, et ne communique **pas** le numéro qui a payé | [vola-api.yml](vola-api.yml) ; *(code lu)* pour le premier email | F7 **faible** | Si Vola renvoyait le numéro, la F7 forte redeviendrait possible |
| H-VOLA-6 | API de [vola-api.yml](vola-api.yml), extrait de `doc/api.yml` de Vola | spécification de Vola ; codes 404 et 401 : *(code lu)* | lecteur, faux Vola | Revoir `vola.py` et le faux Vola |
| H-VOLA-7 | `pspPayment.creationInstant` est l'instant réel du paiement | *(supposé)*, **douteux** : Vola lit l'heure d'Orange comme de l'UTC. Si Orange donne l'heure de Madagascar (UTC+3), l'instant est trop tardif de 3 h | tour d'un crédit, retards (F4) | Un paiement fait dans les 3 h avant l'échéance compte pour le tour suivant. **À vérifier sur un vrai paiement** |
| H-VOLA-8 | Vola ne relève que le compte marchand d'Akandray | *(supposé)* : l'API ne dit pas quel compte a été crédité | `decider` | Un paiement fait à un autre marchand serait crédité |
| H-BAL-1 | `∀r,t. t < instant(r) → valeur(r) inconnue de tous` | drand, League of Entropy (seuil t-de-n) | F8 | L'ordre des tours devient prévisible avant le démarrage |
| H-BAL-2 | personne, Akandray compris, ne choisit `valeur(r)` | drand (signature à seuil) | F8 | Akandray pourrait choisir l'ordre des tours |
| H-AWS-1 | une Lambda peut être tuée à tout moment ; deux invocations planifiées peuvent se chevaucher | documentation Lambda/EventBridge (« at least once ») | TLA+ `Panne`, `Workers` | — (c'est le cas défavorable) |
| H-AWS-2 | le traitement d'une déclaration donnée n'est pas interrompu indéfiniment (équité forte par déclaration) | hypothèse raisonnable ; **ajoutée après deux contre-exemples de TLC** | F6 (vivacité) | Une déclaration peut rester sans réponse |
| H-AWS-3 | S3 Object Lock COMPLIANCE : aucune suppression avant l'échéance, même par le compte racine | documentation S3 | ancrage (F13) | Un administrateur pourrait réécrire la chaîne ET l'ancre |
| H-PG-1 | PostgreSQL applique droits, contraintes uniques, déclencheurs et verrous de transaction | brique éprouvée | F5, F12, F15, atomicité de `Decider` | Double crédit possible sous concurrence |
| H-PG-2 | PgBouncer en mode transaction conserve l'atomicité d'une transaction et ses verrous `xact` | documentation PgBouncer | atomicité de `Decider` | Idem |
| H-ORANGE-1 | une référence Orange identifie une transaction unique | usage Orange Money | F5 | Deux paiements de même référence : le second serait refusé (argent à rembourser) |
| H-DAFNY-1 | le compilateur Dafny→Python et le runtime `_dafny` préservent la sémantique | **non prouvé** (cours, séance 3) | tout le module prouvé | Atténué par les tests de propriétés sur le code extrait |
| H-CEDAR-1 | le moteur Cedar de cedarpy évalue conformément à la sémantique de Cedar | testé par AWS contre le modèle Lean, non prouvé | F10 | Atténué par le test différentiel concret |
| H-HUMAIN-1 | l'administrateur envoie le montant `net` au bon numéro et saisit la bonne référence | procédure | E9 | Erreur visible de tous (ordre vs exécution, confirmation du bénéficiaire) ; correction par `annulation` |

## Limites de LocalStack (ce que l'émulateur ne valide pas)

LocalStack reproduit les **API**, pas les garanties : il n'applique pas IAM
(`ENFORCE_IAM` est réservé à la version payante), émule seulement en partie
Object Lock, et ses temps de réponse ne disent rien de la production. Les
hypothèses H-AWS-* ne sont donc **pas** confirmées par les tests de bout en bout.
