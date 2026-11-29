# PostgreSQL 16 (à la place de Neon en local) + pgTAP pour les tests d'immutabilité.
FROM postgres:16
RUN apt-get update \
 && apt-get install -y --no-install-recommends postgresql-16-pgtap \
 && rm -rf /var/lib/apt/lists/*
COPY schema.sql /docker-entrypoint-initdb.d/10-schema.sql
COPY tests /akandray-tests
