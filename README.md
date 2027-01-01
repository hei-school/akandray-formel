# Akandray — tontine par Orange Money, spécifiée et vérifiée

Implémentation du [cahier des charges](Akandray%20-%20Cahier%20des%20charges.pdf) dans l'esprit du
[cours](Akandray%20-%20Cours.pdf) : la spécification est écrite en logique du premier ordre,
puis traduite vers l'outil adapté à chaque exigence. On prouve ce qui coûte cher, on
vérifie les modèles pour les protocoles, on teste partout, et on s'appuie sur des briques
éprouvées en spécifiant leur contrat d'usage.

**Pour savoir quoi lire afin de juger le niveau de confiance : [CONFIANCE.md](CONFIANCE.md).**

## Démarrage (tout en local, sans compte LocalStack ni identifiants AWS)

```sh
make outils            # venv Python, Dafny 4.11, TLA+ (une fois)
make verifier          # preuves Dafny, TLC, équivalence Cedar, tests (≈ 5 min, sans Docker)
make deployer          # pile VIDE (éphémère) : PostgreSQL+PgBouncer, faux Vola, LocalStack 4.14.0, puis déploiement
make verifier-complet  # + pgTAP, concurrence, bout en bout, traces, fuzzing, puis tout est effacé
```
Application web : http://localhost:4566/akandray-web/index.html (identifiants admin dans `.local/deploiement.json`).

LocalStack est épinglé sur **4.14.0**, dernière version avant les versions 2026.x qui
exigent un compte. Les scripts forcent `http://localhost:4566` et des identifiants factices
(`test`), et ignorent `~/.aws` : aucun appel ne peut partir vers un vrai compte AWS.

## Architecture

```
navigateur ──► API Gateway ──► λ connexion (jetons EdDSA, scrypt)
                         └──► λ api ──invoke──► λ authz (Cedar, point de décision, journal)
                                 │                        │
                                 └──────► PgBouncer (transaction) ──► PostgreSQL (ajout seul, chaîne d'empreintes)
EventBridge ─► λ sync_vola ──► faux Vola        λ versement ──► module Dafny extrait + balise drand
            ─► λ notifications ──► SNS (SMS), SES      λ ancrage ──► S3 Object Lock
```

| Dossier | Contenu |
|---|---|
| [docs/](docs) | exigences classées, spécification FOL, hypothèses, menaces, rapport |
| [core/dafny/](core/dafny) | module de calcul prouvé (source de vérité) |
| [src/akandray/generated/](src/akandray/generated) | Python **extrait** de Dafny (ne pas modifier) |
| [src/akandray/core/](src/akandray/core) | logique pure : registre, tontine, Vola, tirage, pseudonymes |
| [src/akandray/lambdas/](src/akandray/lambdas) | les 7 Lambdas |
| [models/](models) | TLA+, Cedar (référence + preuve d'équivalence), ProVerif |
| [db/](db) | schéma PostgreSQL et tests pgTAP |
| [tests/](tests) | propriétés, libres (comparaison de mutation), intégration, bout en bout |
| [infra/](infra) | docker-compose, déploiement LocalStack, politiques IAM |
| [web/](web) | application mobile d'abord, malgache/français, 21 Kio |
