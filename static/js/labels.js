import { pill } from "./ui.js";

export const TYPE = { TRANSFER: "Transfert", PAYMENT: "Paiement", TOPUP: "Recharge", WITHDRAWAL: "Retrait" };
export const TYPE_ICON = { TRANSFER: ["arrow-up-right", "brand"], PAYMENT: ["bag", "pink"], TOPUP: ["plus", "good"],
                           WITHDRAWAL: ["banknote", "warn"], INCOMING: ["arrow-down-left", "good"] };
export const ROLE = { CLIENT: "Client", ANALYST: "Analyste fraude", ADMIN: "Administrateur" };

const TX_STATUS = { COMPLETED: ["Exécutée", "good"], PENDING_REVIEW: ["En vérification", "warn"],
                    BLOCKED: ["Bloquée", "crit"], REJECTED: ["Rejetée", "crit"] };
const DECISION = { APPROVE: ["Acceptée", "good"], REVIEW: ["À vérifier", "warn"], BLOCK: ["Bloquée", "crit"] };
const CASE_STATUS = { OPEN: ["Ouvert", "warn"], IN_REVIEW: ["En cours", "info"],
                      CONFIRMED_FRAUD: ["Fraude confirmée", "crit"], FALSE_POSITIVE: ["Faux positif", "good"] };
const PRIORITY = { HIGH: ["Priorité haute", "crit"], MEDIUM: ["Priorité moyenne", "warn"], LOW: ["Priorité basse", ""] };
const ACCOUNT = { ACTIVE: ["Actif", "good"], LOCKED: ["Verrouillé", "warn"], SUSPENDED: ["Suspendu", "crit"],
                  FROZEN: ["Gelé", "crit"], CLOSED: ["Fermé", ""] };

const badge = (table) => (value) => {
  const [label, tone] = table[value] || [value, ""];
  return pill(label, tone);
};
export const txStatus = badge(TX_STATUS);
export const decision = badge(DECISION);
export const caseStatus = badge(CASE_STATUS);
export const priority = badge(PRIORITY);
export const accountStatus = badge(ACCOUNT);

export const REASON = {
  HIGH_AMOUNT: "Montant très inhabituel", UNUSUAL_AMOUNT: "Montant inhabituel", NEW_DEVICE: "Nouvel appareil",
  NIGHT_HOUR: "Heure nocturne", VELOCITY_BURST: "Rafale d'opérations", HIGH_VELOCITY: "Fréquence élevée",
  IMPOSSIBLE_TRAVEL: "Voyage impossible", FAR_FROM_HOME: "Loin du domicile",
  NEW_ACCOUNT_HIGH_AMOUNT: "Compte récent, gros montant", NEW_BENEFICIARY_HIGH_AMOUNT: "Nouveau bénéficiaire, gros montant",
  RECENT_ALERT: "Alerte récente sur le compte", SHARED_DEVICE: "Appareil partagé", MULE_PATTERN: "Schéma de compte mule",
  FRAUD_PROXIMITY: "Lien avec un fraudeur", CIRCULAR_FLOW: "Flux circulaire", ANOMALY_MODEL: "Anomalie statistique",
};
export const SOURCE = {
  RULE: { label: "Règles métier", short: "Règle", icon: "rules", color: "var(--s1)" },
  MODEL: { label: "Modèle IA · Isolation Forest", short: "Modèle IA", icon: "sparkles", color: "var(--s2)" },
  GRAPH: { label: "Graphe Neo4j", short: "Graphe", icon: "graph", color: "var(--s3)" },
};

export const AUDIT = {
  LOGIN_SUCCESS: ["Connexion réussie", "key", "good"], LOGIN_FAILED: ["Échec de connexion", "key", "crit"],
  ACCOUNT_LOCKED: ["Compte verrouillé", "lock", "warn"], USER_UNLOCKED: ["Compte déverrouillé", "unlock", "info"],
  USER_SUSPENDED: ["Compte suspendu", "ban", "crit"], WALLET_FROZEN: ["Portefeuille gelé", "snow", "crit"],
  TRANSFER_CREATED: ["Transfert", "arrow-up-right", "brand"], PAYMENT_CREATED: ["Paiement", "bag", "pink"],
  TOPUP_CREATED: ["Recharge", "plus", "good"], WITHDRAWAL_CREATED: ["Retrait", "banknote", "warn"],
  CASE_ASSIGNED: ["Dossier pris en charge", "user-check", "info"], CASE_NOTE_ADDED: ["Note d'enquête", "note", "neutral"],
  CASE_RESOLVED: ["Dossier clôturé", "shield-check", "brand"],
};
