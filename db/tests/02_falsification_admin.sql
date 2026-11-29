-- Séance 10 — « l'administrateur comme attaquant ».
-- Un superutilisateur PEUT désactiver les déclencheurs et réécrire l'historique :
-- on ne peut pas l'en empêcher, mais la vérification de F13 le DÉTECTE.
BEGIN;
CREATE EXTENSION IF NOT EXISTS pgtap;
SELECT plan(4);

SET LOCAL ROLE akandray_app;
INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-0000000000f1', 0, 'creation', '{"nb_membres":5}', '', '');
INSERT INTO evenement (chaine, seq, type, contenu, empreinte_prec, empreinte) VALUES
  ('tontine:00000000-0000-0000-0000-0000000000f1', 0, 'admission', '{"membre":"u1","rang":1}', '', ''),
  ('tontine:00000000-0000-0000-0000-0000000000f1', 0, 'credit',
   '{"declaration_id":"df","montant":10000,"reference":"MPF001","tour":1}', '', ''),
  ('tontine:00000000-0000-0000-0000-0000000000f1', 0, 'frais', '{"montant":500,"tour":1}', '', '');
RESET ROLE;

-- Ce que l'ancrage S3 (Object Lock) et l'écran des membres ont mémorisé : la tête de chaîne.
CREATE TEMP TABLE ancre AS
  SELECT empreinte::text AS tete FROM evenement WHERE chaine = 'tontine:00000000-0000-0000-0000-0000000000f1'
  ORDER BY seq DESC LIMIT 1;

SELECT ok((SELECT bool_and(valide) FROM verifier_chaine('tontine:00000000-0000-0000-0000-0000000000f1')),
          'avant falsification : chaîne intègre');

-- L'administrateur malveillant détourne 9 000 Ar en réduisant un crédit
ALTER TABLE evenement DISABLE TRIGGER evenement_ajout_seul;
UPDATE evenement SET contenu = '{"declaration_id":"df","montant":1000,"reference":"MPF001","tour":1}'
 WHERE chaine = 'tontine:00000000-0000-0000-0000-0000000000f1' AND seq = 3;
ALTER TABLE evenement ENABLE TRIGGER evenement_ajout_seul;

SELECT is((SELECT min(seq) FROM verifier_chaine('tontine:00000000-0000-0000-0000-0000000000f1') WHERE NOT valide), 3,
          'falsification détectée exactement au maillon 3');

-- Il recalcule TOUTE la suite de la chaîne pour la rendre cohérente...
ALTER TABLE evenement DISABLE TRIGGER evenement_ajout_seul;
DO $$
DECLARE r record; prec text := NULL;
BEGIN
  FOR r IN SELECT * FROM evenement WHERE chaine = 'tontine:00000000-0000-0000-0000-0000000000f1' ORDER BY seq LOOP
    IF prec IS NOT NULL THEN
      UPDATE evenement SET empreinte_prec = prec,
        empreinte = encode(digest(prec || '|' || r.seq || '|' || r.chaine || '|' || r.type || '|' || r.contenu, 'sha256'), 'hex')
       WHERE id = r.id;
    END IF;
    SELECT empreinte INTO prec FROM evenement WHERE id = r.id;
  END LOOP;
END $$;
ALTER TABLE evenement ENABLE TRIGGER evenement_ajout_seul;

SELECT ok((SELECT bool_and(valide) FROM verifier_chaine('tontine:00000000-0000-0000-0000-0000000000f1')),
          'après recalcul complet : la chaîne est de nouveau cohérente...');
-- ... mais sa tête a changé : elle ne correspond plus à la tête ancrée dans S3 (Object Lock)
-- ni à celle que les membres ont vue. C'est l'ancrage qui rend la falsification détectable.
SELECT isnt((SELECT empreinte FROM evenement WHERE chaine = 'tontine:00000000-0000-0000-0000-0000000000f1'
             ORDER BY seq DESC LIMIT 1)::text,
            (SELECT tete FROM ancre),
            'la tête recalculée diffère de la tête ancrée : falsification détectée');

SELECT * FROM finish();
ROLLBACK;
