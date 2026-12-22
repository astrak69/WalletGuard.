// =====================================================================================
// requetes_metier.js — Requêtes des besoins métier (MongoDB / mongosh)
// Projet : détection de fraude dans un portefeuille mobile (base fraud_wallet)
//
// Prérequis : base créée par donnees_test.js. Exécution, dans l'ordre :
//   mongosh "mongodb://localhost:27017/?directConnection=true" donnees_test.js
//   mongosh "mongodb://localhost:27017/?directConnection=true" requetes_metier.js
//
// Couverture : CRUD (Q01-Q04) · Recherche (Q05-Q08) · Documents imbriqués et tableaux
// (Q09-Q12) · Relations (Q13-Q14) · Agrégation (Q15-Q18) · Performance (Q19)
// · Sécurité (Q20-Q23).  Total : 23 requêtes.
// =====================================================================================

db = db.getSiblingDB("fraud_wallet");

// Date de référence des données de test (le « maintenant » de la simulation).
const NOW = ISODate("2026-12-21T09:00:00Z");
const HOUR = 3600 * 1000;

// Petits utilitaires d'affichage et de résolution des codes métier en _id.
function titre(num, categorie, casUtilisation, besoin) {
  print("\n" + "=".repeat(100));
  print(`${num} [${categorie}] ${besoin}`);
  print(`     Cas d'utilisation : ${casUtilisation}`);
  print("=".repeat(100));
}
const show = (x) => printjson(Array.isArray(x) ? x : x.toArray());
const userId = (code) => db.users.findOne({ user_code: code }, { _id: 1 })._id;
const walletId = (num) => db.wallets.findOne({ wallet_number: num }, { _id: 1 })._id;

// Nettoyage des objets créés par ce script : il peut être relancé sans erreur.
db.users.deleteOne({ user_code: "CLI-028" });


// =====================================================================================
//                                       CRUD
// =====================================================================================

titre("Q01", "CRUD — insertOne", "UC1 S'inscrire",
  "Un nouveau client s'inscrit : son compte est créé avec un mot de passe haché (bcrypt).");
const ins = db.users.insertOne({
  user_code: "CLI-028",
  full_name: "Nawal Berrada",
  email: "nawal.berrada@gmail.com",
  phone: "+212661234567",
  // Hash bcrypt (coût 12) de « Wallet@2026 » : le mot de passe en clair n'est jamais stocké.
  password_hash: db.users.findOne({ user_code: "CLI-001" }).password_hash,
  role: "CLIENT",
  status: "ACTIVE",
  failed_login_attempts: NumberInt(0),
  kyc_level: NumberInt(1),
  address: { city: "Rabat", country: "MA" },
  home_location: { type: "Point", coordinates: [-6.8416, 34.0209] },
  devices: [{ device_id: "DEV-NEW-0028", model: "iPhone 14", os: "iOS 18",
              first_seen: NOW, last_seen: NOW, trusted: true }],
  created_at: NOW,
  last_login_at: null
});
printjson(ins);
// Le validateur $jsonSchema refuse un document incomplet ou mal typé :
try {
  db.users.insertOne({ user_code: "CLI-029", full_name: "Test", email: "pas-un-email", role: "CLIENT" });
} catch (e) {
  print("Insertion invalide rejetée par le validateur : " + e.message);
}


titre("Q02", "CRUD — updateOne ($inc, $set) + insertOne, en transaction ACID", "UC2 Effectuer un transfert",
  "Le client CLI-014 transfère 350 MAD au client CLI-003 : débit, crédit et écriture de la " +
  "transaction sont atomiques (tout ou rien).");
const src = walletId("MW-000014"), dst = walletId("MW-000003");
const montant = NumberDecimal("350.00");
print("Soldes avant : " + db.wallets.find({ _id: { $in: [src, dst] } }, { _id: 0, wallet_number: 1, balance: 1 })
  .toArray().map(w => `${w.wallet_number}=${w.balance}`).join("  "));
if (db.transactions.countDocuments({ reference: "TX-90000001" }) === 0) {
  const session = db.getMongo().startSession();
  try {
    session.withTransaction(() => {
      const s = session.getDatabase("fraud_wallet");
      // Débit conditionnel : le filtre vérifie le statut ET le solde dans la même opération
      // (pas de lecture puis écriture : aucune fenêtre de concurrence).
      const debit = s.wallets.updateOne(
        { _id: src, status: "ACTIVE", balance: { $gte: montant } },
        { $inc: { balance: NumberDecimal("-350.00") }, $set: { updated_at: NOW } });
      if (debit.modifiedCount !== 1) throw new Error("Solde insuffisant ou portefeuille gelé");
      const credit = s.wallets.updateOne(
        { _id: dst, status: "ACTIVE" },
        { $inc: { balance: montant }, $set: { updated_at: NOW } });
      if (credit.modifiedCount !== 1) throw new Error("Portefeuille bénéficiaire indisponible");
      s.transactions.insertOne({
        reference: "TX-90000001", type: "TRANSFER",
        user_id: userId("CLI-014"), wallet_id: src, counterparty_wallet_id: dst, merchant_id: null,
        amount: montant, currency: "MAD", status: "COMPLETED",
        context: { device_id: db.users.findOne({ user_code: "CLI-014" }).devices[0].device_id,
                   ip: "105.66.12.40", channel: "APP", city: "Fès",
                   location: { type: "Point", coordinates: [-5.0078, 34.0181] } },
        fraud: { score: NumberInt(0), decision: "APPROVE", reasons: [], rule_points: NumberInt(0),
                 graph_points: NumberInt(0), anomaly_score: 0.12, engine_version: "hybrid-1.0",
                 model_version: "iforest-2026.12.10", evaluated_at: NOW, label: null },
        created_at: NOW
      });
    });
    print("Transfert validé (commit).");
  } finally {
    session.endSession();
  }
}
print("Soldes après : " + db.wallets.find({ _id: { $in: [src, dst] } }, { _id: 0, wallet_number: 1, balance: 1 })
  .toArray().map(w => `${w.wallet_number}=${w.balance}`).join("  "));


titre("Q03", "CRUD — updateMany", "UC6 Traiter un dossier de fraude",
  "La prise de contrôle du compte CLI-005 étant établie, toutes les opérations retenues faites " +
  "depuis l'appareil de l'attaquant (DEV-ATO-7731) sont rejetées et étiquetées comme fraude.");
printjson(db.transactions.updateMany(
  { "context.device_id": "DEV-ATO-7731", status: { $in: ["BLOCKED", "PENDING_REVIEW"] } },
  { $set: { status: "REJECTED", "fraud.label": "CONFIRMED_FRAUD" } }
));


titre("Q04", "CRUD — deleteOne", "UC9 Gérer les comptes (administrateur)",
  "L'administrateur supprime le compte CLI-028, créé par erreur et sans aucune opération.");
const aucuneOperation = db.transactions.countDocuments({ user_id: userId("CLI-028") }) === 0;
printjson(aucuneOperation ? db.users.deleteOne({ user_code: "CLI-028" })
                          : { refus: "suppression interdite : le compte a des opérations (traçabilité)" });


// =====================================================================================
//                                     RECHERCHE
// =====================================================================================

titre("Q05", "Recherche — $gte, $in, projection, tri, limite", "UC5 Consulter les alertes",
  "L'analyste veut les 10 transactions de décembre au score de risque le plus élevé.");
show(db.transactions.find(
  { created_at: { $gte: ISODate("2026-12-01T00:00:00Z") },
    "fraud.score": { $gte: 60 },
    type: { $in: ["TRANSFER", "PAYMENT", "WITHDRAWAL"] } },
  { _id: 0, reference: 1, type: 1, amount: 1, status: 1, "fraud.score": 1, "fraud.decision": 1,
    "context.city": 1, created_at: 1 }
).sort({ "fraud.score": -1, created_at: -1 }).limit(10));


titre("Q06", "Recherche — $and, plage de dates, montant", "UC3 Consulter son historique",
  "Le client CLI-011 consulte ses opérations d'au moins 400 MAD entre le 15 et le 20 décembre.");
show(db.transactions.find(
  { $and: [
      { wallet_id: walletId("MW-000011") },
      { created_at: { $gte: ISODate("2026-12-15T00:00:00Z"), $lt: ISODate("2026-12-21T00:00:00Z") } },
      { amount: { $gte: NumberDecimal("400") } } ] },
  { _id: 0, reference: 1, type: 1, amount: 1, status: 1, "fraud.score": 1, created_at: 1 }
).sort({ created_at: 1 }));


titre("Q07", "Recherche — $or", "UC7 Enquêter sur un appareil ou une adresse IP",
  "L'analyste retrouve toutes les opérations liées au téléphone partagé DEV-RING-X9 ou à " +
  "l'adresse IP de l'attaquant 185.220.101.47.");
show(db.transactions.find(
  { $or: [{ "context.device_id": "DEV-RING-X9" }, { "context.ip": "185.220.101.47" }] },
  { _id: 0, reference: 1, type: 1, amount: 1, status: 1, "context.device_id": 1, "context.ip": 1,
    "fraud.score": 1, created_at: 1 }
).sort({ created_at: 1 }));


titre("Q08", "Recherche — $in, $lte, projection d'exclusion", "UC9 Gérer les comptes (administrateur)",
  "L'administrateur liste les clients verrouillés ou suspendus à faible niveau KYC, sans jamais " +
  "afficher le hash du mot de passe.");
show(db.users.find(
  { role: "CLIENT", status: { $in: ["LOCKED", "SUSPENDED"] }, kyc_level: { $lte: 1 } },
  { _id: 0, password_hash: 0, devices: 0, home_location: 0 }
).sort({ user_code: 1 }));


// =====================================================================================
//                         DOCUMENTS IMBRIQUÉS ET TABLEAUX
// =====================================================================================

titre("Q09", "Imbriqués — $elemMatch sur un tableau de sous-documents", "UC5 Consulter les alertes",
  "L'analyste veut les transactions dont AU MOINS UN motif vient du graphe Neo4j avec un poids " +
  "d'au moins 25 points (les deux conditions sur le MÊME motif).");
show(db.transactions.find(
  { "fraud.reasons": { $elemMatch: { source: "GRAPH", points: { $gte: 25 } } } },
  { _id: 0, reference: 1, amount: 1, "fraud.score": 1, "fraud.reasons.code": 1, "fraud.reasons.points": 1 }
).sort({ "fraud.score": -1 }));


titre("Q10", "Imbriqués — mise à jour dans un tableau (opérateur positionnel $)", "UC4 Gérer ses appareils",
  "Le client CLI-016 confirme que DEV-NEWPHONE-2201 est son nouveau téléphone : l'appareil " +
  "est marqué « confirmé » (trusted), information présentée aux analystes dans ses dossiers.");
printjson(db.users.updateOne(
  { user_code: "CLI-016", "devices.device_id": "DEV-NEWPHONE-2201" },
  { $set: { "devices.$.trusted": true, "devices.$.last_seen": NOW } }
));
printjson(db.users.findOne({ user_code: "CLI-016" }, { _id: 0, user_code: 1, devices: 1 }));


titre("Q11", "Imbriqués — $push dans un tableau + $set", "UC6 Traiter un dossier de fraude",
  "L'analyste ANA-002 prend en charge le dossier ouvert FC-0023 : il est assigné et une note " +
  "est ajoutée à son historique.");
const ana2 = db.users.findOne({ user_code: "ANA-002" });
printjson(db.fraud_cases.updateOne(
  { case_number: "FC-0023", status: "OPEN" },
  { $set: { status: "IN_REVIEW", assigned_to: ana2._id },
    $push: { notes: { author_id: ana2._id, action: "ASSIGNED",
                      text: `Pris en charge par ${ana2.full_name}. Appel du client en cours.`,
                      created_at: NOW } } }
));
printjson(db.fraud_cases.findOne({ case_number: "FC-0023" }, { _id: 0, case_number: 1, status: 1, notes: 1 }));


titre("Q12", "Imbriqués — requête sur un sous-document (notation pointée)", "UC7 Enquêter sur un appareil",
  "L'analyste veut savoir quels comptes ont enregistré le téléphone DEV-RING-X9.");
show(db.users.find(
  { "devices.device_id": "DEV-RING-X9" },
  { _id: 0, user_code: 1, full_name: 1, status: 1, created_at: 1, "devices.device_id": 1, "devices.model": 1 }
));


// =====================================================================================
//                                     RELATIONS
// =====================================================================================

titre("Q13", "Relations — $lookup (3 collections référencées)", "UC6 Traiter un dossier de fraude",
  "L'analyste ouvre les dossiers en cours avec la transaction, le client concerné et l'analyste " +
  "assigné (le hash du mot de passe n'est jamais remonté).");
show(db.fraud_cases.aggregate([
  { $match: { status: { $in: ["OPEN", "IN_REVIEW"] } } },
  { $lookup: { from: "transactions", localField: "transaction_id", foreignField: "_id", as: "tx" } },
  { $lookup: { from: "users", localField: "user_id", foreignField: "_id", as: "client",
               pipeline: [{ $project: { _id: 0, user_code: 1, full_name: 1, phone: 1, status: 1 } }] } },
  { $lookup: { from: "users", localField: "assigned_to", foreignField: "_id", as: "analyste",
               pipeline: [{ $project: { _id: 0, full_name: 1 } }] } },
  { $project: { _id: 0, case_number: 1, status: 1, priority: 1, score: 1, reason_codes: 1,
                client: { $first: "$client" }, analyste: { $first: "$analyste.full_name" },
                transaction: { reference: { $first: "$tx.reference" }, montant: { $first: "$tx.amount" },
                               ville: { $first: "$tx.context.city" }, date: { $first: "$tx.created_at" } } } },
  { $sort: { score: -1 } }
]));


titre("Q14", "Relations — $lookup en chaîne (transaction -> portefeuille -> client)", "UC8 Analyser les réseaux de fraude",
  "L'analyste identifie les bénéficiaires vers lesquels des transferts ont été bloqués ou rejetés.");
show(db.transactions.aggregate([
  { $match: { type: "TRANSFER", status: { $in: ["BLOCKED", "REJECTED"] } } },
  { $group: { _id: "$counterparty_wallet_id", transferts_bloques: { $sum: 1 },
              montant_total: { $sum: "$amount" }, emetteurs: { $addToSet: "$user_id" } } },
  { $lookup: { from: "wallets", localField: "_id", foreignField: "_id", as: "w" } },
  { $unwind: "$w" },
  { $lookup: { from: "users", localField: "w.user_id", foreignField: "_id", as: "u" } },
  { $unwind: "$u" },
  { $project: { _id: 0, beneficiaire: "$u.user_code", nom: "$u.full_name", portefeuille: "$w.wallet_number",
                statut_portefeuille: "$w.status", transferts_bloques: "$transferts_bloques",
                montant_total: "$montant_total", nb_emetteurs: { $size: "$emetteurs" } } },
  { $sort: { montant_total: -1 } }
]));


// =====================================================================================
//                              AGRÉGATION (TABLEAU DE BORD)
// =====================================================================================

titre("Q15", "Agrégation — $match, $group, $project, $sort", "UC10 Consulter le tableau de bord",
  "Le responsable suit chaque jour de décembre : nombre d'opérations, volume, alertes et taux d'alerte.");
show(db.transactions.aggregate([
  { $match: { created_at: { $gte: ISODate("2026-12-01T00:00:00Z"), $lt: NOW } } },
  { $group: {
      _id: { $dateToString: { format: "%Y-%m-%d", date: "$created_at", timezone: "+01:00" } },
      operations: { $sum: 1 },
      volume_mad: { $sum: "$amount" },
      alertes: { $sum: { $cond: [{ $ne: ["$fraud.decision", "APPROVE"] }, 1, 0] } },
      score_moyen: { $avg: "$fraud.score" } } },
  { $project: { _id: 0, jour: "$_id", operations: "$operations", volume_mad: "$volume_mad", alertes: "$alertes",
                score_moyen: { $round: ["$score_moyen", 1] },
                taux_alerte_pct: { $round: [{ $multiply: [{ $divide: ["$alertes", "$operations"] }, 100] }, 1] } } },
  { $sort: { jour: 1 } }
]));


titre("Q16", "Agrégation — $unwind sur le tableau des motifs", "UC10 Consulter le tableau de bord",
  "Quels motifs déclenchent le plus d'alertes, et avec quel poids moyen ?");
show(db.transactions.aggregate([
  { $match: { "fraud.decision": { $in: ["REVIEW", "BLOCK"] } } },
  { $unwind: "$fraud.reasons" },
  { $group: { _id: { code: "$fraud.reasons.code", source: "$fraud.reasons.source" },
              occurrences: { $sum: 1 }, points_moyens: { $avg: "$fraud.reasons.points" } } },
  { $project: { _id: 0, motif: "$_id.code", source: "$_id.source", occurrences: "$occurrences",
                points_moyens: { $round: ["$points_moyens", 1] } } },
  { $sort: { occurrences: -1, motif: 1 } }
]));


titre("Q17", "Agrégation — performance des analystes ($group + $lookup)", "UC10 Consulter le tableau de bord",
  "Le responsable mesure, pour chaque analyste, les dossiers clôturés, la part de fraudes " +
  "confirmées et le délai moyen de traitement.");
show(db.fraud_cases.aggregate([
  { $match: { status: { $in: ["CONFIRMED_FRAUD", "FALSE_POSITIVE"] } } },
  { $group: { _id: "$assigned_to",
              dossiers_clotures: { $sum: 1 },
              fraudes_confirmees: { $sum: { $cond: [{ $eq: ["$status", "CONFIRMED_FRAUD"] }, 1, 0] } },
              faux_positifs: { $sum: { $cond: [{ $eq: ["$status", "FALSE_POSITIVE"] }, 1, 0] } },
              delai_moyen_h: { $avg: { $dateDiff: { startDate: "$opened_at", endDate: "$resolved_at", unit: "minute" } } } } },
  { $lookup: { from: "users", localField: "_id", foreignField: "_id", as: "a" } },
  { $project: { _id: 0, analyste: { $first: "$a.full_name" }, dossiers_clotures: "$dossiers_clotures",
                fraudes_confirmees: "$fraudes_confirmees", faux_positifs: "$faux_positifs", delai_moyen_h: { $round: [{ $divide: ["$delai_moyen_h", 60] }, 1] } } },
  { $sort: { dossiers_clotures: -1 } }
]));


titre("Q18", "Agrégation — montants protégés par type et par ville", "UC10 Consulter le tableau de bord",
  "Quel montant la détection a-t-elle empêché de sortir, par type d'opération et par ville ?");
show(db.transactions.aggregate([
  { $match: { status: { $in: ["BLOCKED", "REJECTED"] } } },
  { $group: { _id: { type: "$type", ville: "$context.city" },
              operations: { $sum: 1 }, montant_protege: { $sum: "$amount" } } },
  { $project: { _id: 0, type: "$_id.type", ville: "$_id.ville", operations: "$operations",
                montant_protege: "$montant_protege" } },
  { $sort: { montant_protege: -1 } }
]));


// =====================================================================================
//                                    PERFORMANCE
// =====================================================================================

titre("Q19", "Performance — createIndex + explain() avant / après", "UC3 Consulter son historique",
  "Requête la plus fréquente de l'application : l'historique d'un client, du plus récent au plus " +
  "ancien. On compare le plan d'exécution sans puis avec l'index { user_id: 1, created_at: -1 }.");

function resumePlan(explain) {
  const etapes = [];
  (function parcours(p) { if (!p) return; etapes.push(p.stage); parcours(p.inputStage); })(explain.queryPlanner.winningPlan.queryPlan || explain.queryPlanner.winningPlan);
  const s = explain.executionStats;
  return { plan: etapes.join(" <- "), documents_examines: s.totalDocsExamined, cles_examinees: s.totalKeysExamined,
           resultats: s.nReturned, temps_ms: s.executionTimeMillis };
}
const client = userId("CLI-011");
const historique = () => db.transactions.find({ user_id: client }).sort({ created_at: -1 }).limit(20);

try { db.transactions.dropIndex("user_id_1_created_at_-1"); } catch (e) { /* absent : normal */ }
print("AVANT l'index :");
printjson(resumePlan(historique().explain("executionStats")));

db.transactions.createIndex({ user_id: 1, created_at: -1 });   // règle ESR : Égalité puis Tri
print("APRÈS l'index :");
printjson(resumePlan(historique().explain("executionStats")));


// =====================================================================================
//                                     SÉCURITÉ
// =====================================================================================

titre("Q20", "Sécurité — journalisation : historique des connexions", "UC11 Auditer les accès",
  "L'administrateur consulte l'historique des connexions du client CLI-005 : on voit les 4 échecs " +
  "puis la connexion réussie depuis un appareil inconnu juste avant la fraude.");
show(db.audit_logs.find(
  { user_id: userId("CLI-005"), action: { $in: ["LOGIN_SUCCESS", "LOGIN_FAILED"] } },
  { _id: 0, action: 1, success: 1, ip: 1, device_id: 1, details: 1, timestamp: 1 }
).sort({ timestamp: -1 }));


titre("Q21", "Sécurité — détection de force brute sur le journal", "UC11 Auditer les accès",
  "Quelles adresses IP ont échoué au moins 3 fois à se connecter dans les 72 dernières heures, " +
  "et sur quels comptes ?");
show(db.audit_logs.aggregate([
  { $match: { action: "LOGIN_FAILED", timestamp: { $gte: new Date(NOW.getTime() - 72 * HOUR) } } },
  { $group: { _id: "$ip", echecs: { $sum: 1 }, comptes_vises: { $addToSet: "$email" },
              premiere: { $min: "$timestamp" }, derniere: { $max: "$timestamp" } } },
  { $match: { echecs: { $gte: 3 } } },
  { $project: { _id: 0, ip: "$_id", echecs: "$echecs", comptes_vises: "$comptes_vises",
                premiere: "$premiere", derniere: "$derniere" } },
  { $sort: { echecs: -1 } }
]));


titre("Q22", "Sécurité — accès aux données selon le rôle", "UC6 Traiter un dossier de fraude",
  "Contrôle d'accès : un ANALYSTE ne voit que les dossiers qui lui sont assignés et les dossiers " +
  "non attribués ; un ADMIN voit tout ; un CLIENT ne voit aucun dossier. Le filtre dépend du rôle " +
  "lu en base, pas d'un paramètre envoyé par l'utilisateur.");
function dossiersVisibles(code) {
  const u = db.users.findOne({ user_code: code, status: "ACTIVE" }, { role: 1 });
  if (!u) return [];
  const filtreParRole = {
    ADMIN: {},
    ANALYST: { $or: [{ assigned_to: u._id }, { status: "OPEN", assigned_to: null }] },
    CLIENT: { _id: null }  // aucun résultat possible
  }[u.role];
  return db.fraud_cases.find(filtreParRole, { _id: 0, case_number: 1, status: 1, priority: 1 })
    .sort({ case_number: -1 }).limit(5).toArray();
}
printjson({
  "ANA-003 (ANALYST, 5 derniers)": dossiersVisibles("ANA-003"),
  "ADM-001 (ADMIN, 5 derniers)": dossiersVisibles("ADM-001"),
  "CLI-004 (CLIENT)": dossiersVisibles("CLI-004")
});


titre("Q23", "Sécurité — traçabilité des actions du personnel", "UC11 Auditer les accès",
  "L'administrateur vérifie, pour chaque membre du personnel, son rôle, sa dernière connexion et " +
  "le nombre d'actions sensibles qu'il a effectuées (assignation, clôture, gel, suspension).");
show(db.users.aggregate([
  { $match: { role: { $in: ["ANALYST", "ADMIN"] } } },
  { $lookup: { from: "audit_logs", localField: "_id", foreignField: "user_id", as: "journal",
               pipeline: [{ $match: { action: { $in: ["CASE_ASSIGNED", "CASE_RESOLVED", "WALLET_FROZEN", "USER_SUSPENDED"] } } }] } },
  { $project: { _id: 0, user_code: 1, full_name: 1, role: 1, last_login_at: 1,
                actions_sensibles: { $size: "$journal" } } },
  { $sort: { role: 1, user_code: 1 } }
]));

print("\nFin du script : 23 requêtes exécutées.");
