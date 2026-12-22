// =====================================================================================
// requetes_metier.cypher — Requêtes métier sur le graphe des liens entre comptes (Neo4j 5)
//
// Prérequis : graphe créé par donnees_test.cypher. Exécution :
//   cypher-shell -u neo4j -p <mdp> -f requetes_metier.cypher
// (ou requête par requête dans Neo4j Browser, http://localhost:7474)
//
// Ces requêtes couvrent ce que MongoDB fait mal : parcourir des liens de longueur variable
// entre comptes, appareils et moyens de paiement pour faire apparaître des réseaux de fraude.
// =====================================================================================


// -------------------------------------------------------------------------------------
// N01 — UC8 Analyser les réseaux de fraude
// Besoin : quels appareils sont utilisés par au moins 3 comptes différents ?
// (Un téléphone partagé par plusieurs comptes est la signature d'un réseau de faux comptes.)
// -------------------------------------------------------------------------------------
MATCH (u:User)-[:USES]->(d:Device)
WITH d, collect(u.code) AS comptes, collect(DISTINCT u.status) AS statuts
WHERE size(comptes) >= 3
RETURN d.device_id AS appareil, d.model AS modele, size(comptes) AS nb_comptes, comptes, statuts
ORDER BY nb_comptes DESC;


// -------------------------------------------------------------------------------------
// N02 — UC8 Analyser les réseaux de fraude
// Besoin : détecter les boucles de blanchiment rapides : l'argent part d'un portefeuille et
// y revient en passant par 2 à 4 intermédiaires, chaque transfert suivant le précédent de
// moins de 6 h, avec des montants d'au moins 1 000 MAD.
// -------------------------------------------------------------------------------------
MATCH p = (w:Wallet)-[:TRANSFERRED*3..5]->(w)
WITH p, relationships(p) AS rs
WHERE all(r IN rs WHERE r.amount >= 1000)
  // ordre chronologique et enchaînement rapide : une seule ligne par boucle réelle
  AND all(i IN range(0, size(rs) - 2)
          WHERE rs[i + 1].at > rs[i].at AND rs[i + 1].at <= rs[i].at + duration('PT6H'))
RETURN [n IN nodes(p) | n.number] AS boucle,
       [r IN rs | r.amount] AS montants,
       rs[0].at AS debut,
       duration.inSeconds(rs[0].at, rs[-1].at).minutes AS duree_min
ORDER BY debut;


// -------------------------------------------------------------------------------------
// N03 — UC8 Analyser les réseaux de fraude
// Besoin : repérer les comptes « mules », alimentés par au moins 5 émetteurs distincts
// dans une même journée (argent collecté auprès de victimes puis retiré).
// -------------------------------------------------------------------------------------
MATCH (s:Wallet)-[t:TRANSFERRED]->(m:Wallet)<-[:OWNS]-(owner:User)
WITH m, owner, date(t.at) AS jour, collect(DISTINCT s.number) AS emetteurs, sum(t.amount) AS total
WHERE size(emetteurs) >= 5
RETURN m.number AS portefeuille, owner.code AS titulaire, owner.status AS statut, jour,
       size(emetteurs) AS nb_emetteurs, round(total, 2) AS montant_recu, emetteurs
ORDER BY nb_emetteurs DESC;


// -------------------------------------------------------------------------------------
// N04 — UC8 Analyser les réseaux de fraude
// Besoin : pour chaque client actif, à quelle distance se trouve-t-il d'un fraudeur
// confirmé ? Un client proche d'un fraudeur (victime ou complice) mérite une surveillance.
// Le chemin peut passer par des transferts, des appareils ou des cartes partagés.
// -------------------------------------------------------------------------------------
MATCH (c:User {status: 'ACTIVE'}), (f:User {flagged: true})
MATCH p = shortestPath((c)-[:OWNS|TRANSFERRED|USES|FUNDED_BY*..6]-(f))
WITH c, min(length(p)) AS distance
RETURN c.code AS client, c.city AS ville, distance
ORDER BY distance, client
LIMIT 10;


// -------------------------------------------------------------------------------------
// N05 — UC8 Analyser les réseaux de fraude
// Besoin : quelles cartes bancaires (identifiées par leur empreinte HMAC, jamais par leur
// numéro) sont enregistrées sur plusieurs portefeuilles ?
// -------------------------------------------------------------------------------------
MATCH (w:Wallet)-[:FUNDED_BY]->(c:PaymentMethod)
WITH c, collect(w.number) AS portefeuilles
WHERE size(portefeuilles) >= 2
RETURN c.type AS type, '**** ' + c.last4 AS carte, left(c.fingerprint, 12) + '...' AS empreinte,
       size(portefeuilles) AS nb_portefeuilles, portefeuilles;


// -------------------------------------------------------------------------------------
// N06 — UC2 Effectuer un transfert (score en temps réel)
// Besoin : calculer les signaux du graphe utilisés par le moteur de score pour une opération
// en cours : CLI-024, sur le téléphone DEV-RING-X9, envoie 2 400 MAD au portefeuille
// MW-000019 le 16/12 à 12:40. Mêmes définitions que l'API (app/fraud/graph_signals.py) :
//   - comptes_sur_appareil : comptes utilisant le même téléphone (dont l'émetteur) ;
//   - emetteurs_24h        : comptes distincts ayant alimenté le bénéficiaire en 24 h ;
//   - distance_fraude      : 1 si le bénéficiaire est un fraudeur, sinon 1 + nombre de
//                            transferts d'une chaîne fraudeur -> ... -> bénéficiaire ;
//   - ferme_un_cycle       : le bénéficiaire a déjà renvoyé des fonds vers l'émetteur
//                            via au moins un intermédiaire, sur 7 jours.
// -------------------------------------------------------------------------------------
WITH 'CLI-024' AS code, 'DEV-RING-X9' AS appareil, 'MW-000019' AS dest,
     datetime('2026-12-16T11:40:00Z') AS instant, 2400.0 AS montant
MATCH (sender:User {code: code})-[:OWNS]->(src:Wallet), (dst:Wallet {number: dest})<-[:OWNS]-(owner:User)
CALL (sender, appareil) {
  OPTIONAL MATCH (o:User)-[:USES]->(:Device {device_id: appareil}) WHERE o <> sender
  RETURN count(DISTINCT o) + 1 AS comptes_sur_appareil
}
CALL (src, dst, instant) {
  OPTIONAL MATCH (x:Wallet)-[t:TRANSFERRED]->(dst)
    WHERE t.at >= instant - duration('P1D') AND t.at < instant AND x <> src
  RETURN count(DISTINCT x) + 1 AS emetteurs_24h
}
CALL (dst, owner) {
  OPTIONAL MATCH (:User {flagged: true})-[:OWNS]->(fw:Wallet) WHERE fw <> dst
  OPTIONAL MATCH p = shortestPath((fw)-[:TRANSFERRED*..2]->(dst))
  WITH owner, min(length(p)) AS chaine
  RETURN CASE WHEN owner.flagged THEN 1 ELSE 1 + chaine END AS distance_fraude
}
RETURN comptes_sur_appareil, emetteurs_24h, distance_fraude,
       EXISTS {
         MATCH c = (dst)-[:TRANSFERRED*2..3]->(src)
         WHERE all(r IN relationships(c) WHERE r.at >= instant - duration('P7D') AND r.at < instant
                                             AND r.amount >= montant * 0.5)
       } AS ferme_un_cycle;


// -------------------------------------------------------------------------------------
// N07 — UC8 Analyser les réseaux de fraude
// Besoin : classer les comptes selon le nombre de comptes signalés avec lesquels ils ont
// échangé de l'argent (dans les deux sens).
// -------------------------------------------------------------------------------------
MATCH (u:User)-[:OWNS]->(w:Wallet)-[:TRANSFERRED]-(:Wallet)<-[:OWNS]-(f:User {flagged: true})
WHERE u <> f
RETURN u.code AS compte, u.status AS statut, u.flagged AS deja_signale,
       count(DISTINCT f) AS contacts_signales, collect(DISTINCT f.code) AS avec
ORDER BY contacts_signales DESC, compte
LIMIT 10;


// -------------------------------------------------------------------------------------
// N08 — UC2 Effectuer un transfert (synchronisation MongoDB -> Neo4j)
// Besoin : enregistrer dans le graphe un transfert validé dans MongoDB, ainsi que
// l'appareil utilisé. MERGE rend l'écriture idempotente : rejouer le même événement
// (après une panne de la synchronisation) ne crée pas de doublon.
// -------------------------------------------------------------------------------------
MATCH (u:User {code: 'CLI-014'})-[:OWNS]->(src:Wallet), (dst:Wallet {number: 'MW-000003'})
MERGE (d:Device {device_id: 'DEV-000020'})
MERGE (u)-[us:USES]->(d)
  ON CREATE SET us.first_seen = datetime('2026-12-21T09:00:00Z'), us.trusted = true
  SET us.last_seen = datetime('2026-12-21T09:00:00Z')
MERGE (src)-[t:TRANSFERRED {ref: 'TX-90000001'}]->(dst)
  ON CREATE SET t.amount = 350.0, t.at = datetime('2026-12-21T09:00:00Z'),
                t.status = 'COMPLETED', t.score = 0
RETURN src.number AS de, dst.number AS vers, t.ref AS reference, t.amount AS montant;


// -------------------------------------------------------------------------------------
// N09 — UC8 Analyser les réseaux de fraude (visualisation)
// Besoin : afficher tous les comptes reliés au fraudeur historique CLI-018 (jusqu'à 5 relations).
// Dans Neo4j Browser, remplacer le RETURN par « RETURN p » affiche ces chemins sous forme de graphe.
// -------------------------------------------------------------------------------------
MATCH p = (f:User {code: 'CLI-018'})-[:OWNS|TRANSFERRED|USES|FUNDED_BY*1..5]-(x)
WHERE x:User
RETURN DISTINCT x.code AS compte_lie, x.status AS statut, x.flagged AS signale, min(length(p)) AS distance
ORDER BY distance, compte_lie;
