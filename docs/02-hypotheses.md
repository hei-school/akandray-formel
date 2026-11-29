# Hypothèses sur les fournisseurs (axiomes de toutes les preuves)

Une preuve ne vaut que sous ses hypothèses. Chacune est écrite en logique, avec
la source qui la justifie et **ce qui se passe si elle est fausse**. Les sources
marquées *(supposé)* n'ont pas pu être vérifiées (dépôt Vola inaccessible).

| Id | Axiome | Source | Utilisé par | Si c'est faux |
|---|---|---|---|---|
| H-VOLA-1 | `∀r,t. statutVola(r,t) ≠ ABSENT → ∃t'≤t. payéOrange(r,t')` | cahier des charges : « Vola relève les paiements reçus » | TLA+ `VolaReleve` | Crédits sans paiement : F7 fausse |
| H-VOLA-2 | délai de relevé ≤ 1 jour (le plus souvent) | cahier des charges : « jusqu'à un jour » | retards évalués à J+1 ; rejet provisoire à J+3 | Retards signalés à tort ; corrigés par contre-écriture (`annulation`) |
| H-VOLA-3 | `PENDING→{SUCCEEDED,FAILED}`, `FAILED→SUCCEEDED`, `SUCCEEDED` final, `payeur(r)` constant | cours, séance 7 : « FAILED peut redevenir SUCCEEDED » ; *(supposé)* pour SUCCEEDED final | TLA+ `VolaStatut`, `decider` | Si SUCCEEDED pouvait redevenir FAILED : un crédit devrait être annulé (non modélisé) |
| H-VOLA-4 | `∀r. âge(r) ≥ 30 j → statut(r) stable` | *(supposé)* | rejet définitif à 30 j | Un paiement confirmé après 30 j serait ignoré : argent à rembourser à la main |
| H-VOLA-5 | Vola rapporte fidèlement `payer_msisdn`, `amount`, `payee_msisdn` d'Orange | *(supposé)* ; docs/vola-api.yml | F7 (correction ProVerif) | Le contrôle du payeur ne protège plus |
| H-VOLA-6 | API de docs/vola-api.yml | **hypothèse de travail** | lecteur, faux Vola | Revoir `vola.py` et le faux Vola dès réception du vrai `doc/api.yml` |
| H-BAL-1 | `∀r,t. t < instant(r) → valeur(r) inconnue de tous` | drand, League of Entropy (seuil t-de-n) | F8 | Le bénéficiaire devient prévisible |
| H-BAL-2 | personne, Akandray compris, ne choisit `valeur(r)` | drand (signature à seuil) | F8 | Akandray pourrait choisir le bénéficiaire |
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
