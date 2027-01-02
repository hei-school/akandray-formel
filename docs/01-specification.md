# Akandray — spécification en logique du premier ordre

Toutes les exigences classées « formel » ou « formel + tests » dans
[00-exigences.md](00-exigences.md) sont écrites ici, en logique du premier ordre
multi-sortée (entiers, ensembles finis, séquences). Chaque formule renvoie à
**sa traduction** dans un outil, et à **ce qui vérifie** cette traduction.
Les hypothèses sur les fournisseurs (H-…) sont dans [02-hypotheses.md](02-hypotheses.md).

## Sortes, fonctions et prédicats

| Sorte | Sens |
|---|---|
| `Membre`, `Utilisateur` | personnes inscrites (`Membre(T) ⊆ Utilisateur`) |
| `Tontine` | une tontine `T` ; `N(T) ∈ 2..20` (domaine prouvé ; plage proposée réglable, 3..10 par défaut), `min(T) ∈ ℕ` |
| `Tour` | `1..N(T)` ; le tour `N(T)+1` désigne « après la fin » |
| `Crédit` | une cotisation confirmée : `ref(c)`, `membre(c)`, `montant(c) ∈ ℕ⁺`, `tour(c)`, `payé_le(c)` |
| `Versement` | `(tour, bén, brut, frais, net)` |
| `Ref` | référence de transaction Orange Money |
| `Instant` | secondes (entiers) |

`bén(T,k)` : bénéficiaire du tour `k` ; `versés(T)` : nombre de versements effectués ;
`échéance(T,k)` : instant limite du tour `k` ; `Crédits(T)` : crédits de `T`.

---

## F1 — Équité des tours

```
∀T. versés(T) = N(T) → ∀m ∈ Membres(T). |{k ∈ 1..N(T) : bén(T,k) = m}| = 1
```
et, à tout instant (partie sûreté) :
```
∀T, k ≤ versés(T). bén(T,k) ∈ Membres(T) ∧ ∀j < k. bén(T,j) ≠ bén(T,k)
```
- **Traduction** : `FairnessAtEnd`, `TryPayoutBeneficiaryFresh`, conjonction `Distinct(Beneficiaries)` de `Valid` dans [core/dafny/Akandray.dfy](../core/dafny/Akandray.dfy).
- **Vérifié par** : Dafny (preuve) ; propriété `equite_a_la_fin` de [tests/unit/test_registre_proprietes.py](../tests/unit/test_registre_proprietes.py) sur le code extrait ; index uniques `tirage_par_tour`, `tirage_par_beneficiaire` (pgTAP) ; trace réelle ([scripts/verifier_traces.py](../scripts/verifier_traces.py)).

## F2 — Conservation de l'argent (rien n'est perdu, rien n'est compté deux fois)

```
∀T. Σ_{c ∈ Crédits(T)} montant(c)
      = Σ_{k ≤ versés(T)} (net(T,k) + frais(T,k)) + Σ_{c : tour(c) = versés(T)+1} montant(c)
```
- F2b (cagnotte) : `∀k ≤ versés(T). brut(T,k) = Σ_{c : tour(c)=k} montant(c) ∧ net + frais = brut`
- F2c (affectation unique) : `∀c. 1 ≤ tour(c) ≤ versés(T)+1` (`tour` est une **fonction** : un crédit est dans exactement une cagnotte)
- F2d (fin) : `versés(T) = N(T) → Σ crédits = Σ (net+frais) + Σ remboursements_dus(T)`
- **Traduction** : lemmes `Conservation`, `ConservationAtEnd` ; invariant `Valid` préservé par `TryCredit` et `TryPayout` (`TryCreditPreservesValid`, `TryPayoutPreservesValid`).
- **Vérifié par** : Dafny ; oracle `oracle_conservation` (machine à états Hypothesis) ; `test_propriete_cycle_complet_aleatoire` ; contrainte SQL `net + frais = brut` ; trace réelle.

## F3 — Frais

```
∀T,k. 2 ≤ N(T) ≤ 20 ∧ frais(T,k) = ⌊brut(T,k) · N(T) / 100⌋
       ∧ 100·frais ≤ N·brut < 100·(frais+1) ∧ frais ≤ brut
```
- **Réglage** : `NB_MEMBRES_MIN` et `NB_MEMBRES_MAX` (3 et 10 par défaut) restreignent N à la création, sans sortir de 2..20.
  N étant aussi le taux, élargir la plage élargit les frais : N = 20 donne 20 %. C'est un choix humain.
- **Traduction** : `Fee`, `FeeBounds`. **Vérifié par** : Dafny ; `test_F3_frais` ; navigateur du membre (recalcul dans [web/app.js](../web/app.js)).

## F4 — Impayés et régularisation

```
payé(m,T,d)     = Σ_{c ∈ Crédits(T) : membre(c)=m ∧ payé_le(c) ≤ d} montant(c)
retard(m,T,k)  ↔ payé(m,T,échéance(T,k)) < k · min(T)
manque(m,T,k)   = max(0, k·min(T) − payé(m,T,échéance(T,k)))
```
Régularisation (« payer la cotisation minimale manquée en plus de la suivante ») :
```
∀m,k. payé(m,échéance(k+1)) ≥ payé(m,échéance(k)) + manque(m,k) + min → ¬retard(m,k+1)
```
Persistance (un retard ne s'efface pas avec le temps) :
```
∀m,k. retard(m,k) ∧ payé(m,échéance(k+1)) = payé(m,échéance(k)) → retard(m,k+1)
```
- **Choix (à valider)** : la dette est **cumulative** ; un membre qui a payé d'avance n'est pas en retard.
- **Traduction** : `Late`, `Shortfall`, `RegularizationClearsArrears`, `ArrearsPersistWithoutPayment`, `PaidByMonotone`.
- **Vérifié par** : Dafny ; `test_F4_retard_oracle` ; `test_retard_puis_regularisation` ; e2e.

## F5 — Idempotence : pas de double crédit

```
∀c₁,c₂ ∈ Crédits. ref(c₁) = ref(c₂) → c₁ = c₂          (toutes tontines confondues)
∀c,t₁,t₂. crédit(c,t₁) ∧ crédit(c,t₂) → t₁ = t₂          (forme « traces » du cours)
```
- **Traduction** : conjonction « refs distinctes » de `Valid`, `TryCreditIdempotent`, `TryCreditSameRefNoChange` (Dafny) ; invariant `PasDeDoubleCredit` ([models/tla/VolaSync.tla](../models/tla/VolaSync.tla)) ; index `credit_reference_unique` ([db/schema.sql](../db/schema.sql)).
- **Vérifié par** : Dafny ; TLC (y compris 2 Lambdas concurrentes et pannes) ; pgTAP ; e2e (Lambda tuée après écriture) ; trace réelle.

## F6 — Vivacité de la synchronisation

```
∀c,t. déclaration(c,t) → ∃t' ≥ t. crédit(c,t') ∨ rejet(c,t')
```
et « l'argent payé et déclaré finit crédité », au premier déclarant :
```
∀r. déclarée(r) ∧ ◇ statutVola(r) = SUCCEEDED → ◇ crédit(premier(r), r)
```
- **Traduction** : `Vivacite`, `ArgentJamaisPerdu` (TLA+), sous l'équité H-AWS-2.
- **Vérifié par** : TLC. F6b (bornée : 30 jours) est évaluée sur les traces réelles.

## F7 — Correspondance, forme FAIBLE (séance 11)

```
∀m,r,t. crédit(m,r,t) → m = premier(r) ∧ ∃m',t' < t. payé(m',r,t')
```
`premier(r)` est le membre de la plus ancienne déclaration de `r` non abandonnée. Un crédit prouve que
**quelqu'un** a payé `r`, pas que c'est `m`.

La forme forte, `∀m,r,t. crédit(m,r,t) → ∃t' < t. payé(m,r,t')`, **n'est pas garantie**. Elle exigeait de
comparer le numéro du payeur au téléphone du déclarant, or la vraie API de Vola ne communique pas ce numéro
(H-VOLA-5). Un membre qui voit la référence d'un autre et la déclare avant lui est crédité à sa place.
**Risque accepté le 1er janvier 2027 (choix humain).** Pour revenir à la forme forte, il faudrait que Vola
renvoie le numéro du payeur.
- **Traduction** : `Correspondance` (TLA+) ; `premieres_declarations` ne transmet à Vola que la première déclaration, `decider` vérifie `email(réponse) = email(déclarant)` ([src/akandray/core/decision_sync.py](../src/akandray/core/decision_sync.py)).
- **Vérifié par** : TLC (`sans_ordre` doit violer `Correspondance` ; `sans_payeur` montre que `CorrespondanceForte` est fausse) ; `test_F7_*` ; e2e (référence déclarée après son payeur). Les modèles ProVerif portent sur la forme forte (voir leur en-tête).

## F8 — Ordre des tours

L'ordre complet est tiré une seule fois, au démarrage, et visible de tous les membres (décision du 2 janvier 2027).
```
r(T)     = première ronde de la balise émise strictement après démarrage(T) + 60 s
bén(T,k) = restants(T,k)[ H(balise(r(T)) ‖ T ‖ k) mod |restants(T,k)| ]          pour k = 1..N, tous ensemble
restants(T,k) = [m ∈ Membres(T) dans l'ordre d'admission : ∀j<k. bén(T,j) ≠ m]
k ↦ bén(T,k) est une bijection de 1..N vers Membres(T)
∀k. bénéficiaire_payé(T,k) = bén(T,k)                       après le démarrage, plus aucun hasard
```
Personne ne peut connaître ni choisir l'ordre **avant que le groupe soit complet** : ce n'est **pas prouvable**
dans le système, cela découle des hypothèses H-BAL-1/2 sur la balise publique (drand). L'ordre est une
**fonction publique** de données fixées au démarrage et d'une valeur publiée ensuite.
- **Limite** : l'application ne vérifie pas la signature de drand, et le navigateur recalcule l'ordre avec la valeur
  fournie par le serveur. Détecter une valeur inventée demande de la comparer soi-même à celle de drand.
- **Vérifié par** : Dafny (`b ∈ restants` à chaque versement) ; index `tirage_par_tour` et `tirage_par_beneficiaire` ;
  [tests/unit/test_tirage.py](../tests/unit/test_tirage.py) (permutation, khi²) ; `test_F8_*` ; recalcul par le navigateur du membre.

## F9 — Calendrier

```
échéance(T,1) = première(T) ;  durée(T) ∈ {3..30 jours} ∪ {mois}, définitive
durée(T) = mois    → ∀k. échéance(T,k) = ajouter_mois(première(T), k−1)     (anniversaire mensuel, 28 à 31 jours)
durée(T) = d jours → ∀k. échéance(T,k) = première(T) + d·(k−1) jours
création(T) + Δ ≤ première(T) ≤ création(T) + Δ + durée(T)
```
- **Vérifié par** : tests de propriétés ([tests/unit/test_calendrier.py](../tests/unit/test_calendrier.py)).

## F10 — Règles d'accès (Cedar)

On exige l'**équivalence** `∀p,a,r. autorisé(p,a,r) ↔ φ(p,a,r)` (une politique qui
refuse tout satisfait l'implication). `φ`, sans quantificateur :

| action `a` | `φ(p,a,r)` |
|---|---|
| voir_tontine, voir_journal | `p ∈ r.membres` |
| declarer_cotisation | `p ∈ r.membres ∧ r.statut = active` |
| modifier_parametres, retirer_membre, quitter_tontine | `⊥` |
| repondre_invitation | `p = r.invité ∧ r.réponse = en_attente ∧ r.tontine.statut = en_attente` |
| admettre_membre | `p = r.tontine.président ∧ r.réponse = acceptée ∧ r.tontine.statut = en_attente` |
| confirmer_reception | `p = r.bénéficiaire` |
| enregistrer_versement, enregistrer_remboursement, voir_ordres | `p.admin` |
| creer_tontine, voir_flux | `⊤` |

Conséquences : le président ne voit rien de plus que les membres ; l'administrateur ne
voit **pas** les tontines en clair ; personne ne modifie les paramètres.
- **Traduction** : [models/cedar/reference.cedar](../models/cedar/reference.cedar) (transcription littérale) ; [src/akandray/authz/policies.cedar](../src/akandray/authz/policies.cedar) (production).
- **Vérifié par** : [models/cedar/equivalence.py](../models/cedar/equivalence.py) — preuve par exhaustion (934 requêtes abstraites), avec contrôle syntaxique du fragment ; élargissements rejetés ; test différentiel sur entités concrètes ([tests/unit/test_cedar.py](../tests/unit/test_cedar.py)).

## F11 — Non-interférence (séance 5)

```
∀v ∉ Membres(T), ∀s₁,s₂,k. pub(s₁) = pub(s₂) → sortie(v,s₁,k) = sortie(v,s₂,k)
```
`pub` efface identités, noms, références et numéros ; `k` est la clé de session
(recalculée à chaque connexion). Les **erreurs** sont des sorties : refus et
inexistence donnent la même réponse.
- **Traduction** : construction de [src/akandray/core/pseudonymes.py](../src/akandray/core/pseudonymes.py) (la sortie est une fonction de `pub(s)` et `k`) ; 404 uniforme dans [src/akandray/lambdas/api.py](../src/akandray/lambdas/api.py).
- **Vérifié par** : test par paires d'exécutions ([tests/unit/test_non_interference.py](../tests/unit/test_non_interference.py)) ; e2e (non-membre vs tontine inexistante).

## F12 — Immutabilité

```
∀t ≤ t'. DB(t) ⊆ DB(t')       (toutes les tables sauf `personne`)
```
- **Vérifié par** : pgTAP ([db/tests/01_immutabilite.sql](../db/tests/01_immutabilite.sql)).

## F13 — Chaîne d'empreintes

```
empreinte(0) = 0⁶⁴ ;  ∀i > 0. empreinte(i) = SHA256(empreinte(i−1) ‖ "|" ‖ i ‖ "|" ‖ chaîne ‖ "|" ‖ type(i) ‖ "|" ‖ contenu(i))
```
et la tête ancrée (S3 Object Lock) figure dans la chaîne recalculée.
- **Vérifié par** : pgTAP (dont falsification par un administrateur) ; `test_chaine.py` ; navigateur ; e2e.

## F14 — Paramètres définitifs

```
∀T,t,t'. (nom, min, N)(T,t) = (nom, min, N)(T,t')
```
Conséquence de F12 + « une seule création par chaîne » (index `un_creation_par_chaine`) + φ(modifier_parametres) = ⊥.

## F15 — Adhésion

```
membre(u,T) ↔ u = président(T) ∨ ∃i. invité(i,u,T) ∧ accepte(i) ∧ admis(i)
|Membres(T)| ≤ N(T) ;  démarrée(T) ↔ |Membres(T)| = N(T) ;  démarrée(T) → aucune admission ultérieure
```
- **Vérifié par** : déclencheur `evenement_regles` (pgTAP) ; `test_seul_le_president_admet_et_dans_la_limite_des_places` ; e2e.

F15b — délai avant le premier tirage (bug B3, ajoutée en séance 2) :
```
∀T. Démarrée(T) → démarrage(T) ≤ échéance(T, 1) − Δ          Δ = 14 jours
```
- **Δ = 14 jours est un choix humain, fait manuellement** : aucun outil ne peut le fixer, il dépend du client.
- **Réglage** : variable d'environnement au déploiement, `PREMIERE_ECHEANCE_MIN_JOURS` (Δ, 14 par défaut, de 1 à 90). Une valeur incorrecte arrête le déploiement.
  Changer Δ s'applique aussi aux tontines encore en attente de membres. Les tests portent sur 14.
- **Traduction** : `DELAI_DEMARRAGE` ; refus `admissions_closes` dans `admettre` et `repondre_invitation` (B4), `echeance_invalide` à la création,
  expiration dès `échéance(T,1) − Δ` ([src/akandray/core/tontine.py](../src/akandray/core/tontine.py)).
- **Vérifié par** : scénario B3 ([seance-2/corrige/akandray.feature](../seance-2/corrige/akandray.feature)).

## F16 — Contrat d'usage du client Vola (séance 6)

```
∀d,t. requête_vola(r,t) → ∃t' ≤ t. déclaration(d,t')
∀d. rejet_définitif(d) ↔ créditée_ailleurs(r) ∨ (SUCCEEDED(r) ∧ email(r) ≠ email(d)) ∨ (¬SUCCEEDED(r) ∧ âge(d) ≥ 30 j)
```
`d` est une déclaration ; `r` la référence de la transaction Orange Money qu'elle déclare (`r` dépend de `d`).
Le cas `email(r) ≠ email(d)` ne peut venir que d'une réponse non conforme : Vola filtre par email et le lecteur
la rejette déjà (F18). `decider` le garde en défense.
Plusieurs déclarations peuvent porter la même référence (bug B2) : on quantifie sur `d`, pas sur la référence.
(« un statut FAILED n'est jamais définitif avant 30 jours »)

Version d'origine, corrigée en séance 2 : `∀r. rejet_définitif(r) → payeur(r) ≠ déclarant(r) ∨ créditée_ailleurs(r) ∨ âge(r) ≥ 30 j`.
Elle n'écrivait que l'implication (le test de mutation a montré que la réciproque manquait), quantifiait sur la
référence au lieu de la déclaration, et ne distinguait pas SUCCEEDED : prise en ↔, elle aurait exigé de rejeter
un paiement réussi du bon payeur après 30 jours.
- **Vérifié par** : invariant `ContratVola` (TLC) ; `test_F16_failed_n_est_jamais_definitif_avant_le_delai`, `test_F16_rejet_definitif_exactement_dans_les_cas_prevus` (les deux sens) ; trace (journal du faux Vola).

## F17 — Objectif de service

```
|{q ∈ Q : latence(q) ≤ 300 ms}| ≥ 0,99 · |Q|
```
- **Vérifié par** : mesure ([scripts/latence.py](../scripts/latence.py)). Sur LocalStack, la mesure ne dit rien de la production.

## F18 — Lecteur Vola

```
∀rep. ¬valide(rep) → lire(rep) lève VolaInvalide ∧ registre' = registre
```
- **Vérifié par** : tests de propriétés + fuzzing ([tests/unit/test_vola.py](../tests/unit/test_vola.py), [fuzz/fuzz_vola.py](../fuzz/fuzz_vola.py)).

## F19 — Contrat d'usage des jetons (brique éprouvée PyJWT)

```
∀j. accepté(j) → alg(j) = EdDSA ∧ sig_valide(j) ∧ iss(j) = akandray ∧ aud(j) = akandray-api ∧ exp(j) > maintenant
```
- **Vérifié par** : appel `jwt.decode(..., algorithms=["EdDSA"], ...)` ([src/akandray/lambdas/authz.py](../src/akandray/lambdas/authz.py)) — relecture + e2e.

## F20 — Moindre privilège IAM

```
∀ρ. invoque(ρ, authz) ↔ ρ = api ;   ∀ρ. lit(ρ, jwt-privé) ↔ ρ = connexion ;   ∀ρ. ¬supprime(ρ, ancre)
```
- **Vérifié par** : contrôle statique ([tests/unit/test_iam.py](../tests/unit/test_iam.py)) — **pas** une preuve (IAM Access Analyzer exige un vrai compte AWS).

## UI/UX — Interface et expérience d'utilisation

Les utilisateurs sont des particuliers à Madagascar, essentiellement sur téléphone, souvent avec une connexion lente et
sans habitude des applications financières. Toute décision d'interface se juge d'abord sur un petit écran.
`L = {320, 360, 412}` (largeurs en px CSS) ; `P` = les 7 pages ; `G = {mg, fr}`.

| # | Règle | Formule ou critère | Vérifié par |
|---|---|---|---|
| U1 | **Mobile d'abord** : rien ne déborde, pas de tableau à plusieurs colonnes, le grand écran n'est qu'une adaptation | `∀p∈P, g∈G, ℓ∈L. largeur(p,g,ℓ) ≤ ℓ` | `test_U1_*` |
| U2 | **Utilisable au doigt** : boutons, liens et champs assez grands ; l'action principale prend toute la largeur | `∀ cible c. min(largeur(c), hauteur(c)) ≥ 44 px` | `test_U2_*` |
| U3 | **Saisie facile** : pas de zoom forcé, clavier adapté (chiffres, téléphone, e-mail, majuscules pour la référence) | `∀ champ c. police(c) ≥ 16 px` ; clavier : relecture | `test_U3_*` |
| U4 | **Légère** : aucune dépendance, aucune police ni image à télécharger | `taille(web/) ≤ 45 Kio` avant compression ; latence : F17 | `test_U4_*` |
| U5 | **Toujours claire** : pas de mode sombre, même si le téléphone est en sombre (le sombre n'inspire pas confiance) | `∀p. fond(p) = #fbf8f3` et aucune règle `prefers-color-scheme` | `test_U5_*` |
| U6 | **Lisible** en plein soleil ou avec une vue faible | `∀ texte t, fond f. contraste(t,f) ≥ 4,5` (WCAG AA) | `test_U6_*` |
| U7 | **Pas de jargon** : aucun code ni nom technique affiché | `∀p,g. texte(p,g)` sans identifiant technique | `test_U7_*` |
| U8 | **Refus expliqués** : la raison et ce qu'il faut faire, avec les limites en vigueur, près du bouton concerné | `∀ code c, g∈G. ∃ message(c,g)` | [test_messages_erreur.py](../tests/unit/test_messages_erreur.py) |
| U9 | **Aide avant l'erreur** : les limites (dates possibles, nombre de membres) sont affichées dans le formulaire | valeurs affichées = valeurs du serveur | relecture |
| U10 | **Deux langues** : malgache par défaut, français ; changement par un bouton toujours visible | `∀ clé k. ∃ T(mg,k) ∧ ∃ T(fr,k)` | `test_memes_textes_dans_les_deux_langues` |
| U11 | **Vocabulaire** : en malgache, tontine = *akandray*, président = *filoha* ; en français, « tontine » et « président » | aucun « tontine » en malgache | `test_en_malgache_on_dit_akandray_et_filoha` |
| U12 | **Transparence** : ordre des tours, cotisations, frais et versements visibles ; ✓ quand le téléphone a refait le calcul | F2, F3, F8, F13 recalculées par la page | e2e pour les données ; affichage : relecture |
| U13 | **Ton** poli et bienveillant, surtout pour les retards : personne ne doit se sentir humilié | termes interdits absents ; le reste est une exigence floue | [test_messages.py](../tests/unit/test_messages.py) et revue humaine |

- **Traduction** : [web/style.css](../web/style.css), [web/app.js](../web/app.js), [web/i18n.js](../web/i18n.js).
- **Vérifié par** : [tests/navigateur/test_mobile.py](../tests/navigateur/test_mobile.py) ouvre réellement chaque page dans Chrome,
  dans les deux langues et aux trois largeurs, avec des noms et des montants longs. Sans Chrome, ce test est sauté et signalé.
- **Ce que cela ne garantit pas** : l'essai sur de vrais téléphones Android d'entrée de gamme, les autres navigateurs, la qualité
  du malgache, et surtout la confiance ressentie. Ces points demandent une revue avec de vrais utilisateurs.
