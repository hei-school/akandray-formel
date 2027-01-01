--------------------------- MODULE VolaSync ---------------------------
(***************************************************************************)
(* Synchronisation Akandray <-> Vola (séance 8).                           *)
(*                                                                         *)
(* Traduction en TLA+ des formules de docs/01-specification.md :           *)
(*   F5  ∀c,t1,t2. crédit(c,t1) ∧ crédit(c,t2) → t1 = t2   (PasDeDoubleCredit) *)
(*   F6  ∀c,t. déclaration(c,t) → ∃t'≥t. crédit(c,t') ∨ rejet(c,t')  (Vivacite) *)
(*   F7  (faible) crédit(m,r) → r payée ∧ m premier déclarant (Correspondance) *)
(*       La forme forte, « m a payé r », est FAUSSE avec la vraie API de     *)
(*       Vola : CorrespondanceForte, violée par VolaSync_sans_payeur.cfg.    *)
(*   F16 contrat Vola : on n'interroge Vola que sur une référence déclarée ; *)
(*       FAILED n'est jamais définitif (FAILED -> SUCCEEDED possible).     *)
(*                                                                         *)
(* Hypothèses fournisseur (docs/02-hypotheses.md) traduites en axiomes :   *)
(*   H-VOLA-1 SUCCEEDED n'est possible qu'après le paiement Orange.         *)
(*   H-VOLA-3 Statuts : VERIFYING -> SUCCEEDED | FAILED ; FAILED -> SUCCEEDED ;*)
(*            SUCCEEDED est final.                                         *)
(*   H-VOLA-5 Une référence appartient au premier email transmis ; Vola ne *)
(*            dit pas qui a payé.                                          *)
(*   H-AWS-1  Une Lambda peut être tuée à tout moment (Panne) et une       *)
(*            invocation planifiée peut chevaucher la précédente (Workers). *)
(*                                                                         *)
(* Deux constantes réintroduisent les bogues de conception :               *)
(*   MarquageSepare  : « vérifier puis créditer, puis marquer traité » en  *)
(*                     plusieurs transactions -> double crédit (F5).       *)
(*   SansOrdre       : on crédite un déclarant sans vérifier qu'il est le  *)
(*                     premier -> même la F7 faible est fausse.            *)
(***************************************************************************)
EXTENDS Integers, Sequences, FiniteSets

CONSTANTS Membres, Refs, Workers, Aucun, Timeout, MaxTime,
          MarquageSepare, SansOrdre

Decls == Membres \X Refs
Statuts == {"ABSENT", "VERIFYING", "SUCCEEDED", "FAILED"}

VARIABLES
    payeur,    \* [Refs -> Membres \cup {Aucun}] : qui a réellement payé chez Orange
    vola,      \* [Refs -> Statuts]                : statut dans Vola (ABSENT = pas enregistrée)
    premier,   \* [Refs -> Membres \cup {Aucun}] : premier déclarant, dont l'email est transmis à Vola
    declT,     \* [Decls -> -1..MaxTime]           : instant de déclaration (-1 = pas déclarée)
    credits,   \* Seq(Decls)                       : journal des crédits (ajout seul)
    traite,    \* SUBSET Decls : marque « traité » (seulement si MarquageSepare)
    rejets,    \* SUBSET Decls : rejets (provisoires ou définitifs)
    definitifs,\* SUBSET Decls : rejets définitifs (référence déjà créditée)
    pc, cur, obs,  \* état local de chaque Lambda de synchronisation
    temps

vars == <<payeur, vola, premier, declT, credits, traite, rejets, definitifs, pc, cur, obs, temps>>

CreditSet == { credits[i] : i \in 1..Len(credits) }
RefsCreditees == { d[2] : d \in CreditSet }

\* Une déclaration n'est plus relue que si elle est créditée ou rejetée
\* DÉFINITIVEMENT. (Première version : « d[2] \in RefsCreditees » ; TLC a
\* montré qu'une déclaration d'une référence créditée à un AUTRE membre
\* n'était alors jamais traitée — violation de Vivacite, docs/04-rapport.md.)
Fini(d) ==
    IF MarquageSepare THEN d \in traite
    ELSE d \in CreditSet \/ d \in definitifs

TypeOK ==
    /\ payeur \in [Refs -> Membres \cup {Aucun}]
    /\ vola \in [Refs -> Statuts]
    /\ premier \in [Refs -> Membres \cup {Aucun}]
    /\ declT \in [Decls -> -1..MaxTime]
    /\ traite \subseteq Decls /\ rejets \subseteq Decls /\ definitifs \subseteq rejets
    /\ pc \in [Workers -> {"libre", "lu", "a_marquer"}]
    /\ temps \in 0..MaxTime

Init ==
    /\ payeur = [r \in Refs |-> Aucun]
    /\ vola = [r \in Refs |-> "ABSENT"]
    /\ premier = [r \in Refs |-> Aucun]
    /\ declT = [d \in Decls |-> -1]
    /\ credits = << >>
    /\ traite = {} /\ rejets = {} /\ definitifs = {}
    /\ pc = [w \in Workers |-> "libre"]
    /\ cur = [w \in Workers |-> CHOOSE d \in Decls : TRUE]
    /\ obs = [w \in Workers |-> "ABSENT"]
    /\ temps = 0

(* ---------------- Environnement : membres, Orange, Vola ---------------- *)

Payer(m, r) ==
    /\ payeur[r] = Aucun
    /\ payeur' = [payeur EXCEPT ![r] = m]
    /\ UNCHANGED <<vola, premier, declT, credits, traite, rejets, definitifs, pc, cur, obs, temps>>

\* Un membre déclare une référence. N'importe quelle référence : un membre
\* malhonnête peut déclarer la référence d'un autre (attaquant de la séance 11).
\* Limite du modèle (temps borné) : on ne déclare que si le délai de rejet
\* tombe dans l'horizon 0..MaxTime ; sinon TLC exhibe une fausse violation de
\* Vivacite où le temps s'arrête avant le délai (contre-exemple lu, docs/04).
Declarer(m, r) ==
    /\ declT[<<m, r>>] = -1
    /\ temps + Timeout <= MaxTime
    /\ declT' = [declT EXCEPT ![<<m, r>>] = temps]
    /\ premier' = IF premier[r] = Aucun THEN [premier EXCEPT ![r] = m] ELSE premier
    /\ UNCHANGED <<payeur, vola, credits, traite, rejets, definitifs, pc, cur, obs, temps>>

\* H-VOLA-1 et H-VOLA-3 : vérification asynchrone auprès d'Orange. FAILED signifie
\* « pas encore retrouvé » : possible même si le paiement existe, ou n'existe pas.
VolaStatut(r) ==
    /\ \/ vola[r] = "VERIFYING" /\ vola' = [vola EXCEPT ![r] = "FAILED"]
       \/ vola[r] \in {"VERIFYING", "FAILED"} /\ payeur[r] # Aucun
          /\ vola' = [vola EXCEPT ![r] = "SUCCEEDED"]
    /\ UNCHANGED <<payeur, premier, declT, credits, traite, rejets, definitifs, pc, cur, obs, temps>>

Tic ==
    /\ temps < MaxTime
    /\ temps' = temps + 1
    /\ UNCHANGED <<payeur, vola, premier, declT, credits, traite, rejets, definitifs, pc, cur, obs>>

(* ---------------- Lambda de synchronisation (une par Worker) ----------- *)

\* Seule la première déclaration d'une référence est transmise à Vola
\* (decision_sync.premieres_declarations).
Transmise(d) == SansOrdre \/ premier[d[2]] = d[1]

\* Lecture : F16 — seule une référence DÉCLARÉE est envoyée à Vola. Si Vola ne la
\* connaît pas (ABSENT), elle y est enregistrée et la réponse est VERIFYING.
Lire(w, d) ==
    /\ pc[w] = "libre"
    /\ declT[d] >= 0 /\ ~Fini(d)
    /\ cur' = [cur EXCEPT ![w] = d]
    /\ vola' = IF Transmise(d) /\ vola[d[2]] = "ABSENT" THEN [vola EXCEPT ![d[2]] = "VERIFYING"] ELSE vola
    /\ obs' = [obs EXCEPT ![w] = IF Transmise(d) THEN vola'[d[2]] ELSE "ABSENT"]
    /\ pc' = [pc EXCEPT ![w] = "lu"]
    /\ UNCHANGED <<payeur, premier, declT, credits, traite, rejets, definitifs, temps>>

\* Décision (decision_sync.decider). Version corrigée : une seule transaction, sous
\* le verrou de la chaîne et l'index unique sur la référence créditée : on
\* RE-vérifie qu'aucun crédit n'existe pour la référence au moment d'écrire.
Decider(w) ==
    LET d == cur[w]
        succes == obs[w] = "SUCCEEDED"
        delai == temps - declT[d] >= Timeout IN
    /\ pc[w] = "lu"
    /\ IF MarquageSepare THEN
          IF succes
          THEN /\ credits' = Append(credits, d)
               /\ pc' = [pc EXCEPT ![w] = "a_marquer"]
               /\ UNCHANGED <<rejets, definitifs>>
          ELSE /\ pc' = [pc EXCEPT ![w] = "libre"]
               /\ rejets' = IF delai THEN rejets \cup {d} ELSE rejets
               /\ UNCHANGED <<credits, definitifs>>
       ELSE
          /\ pc' = [pc EXCEPT ![w] = "libre"]
          /\ IF d \in CreditSet                       \* Terminer : déjà créditée par elle-même
             THEN UNCHANGED <<credits, rejets, definitifs>>
             ELSE IF d[2] \in RefsCreditees           \* deja_creditee : rejet définitif
             THEN /\ definitifs' = definitifs \cup {d}
                  /\ rejets' = rejets \cup {d}
                  /\ credits' = credits
             ELSE IF succes
             THEN credits' = Append(credits, d) /\ UNCHANGED <<rejets, definitifs>>
             ELSE \* délai dépassé sans succès : rejet PROVISOIRE (on continue à relire)
                  /\ rejets' = IF delai THEN rejets \cup {d} ELSE rejets
                  /\ UNCHANGED <<credits, definitifs>>
    /\ UNCHANGED <<payeur, vola, premier, declT, traite, cur, obs, temps>>

Marquer(w) ==
    /\ pc[w] = "a_marquer"
    /\ traite' = traite \cup {cur[w]}
    /\ pc' = [pc EXCEPT ![w] = "libre"]
    /\ UNCHANGED <<payeur, vola, premier, declT, credits, rejets, definitifs, cur, obs, temps>>

\* H-AWS-1 : la Lambda est tuée ; son état local est perdu, la base est intacte.
Panne(w) ==
    /\ pc[w] \in {"lu", "a_marquer"}
    /\ pc' = [pc EXCEPT ![w] = "libre"]
    /\ UNCHANGED <<payeur, vola, premier, declT, credits, traite, rejets, definitifs, cur, obs, temps>>

Next ==
    \/ \E m \in Membres, r \in Refs : Payer(m, r) \/ Declarer(m, r)
    \/ \E r \in Refs : VolaStatut(r)
    \/ \E w \in Workers : \/ \E d \in Decls : Lire(w, d)
                          \/ Decider(w) \/ Marquer(w) \/ Panne(w)
    \/ Tic

\* Équité : la planification (EventBridge) relance la synchronisation, chaque
\* déclaration finit par être relue (SF), le temps avance.
\* H-AWS-2 (ajoutée après lecture d'un contre-exemple de TLC, voir
\* docs/04-rapport.md) : une Lambda n'est pas tuée à CHAQUE invocation pour
\* toujours. Avec seulement WF sur Decider, TLC exhibe la boucle infinie
\* Lire -> Panne -> Lire -> Panne ... qui viole Vivacite. D'où SF sur Decider.
\* Second affinement (autre contre-exemple de TLC) : SF « par Lambda » ne suffit
\* pas, car la Lambda peut décider infiniment souvent pour m2 tout en étant tuée
\* à chaque fois qu'elle traite m1. H-AWS-2 porte donc sur CHAQUE déclaration :
\* son traitement n'est pas interrompu indéfiniment.
DeciderPour(w, d) == cur[w] = d /\ Decider(w)
Fairness ==
    /\ \A d \in Decls : SF_vars(\E w \in Workers : Lire(w, d))
    /\ \A d \in Decls : SF_vars(\E w \in Workers : DeciderPour(w, d))
    /\ \A w \in Workers : SF_vars(Marquer(w))
    /\ WF_vars(Tic)

Spec == Init /\ [][Next]_vars /\ Fairness

(* ---------------------------- Propriétés ------------------------------- *)

PasDeDoubleCredit ==                                                   \* F5
    \A i, j \in 1..Len(credits) : i # j => credits[i][2] # credits[j][2]

Correspondance ==                                                      \* F7
    \A i \in 1..Len(credits) :
        LET m == credits[i][1]  r == credits[i][2] IN
        payeur[r] # Aucun /\ premier[r] = m /\ declT[<<m, r>>] >= 0

\* La F7 d'origine. Elle N'EST PAS garantie : un membre qui déclare en premier la
\* référence d'un autre est crédité. Risque accepté (docs/03-menaces.md).
CorrespondanceForte ==
    \A i \in 1..Len(credits) : payeur[credits[i][2]] = credits[i][1]

ContratVola ==                                                         \* F16
    \A w \in Workers : pc[w] # "libre" => declT[cur[w]] >= 0

Vivacite ==                                                            \* F6
    \A d \in Decls : (declT[d] >= 0) ~> (d \in CreditSet \/ d \in rejets)

\* « L'argent des membres ne doit jamais être perdu » : un paiement réussi et déclaré
\* finit toujours crédité... au premier déclarant, pas forcément à celui qui a payé.
ArgentJamaisPerdu ==
    \A r \in Refs :
        (premier[r] # Aucun /\ vola[r] = "SUCCEEDED") ~> (<<premier[r], r>> \in CreditSet)

Borne == Len(credits) <= 3
=============================================================================
