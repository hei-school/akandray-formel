-- pgTAP — F12 immutabilité, F13 chaîne, F5/F1/F15 contraintes (séances 7 et 10).
-- Exécuté par scripts/test_db.sh : psql -U postgres -f ... (le test se termine par ROLLBACK).
BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap;
SELECT plan(32);

-- Données de test ------------------------------------------------------------
SET LOCAL ROLE akandray_app;
INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'creation',
   '{"nb_membres":5,"nom":"T","tontine_id":"00000000-0000-0000-0000-000000000001"}', '', '');
INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'admission', '{"membre":"u1","rang":1}', '', ''),
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'credit',
   '{"declaration_id":"d1","montant":10000,"reference":"MP0001","tour":1}', '', '');

-- F13 : le déclencheur calcule seq et empreintes, quoi que fournisse l'application
SELECT is((SELECT array_agg(seq ORDER BY seq) FROM evenement WHERE chaine LIKE 'tontine:%01'), ARRAY[1,2,3],
          'seq attribué par le déclencheur, sans trou');
SELECT is((SELECT empreinte_prec FROM evenement WHERE chaine LIKE 'tontine:%01' AND seq = 1)::text, repeat('0', 64),
          'genèse = 64 zéros');
SELECT ok((SELECT bool_and(valide) FROM verifier_chaine('tontine:00000000-0000-0000-0000-000000000001')),
          'verifier_chaine : chaîne intègre');
SELECT is((SELECT empreinte FROM evenement WHERE chaine LIKE 'tontine:%01' AND seq = 2)::text,
          encode(digest((SELECT empreinte FROM evenement WHERE chaine LIKE 'tontine:%01' AND seq = 1) ||
                        '|2|tontine:00000000-0000-0000-0000-000000000001|admission|{"membre":"u1","rang":1}',
                        'sha256'), 'hex'),
          'F13 : empreinte(2) = SHA256(empreinte(1) | 2 | chaîne | type | contenu)');

-- F12 : le rôle applicatif ne peut ni modifier, ni effacer, ni vider ------------
SELECT throws_ok($$UPDATE evenement SET contenu = '{}' WHERE seq = 3$$, '42501', NULL,
                 'app : UPDATE evenement refusé');
SELECT throws_ok($$DELETE FROM evenement WHERE seq = 3$$, '42501', NULL, 'app : DELETE evenement refusé');
SELECT throws_ok($$TRUNCATE evenement$$, '42501', NULL, 'app : TRUNCATE evenement refusé');
SELECT throws_ok($$UPDATE notification SET modele = 'x'$$, '42501', NULL, 'app : UPDATE notification refusé');
SELECT throws_ok($$DELETE FROM decision_autorisation$$, '42501', NULL, 'app : DELETE decision_autorisation refusé');
SELECT throws_ok($$DELETE FROM notification_envoyee$$, '42501', NULL, 'app : DELETE notification_envoyee refusé');
SELECT throws_ok($$DELETE FROM invitation_contact$$, '42501', NULL, 'app : DELETE invitation_contact refusé');
SELECT throws_ok($$ALTER TABLE evenement DISABLE TRIGGER evenement_ajout_seul$$, '42501', NULL,
                 'app : ne peut pas désactiver le déclencheur');
SELECT throws_ok($$DROP TABLE evenement$$, '42501', NULL, 'app : DROP TABLE refusé');

-- F5 / F1 / F15 : contraintes de la base (défense en profondeur) -------------
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'credit',
   '{"declaration_id":"d2","montant":5,"reference":"MP0001","tour":1}', '', '')$$, '23505', NULL,
  'F5 : même référence Orange créditée deux fois -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'credit',
   '{"declaration_id":"d3","montant":0,"reference":"MP0002","tour":1}', '', '')$$, 'P0001', NULL,
  'crédit de montant nul refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'credit',
   '{"declaration_id":"d4","montant":1.5,"reference":"MP0003","tour":1}', '', '')$$, 'P0001', NULL,
  'crédit de montant non entier refusé');
SELECT lives_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'tirage', '{"beneficiaire":"u1","tour":1}', '', '')$$,
  'premier tirage accepté');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'tirage', '{"beneficiaire":"u2","tour":1}', '', '')$$,
  '23505', NULL, 'F1 : deux tirages pour le même tour -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'tirage', '{"beneficiaire":"u1","tour":2}', '', '')$$,
  '23505', NULL, 'F1 : même bénéficiaire tiré deux fois -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'ordre_versement',
   '{"beneficiaire":"u1","tour":1,"brut":100,"frais":5,"net":96}', '', '')$$,
  'P0001', NULL, 'F3 : ordre de versement avec net + frais <> brut -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'admission', '{"membre":"u2","rang":5}', '', '')$$,
  'P0001', NULL, 'F15 : admission à un rang qui saute des places -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'demarrage', '{}', '', '')$$,
  'P0001', NULL, 'F15 : démarrage avant d''avoir N membres -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000001', 0, 'creation', '{"nb_membres":5}', '', '')$$,
  '23505', NULL, 'F14 : une seconde création (changement de paramètres) -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000002', 0, 'credit', '{"montant":1}', '', '')$$,
  'P0001', NULL, 'événement dans une chaîne sans création -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-000000000003', 0, 'creation', '{"nb_membres":11}', '', '')$$,
  'P0001', NULL, 'création avec 11 membres -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('global', 0, 'credit', '{"montant":1}', '', '')$$, 'P0001', NULL, 'crédit dans la chaîne globale -> refusé');
SELECT throws_ok($$INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('global', 0, 'inscription', '[1,2]', '', '')$$, '23514', NULL, 'contenu qui n''est pas un objet JSON -> refusé');

-- Données personnelles : modifiables (loi sur les données personnelles), mais contraintes
SELECT lives_ok($$INSERT INTO personne (user_id, nom, email, telephone, mdp_hash) VALUES
  ('00000000-0000-0000-0000-0000000000aa', 'Rasoa', 'pgtap-rasoa@exemple.invalid', '+261379999901', 'x')$$,
  'inscription d''une personne');
SELECT lives_ok($$UPDATE personne SET nom = 'Rasoanirina' WHERE user_id = '00000000-0000-0000-0000-0000000000aa'$$,
  'données personnelles modifiables');
SELECT throws_ok($$INSERT INTO personne (user_id, nom, email, telephone, mdp_hash) VALUES
  ('00000000-0000-0000-0000-0000000000ab', 'X', 'x@exemple.mg', '+261341234567', 'x')$$, '23514', NULL,
  'numéro non Orange Money refusé');

-- Même le propriétaire de la table (administrateur) est arrêté par les déclencheurs
RESET ROLE;
SELECT throws_ok($$UPDATE evenement SET contenu = '{"falsifie":true}' WHERE seq = 3$$, '42501', NULL,
                 'propriétaire : UPDATE refusé par le déclencheur');
SELECT throws_ok($$TRUNCATE evenement$$, '42501', NULL, 'propriétaire : TRUNCATE refusé par le déclencheur');

SELECT * FROM finish();
ROLLBACK;
