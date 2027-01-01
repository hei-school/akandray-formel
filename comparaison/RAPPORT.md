# Comparaison : `akandray-formel` (ce dépôt) et `../akandray` (Django)

Les deux projets implémentent le même cahier des charges, avec le même modèle (Claude Opus 5.5).
`../akandray` a été fait en 17 minutes sans méthode formelle, puis testé de façon intensive
(150 tontines aléatoires contre un oracle, rapport `bugs.md` avec 7 bugs). Ce dépôt suit le
cours (spécification en logique, Dafny, TLC, Cedar, pgTAP, tests de propriétés).

Chaque bug ci-dessous est **démontré par un script qui exécute le vrai code**, avec des
données qui peuvent réellement se produire. Les démonstrations ne modifient pas `../akandray`
(base SQLite de test temporaire) :

```sh
../akandray/.venv/bin/python comparaison/demo_django.py          # B1, B2, B3 sur ../akandray
PYTHONPATH=src .venv/bin/python comparaison/demo_formel.py       # les mêmes scénarios ici
```

## Tous les bugs

Origine : **N** (B1–B4) = trouvé par cette comparaison ; **K** = déjà listé dans `../akandray/bugs.md` ;
**N1–N5** = trouvés en séance 2 par les propriétés de totalité et la couverture des assertions implicites
(`seance-2/`), puis rejoués sur les deux projets (`demo_django.py`, `demo_formel.py`).
Gravité : 🔴 grave, 🟠 moyenne, 🟡 faible, 🟢 sans conséquence. « Ce qui est touché » dit quelle règle du cahier des charges est violée.
Sûreté / sécurité au sens du cours : la sûreté suppose un environnement sans attaquant (erreurs, pannes, délais) ; la sécurité suppose un attaquant qui choisit ses actions.

| # | Bug | Gravité | Ce qui est touché | Sûreté / sécurité | Scénario de reproduction | akandray | akandray-formel |
|---|---|---|---|---|---|---|---|
| B1 (N) | Une référence mal recopiée bloque le versement de toute la tontine, sans limite de temps ; le fautif n'est pas signalé en retard | 🔴 grave | argent bloqué : aucun versement tant qu'un administrateur n'intervient pas | Sûreté (aussi sécurité : un membre peut le provoquer exprès avec une référence inventée) | 5 membres paient 20 000 Ar ; l'un recopie `MP261215.1802.E77105` en `…E77150` ; à l'échéance, puis à J+7, le versement est refusé (« cotisations en attente ») | **présent** (reproduit) | absent (testé) |
| B2 (N) | Un membre déclare la référence d'un autre avant lui : la victime ne peut plus la déclarer, son argent n'est reversé à personne, elle reçoit un SMS de retard | 🔴 grave | argent perdu pour la victime (et SMS de retard injustifié) | Sécurité (membre malhonnête qui lit le SMS d'un autre) | Soa paie 20 000 Ar la veille (`MP261214.1930.K55821`) ; Rabe, qui voit son SMS, déclare la référence en premier ; Soa obtient « référence déjà déclarée » ; Akandray reçoit 80 000 Ar, la cagnotte en contient 60 000 | **présent** (reproduit) | absent (vérifié sur le modèle TLA+, et testé) |
| B3 (N) | Tontine complétée juste avant la 1re échéance : un membre « gagne » 0 Ar et perd son tour | 🔴 grave | argent d'un membre transféré aux autres : il cotise 80 000 Ar et reçoit 0 Ar | Sûreté | le dernier ami accepte à 23h40 le jour de la 1re échéance, le trésorier l'admet ; personne n'a pu cotiser ; au tirage, un membre reçoit 0 Ar | **présent** (reproduit) | **corrigé en séance 2** (défaut de la spécification ; F15b avec Δ = 14 jours, **choix humain fait manuellement**) |
| K1 | Cotisation confirmée après le dernier versement, jamais reversée | 🔴 grave | argent perdu pour le payeur | Sûreté | paiement du dernier mois rejeté, versements terminés, puis Vola retrouve le paiement et l'admin le confirme : 10 000 Ar restent chez Akandray | présent (signalé dans `bugs.md`) | absent (prouvé en Dafny, et testé) |
| K2 | Admission après la 1re date limite : démarrage avec un tour 1 vide | 🔴 grave | argent d'un membre transféré aux autres (même effet que B3) | Sûreté | le trésorier admet le dernier membre entre minuit et le passage de la tâche planifiée (10 min) | présent (signalé dans `bugs.md`) | absent (testé), mais voir B3 |
| K3 = B4 | Un invité peut répondre après la 1re date limite | 🟢 sans conséquence | aucun : l'admission reste refusée | Sûreté | l'invité répond 2 minutes après minuit, avant le passage de la tâche planifiée | présent (signalé dans `bugs.md`) | **présent** (reproduit), **corrigé en séance 2** (la date est vérifiée) |
| K4 | Le journal public montre deux fois une cotisation confirmée, annulée puis reconfirmée | 🟠 moyenne | transparence : le journal ne correspond plus aux versements | Sûreté | confirmer, annuler, reconfirmer une cotisation : elle apparaît 2 fois | présent (signalé dans `bugs.md`) | absent (par construction : aucune opération n'annule un crédit) |
| K5 | Une cotisation annulée reste affichée comme reçue dans le journal | 🟠 moyenne | transparence : même effet | Sûreté | confirmer puis annuler : la somme du journal dépasse les versements | présent (signalé dans `bugs.md`) | absent (par construction, même raison) |
| K6 | Deux membres d'une même tontine ont le même pseudonyme | 🟡 faible | lisibilité du journal anonymisé (pas l'anonymat lui-même) | Sûreté | tontine de 10 membres : 70 connexions sur 200 montrent deux membres homonymes | présent (signalé dans `bugs.md`) | absent (testé : propriété Hypothesis) |
| K7 | Deux tontines différentes ont le même pseudonyme | 🟡 faible | lisibilité du journal anonymisé | Sûreté | 100 tontines : au moins une collision | présent (signalé dans `bugs.md`) | absent (testé : propriété Hypothesis) |
| N1 | Flux public bloqué au-delà de 2 700 membres sur la plateforme (`while True` sans nom libre) | 🟠 moyenne | disponibilité : `GET /flux` ne répond plus, pour tout le monde | Sûreté | 300 tontines de 10 membres : la pseudonymisation du 2 701e membre ne termine pas | absent (pas de recherche d'unicité ; c'est la cause de K6) | **présent** (reproduit), **corrigé en séance 2** (sondage borné) |
| N2 | Échéance d'un tour hors de 1..N : une date fausse, sans erreur | 🟡 faible (latent : aucun appelant ne le fait) | calendrier | Sûreté | `deadline(0)` / `limite(0)` | **présent** (reproduit : un mois avant la 1re échéance) | **présent** (reproduit : échéance du dernier tour, via `x[-1]`), **corrigé en séance 2** |
| N3 | Ronde de la balise calculée en flottant ; période 0 : `ZeroDivisionError` | 🟢 hors domaine (instants ≤ 2100) | tirage vérifiable | Sûreté | instant 2^60 + 2, période 3 | non applicable (pas de balise publique) | **présent** (reproduit), **corrigé en séance 2** (`//`, précondition) |
| N4 | `RecursionError` non déclarée sur une donnée très imbriquée | 🟢 hors domaine | sérialisation canonique de la chaîne d'empreintes | Sûreté | liste imbriquée 5 000 fois | non applicable (pas de chaîne d'empreintes) | **présent** (reproduit), **corrigé en séance 2** (profondeur ≤ 64, `TypeError`) |
| N5 | Rappels « deux jours avant » jamais exécutés par les tests | — (test manquant, code juste) | exigence non vérifiée | Sûreté | — | testé par le projet | non testé, **testé en séance 2** |

Vocabulaire des deux dernières colonnes :
- **reproduit** : un scénario exécuté sur le vrai code montre le bug (`demo_django.py`, `demo_formel.py`) ;
- **signalé dans `bugs.md`** : bug trouvé et reproduit par les tests de `../akandray`, non rejoué ici ;
- **testé** : le scénario ou une propriété aléatoire a été exécuté sans faire apparaître le bug. Ce n'est pas une garantie pour toutes les entrées ;
- **vérifié sur le modèle TLA+** : TLC a exploré tous les entrelacements du modèle, mais le code n'est pas prouvé conforme au modèle ;
- **prouvé en Dafny** : preuve pour toutes les entrées, sur le module de calcul ; le code Python extrait et son adaptateur sont seulement testés ;
- **par construction** : le code n'a aucune opération capable de produire le bug.

## B1 — Une faute de frappe dans la référence bloque la tontine entière

**Données.** Tontine de 5 collègues, 20 000 Ar par mois, 1re échéance le 15/12/2026. Les 5
paient à temps. Randria Hery recopie la référence de son SMS Orange `MP261215.1802.E77105` en
inversant les deux derniers chiffres : `…E77150`. C'est une erreur courante quand on recopie un
SMS sur un petit écran.

**Ce que fait `../akandray`** (sortie de `demo_django.py`) :
```
[B1] versement du tour 1 refusé : « Des cotisations de ce tour sont encore en attente de vérification. »
[B1] J+7 : la déclaration erronée est toujours « pending » ; aucun versement ; 80 000 Ar confirmés attendent chez Akandray.
[B1] SMS de retard pour Randria Hery : False (sa déclaration en attente compte comme payée)
```

**Cause.**
- `payout_preview` bloque le versement tant qu'une cotisation du tour est `PENDING`.
- `verify_with_vola` ignore une référence que Vola ne connaît pas (404 → `continue`). Rien ne la fait jamais sortir de l'attente, sauf un administrateur qui la rejette à la main.
- `member_standing` compte une déclaration en attente pour son montant **déclaré**. Le membre n'est donc pas signalé en retard.

**Conséquences.**
- Le cahier des charges exige que le versement ait lieu « quand même, à la date prévue, avec ce qui a été collecté ». Ce n'est pas le cas.
- Un membre malhonnête obtient le même effet exprès : en déclarant une référence inventée avec un gros montant, il bloque le versement et évite le SMS de retard.

**Ce dépôt** : le versement a lieu à l'échéance avec les 80 000 Ar confirmés. Hery est
signalé en retard à J+1, sa référence fautive est rejetée provisoirement à J+3. Quand il
déclare la bonne référence, il est crédité et son retard est **annulé par contre-écriture**,
car Orange montre qu'il avait payé avant l'échéance. Ce comportement découle de F6/F16
(vivacité de la synchronisation, « FAILED jamais définitif », délais).

## B2 — Référence « confisquée » : l'argent de la victime est perdu

**Données.** C'est le scénario de la séance 11 du cours. Ravelo Soa paie 20 000 Ar la veille
de l'échéance (`MP261214.1930.K55821`). Rabe Tiana, membre de la même tontine, voit le SMS
sur son téléphone et déclare la référence le premier.

**Ce que fait `../akandray`** :
```
[B2] la victime ne peut plus déclarer SA référence : « Cette référence de transaction a déjà été déclarée. »
[B2] la déclaration de l'attaquant est « rejected » (Vola : autre numéro) — bien vu, mais la référence reste prise pour toujours.
[B2] reçu par Akandray : 80000 Ar ; cagnotte du tour 1 : 60000 Ar ; 20000 Ar de Soa ne seront reversés à personne.
[B2] Ravelo Soa, qui a payé à temps, reçoit un SMS de retard : True
```

**Cause.**
- L'unicité porte sur la **déclaration** (`Payment.om_reference unique`) au lieu du **crédit**.
- Le contrôle du payeur (`tx.sender != p.member.phone`) arrête bien le vol, mais trop tard : la référence est déjà occupée par la déclaration rejetée.

Rien n'empêche non plus un membre d'une **autre** tontine de faire la même chose, puisque
l'unicité est globale. La même cause bloque aussi un honnête : un membre de deux tontines qui
déclare sa référence dans la mauvaise ne peut plus jamais la déplacer.

**Conséquences.** La règle « l'argent des membres ne doit jamais être perdu » est violée.
La victime est en plus traitée comme une retardataire, alors que le cahier des charges demande
que personne ne se sente humilié.

**Ce dépôt** : plusieurs déclarations d'une même référence sont admises. Seul le **crédit**
est unique, garanti par l'index `credit_reference_unique` et le lemme Dafny `TryCreditIdempotent`.
**Mise à jour du 1er janvier 2027.** Ce dépôt comparait le numéro du payeur à celui du déclarant, ce qui
arrêtait l'attaque. La vraie API de Vola ne donne pas ce numéro : ce contrôle a été retiré. Désormais le
**premier** déclarant est crédité. Dans ce scénario, Rabe reçoit donc le crédit de Soa, dont la déclaration
est rejetée (« deja_creditee »). L'argent reste dans la cagnotte, mais au nom du mauvais membre, et Soa peut
être signalée en retard. Si Soa déclare en premier, l'attaque échoue. Risque accepté : F7 et
[docs/03-menaces.md](../docs/03-menaces.md).

## B3 — Démarrage le soir de la première échéance (présent dans les DEUX)

**Données.** Le dernier ami accepte l'invitation à 23h40 le jour de la première échéance, et le
trésorier l'admet aussitôt. Personne n'a pu cotiser : on ne cotise qu'une tontine démarrée.

**`../akandray`** :
```
[B3] tontine démarrée à 23h40 le jour de la 1re échéance ; tirage du tour 1 : Rasoa Hanta reçoit 0 Ar et ne pourra plus être tiré au sort.
```
**Ce dépôt** (`demo_formel.py`) :
```
  OK   la tontine démarre (admission avant minuit acceptée)
  ÉCHEC tour 1 : le bénéficiaire reçoit 0 Ar
```

**Cause commune.** Le cahier des charges fixe la première échéance à la création, et la
tontine démarre quand elle est complète. Aucune des deux implémentations n'exige de délai
entre le démarrage et la première échéance.

`../akandray` impose 7 jours entre la *création* et la première échéance, ce qui ne protège
pas d'un démarrage tardif. Dans ce dépôt, `admettre` refuse seulement **après** l'échéance
(c'est ce qui corrige le bug n°2 de `bugs.md`), pas juste avant.

**Pourquoi la vérification formelle ne l'a pas vu.** F1 (« chaque membre reçoit la cagnotte
exactement une fois ») est vraie : le membre reçoit bien une cagnotte, de 0 Ar. Le défaut est
**dans la spécification**. Aucune formule ne dit qu'un membre doit recevoir une cagnotte
alimentée. C'est exactement le risque que le cours signale : une spécification incomplète est
satisfaite par un comportement inacceptable.

**Corrections possibles, à trancher avec le client :**
- refuser l'admission qui compléterait la tontine moins de N jours avant la première échéance ;
- ou décaler tout le calendrier d'un mois ;
- ou ne pas tirer au sort un tour dont la cagnotte est nulle.

## B4 — Réponse à une invitation après la première date limite (présent dans les DEUX, corrigé ici en séance 2)

`../akandray` l'a déjà signalé (n°3 de `bugs.md`). Ce dépôt a le même défaut : `repondre_invitation`
ne vérifie pas l'échéance, seulement le statut, qui ne passe à « expirée » qu'au passage horaire
de l'échéancier. **Sans conséquence sur l'argent** : `admettre` refuse après l'échéance, et la
base refuse toute admission après le démarrage.

**Corrigé en séance 2** : `repondre_invitation` vérifie la date comme `admettre`
(`maintenant > échéance(1) − Δ` → `admissions_closes`), au lieu de se fier au statut.
Test : `tests/unit/test_tontine.py::test_B4_pas_de_reponse_apres_la_cloture_des_admissions`.

## Les 7 bugs de `bugs.md` appliqués à ce dépôt

| n° | Bug de `../akandray` | Ici |
|---|---|---|
| 1 | Cotisation confirmée après le dernier versement, jamais reversée | **absent** : crédit affecté au « tour N+1 » → ordre de remboursement (F2d, `ConservationAtEnd` prouvé ; test `test_credit_declare_avant_la_fin_et_confirme_apres_est_rembourse`) |
| 2 | Admission après la première date limite | **absent** : `admettre` refuse si `maintenant > limite(1)` (voir B3 pour la limite de ce correctif) |
| 3 | Réponse après la première date limite | **présent** (B4), corrigé en séance 2 |
| 4 | Le journal montre deux fois une cotisation confirmée, annulée puis reconfirmée | **absent** : un crédit est unique et n'est jamais annulé (seuls les retards et les exécutions de versement ont une contre-écriture) |
| 5 | Cotisation annulée affichée comme reçue | **absent**, même raison |
| 6 | Deux membres d'une tontine avec le même pseudonyme (35 % des connexions) | **absent** : pseudonymes distincts par construction (`test_pseudonymes_distincts_dans_une_session`) |
| 7 | Deux tontines avec le même pseudonyme | **absent**, même raison |

## Différences de conception (pas des bugs démontrables par une entrée)

| Sujet | `../akandray` | ce dépôt |
|---|---|---|
| Tirage | `secrets.SystemRandom` sur le serveur : imprévisible pour les membres, mais **Akandray peut relancer un tirage** et personne ne peut le vérifier | balise publique (drand) après l'échéance : le membre recalcule le tirage dans son navigateur (hypothèses H-BAL-1/2) |
| Statut Vola | l'API supposée n'a pas de statut : toute réponse 200 est un paiement reçu | `VERIFYING/SUCCEEDED/FAILED` non monotone, modélisé dans TLA+ (vraie API) |
| Payeur absent de la réponse Vola | `if tx.sender and …` : si Vola n'envoie pas le numéro, **aucun contrôle** | **aucun contrôle non plus** : la vraie API ne donne jamais ce numéro |
| Rattachement d'un paiement au mois | heure de **déclaration** dans l'application : un paiement Orange à 23h50 déclaré à 0h10 est en retard | heure du **paiement Orange** rapportée par Vola |
| Historique | ajout seul par le code et des déclencheurs PostgreSQL ; pas d'empreintes | ajout seul + chaîne d'empreintes + ancrage S3 Object Lock : une falsification par un administrateur est détectable |
| Simplicité | serveur Django, déploiement Render prêt, 3 500 lignes | 7 Lambdas, preuves et modèles, beaucoup plus lourd |

## Ce que cette comparaison montre

- **Les deux bugs d'argent nouveaux (B1, B2) échappent aux tests intensifs de `../akandray`.**
  - Son oracle calcule les cagnottes à partir des cotisations *déclarées et vérifiées*. Il partage donc les hypothèses du code.
  - Aucune de ses 150 simulations ne fait recopier une référence de travers, ni déclarer la référence d'un autre.
  - Dans ce dépôt, ces deux cas sont couverts par des propriétés écrites avant le code et vérifiées sur tous les entrelacements (TLC) :
    - F7, correspondance : tout crédit va à celui qui a payé (**affaiblie** depuis : au premier déclarant, voir B2) ;
    - F6 / `ArgentJamaisPerdu` : un paiement déclaré finit crédité (au premier déclarant) ;
    - F16 : FAILED n'est jamais définitif, et un rejet est définitif dans les cas prévus.
- **B3 échappait aux deux approches** (corrigé depuis en séance 2, Δ = 14 jours, choix humain). Une preuve ne vaut que ce que vaut la spécification : aucune formule n'exigeait qu'un tour ait une cagnotte. La ligne à ajouter à la spécification serait du type :
  ```
  ∀T. démarrée(T) → démarrage(T) ≤ échéance(T,1) − Δ
  ```
- B4 est commun et sans gravité ; corrigé ici en séance 2.
