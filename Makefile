# Akandray — commandes principales. Tout tourne en local, sans compte LocalStack ni identifiants AWS.
PY      := .venv/bin/python
DAFNY   := .tools/dafny/dafny
COMPOSE := docker compose -f infra/docker-compose.yml
# Conteneurs, volumes et adresse du déploiement : rien ne survit d'une exécution à l'autre.
EFFACER := $(COMPOSE) down -v --remove-orphans; rm -f .local/deploiement.json

.PHONY: limites outils demarrer deployer verifier verifier-complet preuves extraire tests mutation fuzz traces latence arreter

outils:            ## environnement Python + Dafny 4.11 + TLA+ (tla2tools 1.8)
	python3 -m venv .venv && .venv/bin/pip install -q -r requirements.txt
	mkdir -p .tools && cd .tools && [ -x dafny/dafny ] || (curl -sL -o dafny.zip https://github.com/dafny-lang/dafny/releases/download/v4.11.0/dafny-4.11.0-arm64-macos-13.zip && unzip -q dafny.zip)
	cd .tools && [ -f tla2tools.jar ] || curl -sL -o tla2tools.jar https://github.com/tlaplus/tlaplus/releases/download/v1.8.0/tla2tools.jar

demarrer: arreter  ## repart d'une pile VIDE : PostgreSQL + PgBouncer + faux Vola/drand + LocalStack 4.14.0
	$(COMPOSE) up -d --build

limites:           # valeurs incorrectes : on s'arrête AVANT d'effacer la pile
	@PYTHONPATH=src $(PY) -c "import akandray.core.tontine"

deployer: limites demarrer ## Lambdas, API Gateway, S3, Secrets Manager, EventBridge, SNS sur LocalStack
	$(PY) infra/deploy.py

verifier:          ## preuves, modèles, Cedar, tests (sans Docker)
	scripts/verify.sh

# Le scénario complet se vérifie sur les limites de référence, pas sur un réglage local.
verifier-complet: export PREMIERE_ECHEANCE_MIN_JOURS := 14
verifier-complet: export PREMIERE_ECHEANCE_MAX_MOIS := 12
verifier-complet: export NB_MEMBRES_MIN := 5
verifier-complet: export NB_MEMBRES_MAX := 10
verifier-complet: deployer  ## + pgTAP, concurrence, bout en bout, traces, fuzzing ; efface la pile à la fin
	scripts/verify.sh --complet; r=$$?; $(EFFACER); exit $$r

preuves:
	$(DAFNY) verify --warn-contradictory-assumptions core/dafny/Akandray.dfy

extraire:          ## régénère le Python à partir du Dafny prouvé
	$(DAFNY) translate py --no-verify --include-runtime --output src/akandray/generated/akandray core/dafny/Akandray.dfy

tests:
	PYTHONPATH=src $(PY) -m pytest -q tests/unit tests/libres

mutation:
	scripts/mutation.sh

fuzz:
	scripts/fuzz.sh 200000

traces:
	$(PY) scripts/verifier_traces.py

latence:
	$(PY) scripts/latence.py 100 1

arreter:           ## supprime conteneurs ET données locales
	$(EFFACER)
