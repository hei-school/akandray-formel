# Vericoding : acteurs à contacter et sources de revenus

État au 29 novembre 2026. Les informations viennent surtout de blogs et de communiqués :
montants, levées de fonds et conditions d'éligibilité sont **à confirmer** auprès de chaque acteur.

Le terme « vericoding » vient d'un article de septembre 2025 de la Beneficial AI Foundation et du MIT
(Max Tegmark) : du code généré par une IA **et prouvé formellement**, par opposition au « vibe coding ».
Taux de réussite mesurés : Dafny 82 %, Verus/Rust 44 %, Lean 27 %.

## Nos atouts

- Parcours : thèse sur la terminaison des programmes en virgule flottante (Université de La Réunion),
  Frama-C (plugin E-ACSL) au CEA LIST.
- Ce dépôt : la version formelle d'Akandray évite deux bugs graves présents dans la version Django
  (B1 : une référence mal recopiée bloque toute la tontine ; B2 : référence confisquée, argent perdu),
  que les tests intensifs de la version Django n'avaient pas trouvés. Voir `comparaison/RAPPORT.md`.
- HEI : un vivier d'étudiants formables à Dafny et Lean.

## 1. Être payé vite, à distance : concours de vérification formelle

| Acteur | Ce qu'on fait | Paiement |
|---|---|---|
| **Certora** (concours sur Cantina) | écrire des propriétés formelles (CVL) qui détectent des bugs injectés ou réels | cagnottes d'environ 40 000 $ ; 70 % pour les propriétés qui détectent les mutants cachés, 20 % pour les vrais bugs, 10 % de participation ; en stablecoins, ouvert à tous les pays |
| **Runtime Verification**, **Veridise** | audits formels de smart contracts | prestations ; c'est le marché qui paie le plus aujourd'hui |

C'est la voie la plus accessible depuis Madagascar : aucune présence locale requise, paiement en crypto.

## 2. Vendre une prestation ou des profils (HEI comme vivier)

- **TrustInSoft** (France) : analyse formelle de C, fondée sur Frama-C. Entrée directe grâce au passage au CEA LIST.
- **AdaCore** (SPARK) : méthodes formelles industrielles, en français.
- **Start-up du vericoding** : Harmonic, Axiom, Logical Intelligence, Code Metal, Emergence.
  Elles ont besoin de spécifications formelles et de jeux de données écrits à la main :
  une équipe HEI formée à Dafny ou Lean peut leur vendre ce travail.
- **AWS** (Automated Reasoning) : Cedar, utilisé par Akandray, vient de chez eux.
  Plutôt un partenaire de visibilité qu'un client.

TrustInSoft et AdaCore sont cités de mémoire, pas d'après la recherche.

## 3. Financement de recherche

- **ARIA Safeguarded AI** (Royaume-Uni) : appel « cybersécurité » sur les méthodes formelles assistées par l'IA.
  2,5 à 3,5 M£ par équipe « blue team », dépôts examinés chaque trimestre.
  **À vérifier** : éligibilité d'une équipe hors du Royaume-Uni, ou nécessité d'un partenaire britannique ;
  date de la prochaine échéance.
- **Beneficial AI Foundation** : auteurs du benchmark vericoding. Projet Signal Shot (vérifier le protocole
  Signal en Lean). Bon contact pour être reconnu dans le domaine ; rémunération des contributeurs non vérifiée.

## Plan recommandé

1. Publier la comparaison Akandray formel / Django comme étude de cas en anglais : c'est la preuve à montrer.
2. Faire un ou deux concours Certora : premier revenu et historique public.
3. Démarcher TrustInSoft et deux start-up du vericoding avec une offre « spécifications + preuves »
   réalisée par des équipes HEI.

## Sources

- [A benchmark for vericoding (arXiv 2509.22908)](https://arxiv.org/abs/2509.22908)
- [Max Tegmark sur X](https://x.com/tegmark/status/1973769931184644180?lang=en)
- [Signal Shot — Beneficial AI Foundation](https://www.beneficialaifoundation.org/signal-shot)
- [ATLAS (Dafny 2026, POPL)](https://popl26.sigplan.org/details/dafny-2026-papers/7/ATLAS-Automated-Toolkit-for-Large-Scale-Verified-Code-Synthesis)
- [Vericoding — Bastian Wetzel](https://bwetzel.medium.com/vericoding-formal-verification-for-ai-code-generation-06f043bc660f)
- [awesome-vericoding](https://github.com/JGalego/awesome-vericoding)
- [Emergence / VeriSoftBench](https://www.financialcontent.com/article/bizwire-2026-10-6-emergence-sets-new-state-of-the-art-in-verified-code-generation-and-formal-reasoning-topping-the-verisoftbench-leaderboard)
- [Certora GHO competition](https://github.com/Certora/gho-competition)
- [Certora Silo v2 (Cantina)](https://github.com/Certora/silo-v2-cantina-fv)
- [Guide des concours Certora](https://alexzoid.com/practical-guide-to-certora-formal-verification-contests)
- [Runtime Verification — blog](https://runtimeverification.com/blog/category/Smart%20Contracts)
- [ARIA Safeguarded AI — financement](https://www.aria.org.uk/opportunity-spaces/mathematics-for-safe-ai/safeguarded-ai/funding/)
- [ARIA — appel cybersécurité](https://iuk-business-connect.org.uk/opportunities/aria-safeguarded-ai-cybersecurity/)
- [Vericoding — ICME](https://blog.icme.io/vericoding-the-end-of-trust-me-bro-the-ai-wrote-it/)
