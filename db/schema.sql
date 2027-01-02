-- Akandray — schéma PostgreSQL (séances 7 et 10)
--
-- F12 immutabilité : ∀ t ≤ t'. DB(t) ⊆ DB(t')  pour toutes les tables sauf `personne`
--   * droits : le rôle applicatif n'a que INSERT et SELECT ;
--   * déclencheurs : UPDATE, DELETE et TRUNCATE sont refusés, même au propriétaire ;
--   * vérification : db/tests/*.sql (pgTAP).
-- F13 chaîne d'empreintes : calculée ICI, par le déclencheur, pas par l'application.
-- F5, F1 (partie base) : index uniques partiels, en défense en profondeur derrière
--   le module prouvé. Si l'application est boguée, PostgreSQL refuse quand même.
--
-- Hypothèse H-PG-1 : PostgreSQL applique correctement contraintes, droits et
-- déclencheurs (brique éprouvée). Ce qu'un administrateur de la base peut
-- contourner (désactiver un déclencheur) est rendu DÉTECTABLE par F13 + l'ancrage S3.

CREATE EXTENSION IF NOT EXISTS pgcrypto;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'akandray_app') THEN
    CREATE ROLE akandray_app LOGIN PASSWORD 'akandray_app_local';
  END IF;
  IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = 'akandray_lecture') THEN
    CREATE ROLE akandray_lecture LOGIN PASSWORD 'akandray_lecture_local';
  END IF;
END $$;

REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT USAGE ON SCHEMA public TO akandray_app, akandray_lecture;

-- ---------------------------------------------------------------------------
-- Journal des événements, une chaîne par tontine + une chaîne « global »
-- ---------------------------------------------------------------------------
CREATE TABLE evenement (
  id             bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  chaine         text NOT NULL CHECK (chaine ~ '^(global|tontine:[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12})$'),
  seq            integer NOT NULL,
  type           text NOT NULL CHECK (type IN (
                   'inscription', 'admin_nomme',
                   'creation', 'reponse_invitation', 'admission', 'demarrage', 'expiration', 'terminaison',
                   'declaration', 'credit', 'rejet', 'tirage', 'ordre_versement', 'frais',
                   'versement_execute', 'reception_confirmee', 'retard', 'annulation',
                   'ordre_remboursement', 'remboursement_execute')),
  contenu        text NOT NULL,
  donnees        jsonb GENERATED ALWAYS AS (contenu::jsonb) STORED,
  empreinte_prec char(64) NOT NULL,
  empreinte      char(64) NOT NULL,
  enregistre_le  timestamptz NOT NULL DEFAULT now(),
  UNIQUE (chaine, seq),
  CHECK (jsonb_typeof(contenu::jsonb) = 'object')
);

CREATE FUNCTION evenement_chainer() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  dernier record;
BEGIN
  -- Sérialise les écritures d'une même chaîne (verrou de transaction : compatible PgBouncer en mode transaction).
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.chaine, 0));
  SELECT seq, empreinte INTO dernier FROM evenement WHERE chaine = NEW.chaine ORDER BY seq DESC LIMIT 1;
  IF NOT FOUND THEN
    NEW.seq := 1;
    NEW.empreinte_prec := repeat('0', 64);
  ELSE
    NEW.seq := dernier.seq + 1;
    NEW.empreinte_prec := dernier.empreinte;
  END IF;
  -- F13 : empreinte(i) = SHA256(empreinte(i-1) | seq | chaîne | type | contenu)
  NEW.empreinte := encode(digest(NEW.empreinte_prec || '|' || NEW.seq || '|' || NEW.chaine || '|' ||
                                 NEW.type || '|' || NEW.contenu, 'sha256'), 'hex');
  NEW.enregistre_le := now();
  RETURN NEW;
END $$;

CREATE TRIGGER evenement_chainer BEFORE INSERT ON evenement
  FOR EACH ROW EXECUTE FUNCTION evenement_chainer();

-- Une chaîne de tontine commence par sa création, et une seule fois.
CREATE UNIQUE INDEX un_creation_par_chaine ON evenement (chaine) WHERE type = 'creation';
CREATE UNIQUE INDEX un_demarrage ON evenement (chaine) WHERE type = 'demarrage';
CREATE UNIQUE INDEX une_terminaison ON evenement (chaine) WHERE type = 'terminaison';
CREATE UNIQUE INDEX une_expiration ON evenement (chaine) WHERE type = 'expiration';
-- F5 : une référence Orange n'est créditée qu'UNE fois, toutes tontines confondues.
CREATE UNIQUE INDEX credit_reference_unique ON evenement ((donnees->>'reference')) WHERE type = 'credit';
CREATE UNIQUE INDEX credit_declaration_unique ON evenement ((donnees->>'declaration_id')) WHERE type = 'credit';
CREATE UNIQUE INDEX declaration_unique ON evenement ((donnees->>'declaration_id')) WHERE type = 'declaration';
-- F1 (base) : un tirage par tour, et personne n'est tiré deux fois dans une tontine.
CREATE UNIQUE INDEX tirage_par_tour ON evenement (chaine, (donnees->>'tour')) WHERE type = 'tirage';
CREATE UNIQUE INDEX tirage_par_beneficiaire ON evenement (chaine, (donnees->>'beneficiaire')) WHERE type = 'tirage';
CREATE UNIQUE INDEX ordre_par_tour ON evenement (chaine, (donnees->>'tour')) WHERE type = 'ordre_versement';
CREATE UNIQUE INDEX frais_par_tour ON evenement (chaine, (donnees->>'tour')) WHERE type = 'frais';
CREATE UNIQUE INDEX reception_par_tour ON evenement (chaine, (donnees->>'tour')) WHERE type = 'reception_confirmee';
CREATE UNIQUE INDEX retard_unique ON evenement (chaine, (donnees->>'tour'), (donnees->>'membre')) WHERE type = 'retard';
CREATE UNIQUE INDEX remboursement_par_declaration ON evenement ((donnees->>'declaration_id')) WHERE type = 'ordre_remboursement';
CREATE UNIQUE INDEX remboursement_execute_unique ON evenement ((donnees->>'declaration_id')) WHERE type = 'remboursement_execute';
-- F15 : un membre n'est admis qu'une fois, à un rang unique.
CREATE UNIQUE INDEX admission_membre ON evenement (chaine, (donnees->>'membre')) WHERE type = 'admission';
CREATE UNIQUE INDEX admission_rang ON evenement (chaine, (donnees->>'rang')) WHERE type = 'admission';
CREATE UNIQUE INDEX reponse_unique ON evenement (chaine, (donnees->>'invitation_id')) WHERE type = 'reponse_invitation';
CREATE UNIQUE INDEX inscription_unique ON evenement ((donnees->>'user_id')) WHERE type = 'inscription';
CREATE INDEX evenement_type ON evenement (type);
CREATE INDEX evenement_declarations ON evenement (chaine) WHERE type IN ('declaration', 'credit', 'rejet');

-- F15 (base) : pas d'admission au-delà du nombre de membres, ni après le démarrage ;
-- F14 : rien ne s'écrit avant la création. Le montant d'un crédit est un entier > 0.
CREATE FUNCTION evenement_regles() RETURNS trigger
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp AS $$
DECLARE
  nb int;
  admis int;
  d jsonb := NEW.contenu::jsonb;   -- (les colonnes générées sont illisibles dans un déclencheur BEFORE)
BEGIN
  -- Même verrou que evenement_chainer : les comptages ci-dessous ne peuvent pas être concurrents.
  PERFORM pg_advisory_xact_lock(hashtextextended(NEW.chaine, 0));
  IF NEW.chaine = 'global' THEN
    IF NEW.type NOT IN ('inscription', 'admin_nomme') THEN
      RAISE EXCEPTION 'type % interdit dans la chaîne globale', NEW.type;
    END IF;
    RETURN NEW;
  END IF;
  IF NEW.type IN ('inscription', 'admin_nomme') THEN
    RAISE EXCEPTION 'type % réservé à la chaîne globale', NEW.type;
  END IF;
  IF NEW.type <> 'creation' THEN
    SELECT (donnees->>'nb_membres')::int INTO nb FROM evenement WHERE chaine = NEW.chaine AND type = 'creation';
    IF nb IS NULL THEN
      RAISE EXCEPTION 'chaîne % sans création', NEW.chaine;
    END IF;
  ELSE
    IF (d->>'nb_membres')::int NOT BETWEEN 2 AND 20 THEN   -- domaine prouvé (Akandray.dfy, ValidN)
      RAISE EXCEPTION 'nombre de membres hors de 2..20';
    END IF;
  END IF;
  IF NEW.type = 'admission' THEN
    IF EXISTS (SELECT 1 FROM evenement WHERE chaine = NEW.chaine AND type = 'demarrage') THEN
      RAISE EXCEPTION 'tontine déjà démarrée : plus personne ne la rejoint';
    END IF;
    SELECT count(*) INTO admis FROM evenement WHERE chaine = NEW.chaine AND type = 'admission';
    IF admis >= nb OR (d->>'rang')::int <> admis + 1 THEN
      RAISE EXCEPTION 'admission hors des places disponibles';
    END IF;
  END IF;
  IF NEW.type = 'demarrage' THEN
    SELECT count(*) INTO admis FROM evenement WHERE chaine = NEW.chaine AND type = 'admission';
    IF admis <> nb THEN
      RAISE EXCEPTION 'démarrage avec % membres au lieu de %', admis, nb;
    END IF;
  END IF;
  IF NEW.type = 'credit' AND (jsonb_typeof(d->'montant') <> 'number' OR (d->>'montant')::numeric <= 0
                              OR (d->>'montant')::numeric <> trunc((d->>'montant')::numeric)) THEN
    RAISE EXCEPTION 'montant de crédit invalide';
  END IF;
  IF NEW.type = 'ordre_versement' AND
     (d->>'net')::bigint + (d->>'frais')::bigint <> (d->>'brut')::bigint THEN
    RAISE EXCEPTION 'ordre de versement : net + frais <> brut';
  END IF;
  RETURN NEW;
END $$;

-- Les déclencheurs BEFORE s'exécutent par ordre alphabétique : a_regles avant evenement_chainer.
CREATE TRIGGER a_regles BEFORE INSERT ON evenement FOR EACH ROW EXECUTE FUNCTION evenement_regles();

-- ---------------------------------------------------------------------------
-- Données personnelles : table à part, MODIFIABLE (loi n° 2014-038 sur la
-- protection des données à caractère personnel). Les événements ne contiennent
-- que des identifiants opaques.
-- ---------------------------------------------------------------------------
CREATE TABLE personne (
  user_id     uuid PRIMARY KEY,
  nom         text NOT NULL CHECK (length(nom) BETWEEN 1 AND 80),
  email       text NOT NULL UNIQUE CHECK (email = lower(email)),
  telephone   text NOT NULL UNIQUE CHECK (telephone ~ '^\+2613[27][0-9]{7}$'),
  mdp_hash    text NOT NULL,
  langue      text NOT NULL DEFAULT 'mg' CHECK (langue IN ('mg', 'fr')),
  cree_le     timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE invitation_contact (
  invitation_id uuid PRIMARY KEY,
  tontine_id    uuid NOT NULL,
  contact       text NOT NULL
);
CREATE INDEX invitation_contact_idx ON invitation_contact (contact);

-- ---------------------------------------------------------------------------
-- Boîte d'envoi (outbox) des notifications : ajout seul, idempotente par clé.
-- ---------------------------------------------------------------------------
CREATE TABLE notification (
  id            bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  cle           text NOT NULL UNIQUE,
  destinataire  text NOT NULL CHECK (destinataire ~ '^(user|invitation):[0-9a-f-]{36}$'),
  modele        text NOT NULL,
  params        jsonb NOT NULL,
  cree_le       timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE notification_envoyee (
  notification_id bigint PRIMARY KEY REFERENCES notification (id),
  message_id      text NOT NULL,
  envoyee_le      timestamptz NOT NULL DEFAULT now()
);

-- ---------------------------------------------------------------------------
-- Journal des décisions d'autorisation (séance 10) : ajout seul.
-- ---------------------------------------------------------------------------
CREATE TABLE decision_autorisation (
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  instant     timestamptz NOT NULL DEFAULT now(),
  principal   text NOT NULL,
  action      text NOT NULL,
  ressource   text NOT NULL,
  decision    text NOT NULL CHECK (decision IN ('Allow', 'Deny')),
  motif       text NOT NULL
);

-- ---------------------------------------------------------------------------
-- F12 : ajout seul, appliqué par des déclencheurs (même pour le propriétaire)
-- ---------------------------------------------------------------------------
CREATE FUNCTION refuser_modification() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  RAISE EXCEPTION 'table % en ajout seul : % interdit (corriger par une contre-écriture)', TG_TABLE_NAME, TG_OP
    USING ERRCODE = 'insufficient_privilege';
END $$;

DO $$
DECLARE t text;
BEGIN
  FOREACH t IN ARRAY ARRAY['evenement', 'notification', 'notification_envoyee', 'decision_autorisation',
                           'invitation_contact'] LOOP
    EXECUTE format('CREATE TRIGGER %I BEFORE UPDATE OR DELETE ON %I FOR EACH ROW EXECUTE FUNCTION refuser_modification()',
                   t || '_ajout_seul', t);
    EXECUTE format('CREATE TRIGGER %I BEFORE TRUNCATE ON %I FOR EACH STATEMENT EXECUTE FUNCTION refuser_modification()',
                   t || '_pas_de_truncate', t);
  END LOOP;
END $$;

-- Droits : INSERT et SELECT seulement (et UPDATE sur la seule table personnelle).
REVOKE ALL ON ALL TABLES IN SCHEMA public FROM PUBLIC;
GRANT SELECT, INSERT ON evenement, notification, notification_envoyee, decision_autorisation, invitation_contact
  TO akandray_app;
GRANT SELECT, INSERT, UPDATE ON personne TO akandray_app;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO akandray_lecture;

-- Vérification de la chaîne, utilisable par tout auditeur ayant accès en lecture.
CREATE FUNCTION verifier_chaine(c text) RETURNS TABLE (seq integer, valide boolean)
LANGUAGE sql STABLE AS $$
  SELECT e.seq,
         e.empreinte = encode(digest(e.empreinte_prec || '|' || e.seq || '|' || e.chaine || '|' || e.type || '|' ||
                                     e.contenu, 'sha256'), 'hex')
         AND e.empreinte_prec = coalesce(lag(e.empreinte) OVER (ORDER BY e.seq), repeat('0', 64))
         AND e.seq = row_number() OVER (ORDER BY e.seq)
  FROM evenement e WHERE e.chaine = c ORDER BY e.seq
$$;
GRANT EXECUTE ON FUNCTION verifier_chaine(text) TO akandray_app, akandray_lecture;
