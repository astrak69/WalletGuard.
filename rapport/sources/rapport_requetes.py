"""
rapport_requetes.py — textes du chapitre 4.2 : titre court et explication de chaque requête.

Le besoin et le cas d'utilisation sont lus dans les scripts (titre(...) dans requetes_metier.js,
commentaires « Besoin : » dans requetes_metier.cypher). Les résultats cités sont ceux des sorties
réelles (rapport/resultats/) et les plans d'exécution ceux d'explain() sur la base de test.
"""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]

TITRES = {
    "Q01": "Inscription d'un client et refus d'un document invalide",
    "Q02": "Transfert de 350 MAD en transaction ACID",
    "Q03": "Rejet des opérations de l'attaquant",
    "Q04": "Suppression d'un compte sans opération",
    "Q05": "Les 10 transactions de décembre les plus risquées",
    "Q06": "Historique filtré d'un client",
    "Q07": "Opérations liées à un appareil ou à une adresse IP",
    "Q08": "Clients verrouillés ou suspendus à faible niveau KYC",
    "Q09": "Motifs du graphe d'au moins 25 points",
    "Q10": "Confirmation d'un appareil dans le tableau devices",
    "Q11": "Prise en charge d'un dossier par un analyste",
    "Q12": "Comptes ayant enregistré un appareil",
    "Q13": "Dossiers en cours avec transaction, client et analyste",
    "Q14": "Bénéficiaires des transferts bloqués",
    "Q15": "Activité et alertes par jour",
    "Q16": "Motifs qui déclenchent le plus d'alertes",
    "Q17": "Performance des analystes",
    "Q18": "Montants protégés par type et par ville",
    "Q19": "Historique d'un client : plan d'exécution avant et après l'index",
    "Q20": "Historique des connexions d'un client",
    "Q21": "Détection de force brute par adresse IP",
    "Q22": "Dossiers visibles selon le rôle",
    "Q23": "Actions sensibles du personnel",
    "N01": "Appareils partagés par au moins 3 comptes",
    "N02": "Boucles de blanchiment rapides",
    "N03": "Comptes mules alimentés par au moins 5 émetteurs",
    "N04": "Distance des clients actifs aux fraudeurs",
    "N05": "Cartes enregistrées sur plusieurs portefeuilles",
    "N06": "Signaux du graphe pour le score en temps réel",
    "N07": "Comptes en relation avec des comptes signalés",
    "N08": "Synchronisation idempotente d'un transfert",
    "N09": "Comptes reliés au fraudeur historique CLI-018",
}

EXPLICATIONS = {
    "Q01": "`insertOne` crée le client CLI-028 (compteurs `NumberInt`, domicile GeoJSON, premier appareil) ; "
           "seul le hash bcrypt du mot de passe est stocké. La seconde insertion, incomplète et mal formée, est "
           "refusée par le validateur `$jsonSchema` (mode *strict*, action *error*). Les index uniques sur "
           "`email` et `user_code` interdisent les doublons.",
    "Q02": "`withTransaction` regroupe le débit, le crédit et l'insertion de la transaction : tout ou rien. Le "
           "débit est conditionnel : le même `updateOne` vérifie le statut et le solde (`$gte`) puis applique "
           "`$inc`. Les montants sont en Decimal128. MW-000014 passe de 8 281,12 à 7 931,12 MAD et MW-000003 "
           "de 6 258,70 à 6 608,70 MAD. Les transactions exigent le replica set `rs0`.",
    "Q03": "`updateMany` rejette les 2 opérations retenues de l'appareil DEV-ATO-7731 et renseigne le champ "
           "imbriqué `fraud.label` (`$set`) : matchedCount 2, modifiedCount 2. Index utilisé : "
           "`{ context.device_id: 1, created_at: -1 }` (IXSCAN).",
    "Q04": "`countDocuments` vérifie d'abord que le compte n'a aucune opération : un compte qui a un historique "
           "est suspendu, jamais supprimé (traçabilité). `deleteOne` cible le document par son code unique "
           "(index `user_code`) : deletedCount 1.",
    "Q05": "Filtre `$gte` (date, score) et `$in` (types sortants), projection, tri sur deux clés et `limit(10)`. "
           "En tête : TX-00000335, transfert de 2 400 MAD rejeté (score 100). Plan : COLLSCAN, car l'index "
           "`{ status: 1, fraud.score: -1 }` exige un filtre sur `status` ; sans effet notable sur 386 documents.",
    "Q06": "`$and` réunit le portefeuille, la plage de dates et le montant minimal, comparé en Decimal128. "
           "L'index `{ wallet_id: 1, created_at: -1 }` est utilisé (IXSCAN, règle ESR : égalité puis plage) ; "
           "le montant est filtré ensuite. Résultat : 7 opérations.",
    "Q07": "`$or` réunit l'appareil partagé et l'adresse IP de l'attaquant (10 opérations). `$or` n'utilise des "
           "index que si chaque branche en a un : `context.ip` n'étant pas indexé, le plan est un COLLSCAN ; un "
           "index `{ context.ip: 1 }` le corrigerait.",
    "Q08": "Filtre sur le rôle, `$in` sur les statuts et `$lte` sur le niveau KYC ; la projection d'exclusion "
           "(`password_hash: 0`…) masque le hash du mot de passe. Index `{ role: 1, status: 1 }` (IXSCAN). "
           "Résultat : 10 clients.",
    "Q09": "`$elemMatch` impose que `source: \"GRAPH\"` et `points` au moins 25 portent sur le même motif ; sans "
           "lui, deux motifs différents pourraient satisfaire chacun une condition. 12 transactions (appareil "
           "partagé ou cycle). COLLSCAN : aucun index ne porte sur les motifs.",
    "Q10": "Le filtre `devices.device_id` repère l'élément du tableau et l'opérateur positionnel `$` "
           "(`devices.$.trusted`) ne modifie que lui. Le document est trouvé par l'index unique `user_code` ; "
           "DEV-NEWPHONE-2201 passe à `trusted: true`.",
    "Q11": "Une seule mise à jour atomique passe le dossier à IN_REVIEW, l'assigne (`$set`) et ajoute une note "
           "(`$push`). Le filtre `status: \"OPEN\"` empêche deux analystes de prendre le même dossier. Index "
           "unique `case_number`.",
    "Q12": "La notation pointée interroge un champ des sous-documents de `devices` ; l'index multiclé "
           "`{ devices.device_id: 1 }` est utilisé (IXSCAN). Quatre comptes suspendus, CLI-024 à CLI-027, "
           "partagent DEV-RING-X9 (voir N01).",
    "Q13": "Trois `$lookup` joignent la transaction, le client et l'analyste ; leurs sous-pipelines `$project` "
           "ne remontent jamais le hash. `$first` aplatit les tableaux produits. Le `$match` utilise l'index "
           "`{ status: 1, priority: 1, opened_at: 1 }`. Deux dossiers en cours pour CLI-005 : FC-0023 (score "
           "93) et FC-0022 (score 88).",
    "Q14": "Les transferts bloqués sont groupés par bénéficiaire (`$group`, `$addToSet` des émetteurs), puis "
           "deux `$lookup` suivis de `$unwind` remontent au portefeuille et à son titulaire. En tête : MW-000019 "
           "(CLI-019, gelé), 5 transferts bloqués pour 18 600 MAD venant de 5 émetteurs. Index "
           "`{ status: 1, fraud.score: -1 }`.",
    "Q15": "`$dateToString` (fuseau +01:00) groupe par jour ; `$sum` et `$cond` comptent les alertes, `$avg` "
           "donne le score moyen, `$round`, `$divide` et `$multiply` le taux d'alerte. 19 jours. COLLSCAN (la "
           "date n'est pas indexée seule), acceptable pour un indicateur calculé à la demande.",
    "Q16": "`$unwind` produit un document par motif, regroupé ensuite par (motif, source). HIGH_AMOUNT arrive en "
           "tête (20 alertes, 25 points), puis ANOMALY_MODEL (11 alertes, 19,3 points en moyenne, car ses "
           "points varient avec le score d'anomalie).",
    "Q17": "`$group` par analyste compte les dossiers, les fraudes confirmées et les faux positifs (`$sum` avec "
           "`$cond`) et calcule le délai moyen (`$dateDiff`) ; `$lookup` ajoute le nom. Youssef Benali : 7 "
           "dossiers, 6 fraudes, 1 faux positif, 14 h en moyenne. Index `{ status: 1, priority: 1, opened_at: 1 }`.",
    "Q18": "Les opérations bloquées ou rejetées sont groupées par (type, ville) et leurs montants Decimal128 "
           "additionnés. 8 groupes ; en tête, les transferts de Tanger (5 opérations, 24 250 MAD). Index "
           "`{ status: 1, fraud.score: -1 }`.",
    "Q19": "Avant l'index : SORT ← COLLSCAN, 387 documents examinés et un tri en mémoire pour 19 résultats. "
           "Après `createIndex({ user_id: 1, created_at: -1 })` : LIMIT ← FETCH ← IXSCAN, 19 clés et 19 "
           "documents examinés, sans tri : l'index fournit l'ordre (règle ESR : égalité, puis tri).",
    "Q20": "L'index `{ user_id: 1, timestamp: -1 }` sert le filtre et le tri (IXSCAN, sans SORT). Sur 8 entrées : "
           "4 échecs, puis le 19/12 à 01:29 une connexion réussie depuis 185.220.101.47 et un appareil inconnu "
           "(`new_device: true`) : la prise de contrôle du compte.",
    "Q21": "Les échecs des 72 dernières heures sont groupés par IP (`$addToSet` des comptes visés, `$min` et "
           "`$max` des dates), puis filtrés après `$group`, comme un HAVING. 45.141.84.12 : 6 échecs sur deux "
           "comptes ; 185.220.101.47 : 4 échecs sur CLI-005 en 6 minutes. Index `{ action: 1, timestamp: -1 }`.",
    "Q22": "Le rôle est relu en base, puis le filtre choisi : `{}` pour ADMIN, `$or` (dossiers assignés ou libres) "
           "pour ANALYST, un filtre sans résultat pour CLIENT, comme dans l'API. ANA-003 voit ses 5 dossiers, "
           "l'administrateur les 5 plus récents, CLI-004 rien. Index `{ assigned_to: 1, status: 1 }`.",
    "Q23": "Pour chaque membre du personnel (index `{ role: 1, status: 1 }`), un `$lookup` à sous-pipeline "
           "compte ses actions sensibles dans `audit_logs` et `$size` en donne le nombre : 20 pour ADM-001 (gels "
           "et suspensions), 14 ou 15 pour les analystes, aucune pour ADM-002.",
    "N01": "Le motif `(u:User)-[:USES]->(d:Device)` est groupé par appareil (`collect`) puis filtré "
           "(`size(comptes) >= 3`) : DEV-RING-X9 est utilisé par 4 comptes suspendus, CLI-024 à CLI-027. La "
           "contrainte d'unicité sur `device_id` sert d'index.",
    "N02": "Le chemin variable `[:TRANSFERRED*3..5]` qui revient au départ décrit une boucle ; `all()` impose des "
           "montants d'au moins 1 000 MAD et moins de 6 h entre deux transferts. Résultat : MW-000021 → 22 → 23 "
           "→ 21 (4 900, 4 850 puis 4 800 MAD) en 80 minutes, le 12/12 et le 13/12. En SQL, il faudrait une "
           "requête récursive.",
    "N03": "Les transferts reçus sont groupés par portefeuille et par jour ; `collect(DISTINCT ...)` compte les "
           "émetteurs. MW-000020 (CLI-020) a reçu 6 900 MAD de 6 émetteurs le 16/12 : c'est le compte mule.",
    "N04": "`shortestPath` cherche le plus court chemin (6 relations au plus, de tout type) vers un compte "
           "signalé. Une distance de 3 signifie un échange d'argent direct avec un compte signalé : CLI-001, "
           "004, 005, 006, 010, 013 et 015 ; CLI-002, 003 et 008 sont à distance 4.",
    "N05": "La carte est identifiée par son empreinte HMAC, jamais par son numéro, qui reste chiffré dans "
           "MongoDB. La carte **** 9161 est enregistrée sur MW-000024 et MW-000025, deux comptes du réseau "
           "DEV-RING-X9. Contrainte d'unicité `card_fp`.",
    "N06": "Chaque signal du moteur est calculé dans un `CALL { }`, et `EXISTS { }` teste le cycle. Pour CLI-024 "
           "vers MW-000019 : 4 comptes sur l'appareil (SHARED_DEVICE, 25 points), bénéficiaire lui-même "
           "signalé (FRAUD_PROXIMITY, 20 points), un seul émetteur sur 24 h et aucun cycle.",
    "N07": "Le motif non orienté `-[:TRANSFERRED]-` compte les échanges avec des comptes signalés, dans les deux "
           "sens. CLI-019 a échangé avec 5 comptes signalés, CLI-021 à 023 avec 2 ; plusieurs clients ordinaires "
           "seulement avec CLI-020, la mule : ce sont les victimes de l'arnaque.",
    "N08": "C'est l'écriture de la synchronisation après le transfert de Q02. `MERGE` ne crée l'appareil et les "
           "relations que s'ils manquent, et `ON CREATE SET` ne renseigne les propriétés qu'à la création : "
           "rejouer l'événement ne crée aucun doublon. Résultat : 1 relation créée, 6 propriétés renseignées.",
    "N09": "Chemin variable de 1 à 5 relations depuis CLI-018 ; `min(length(p))` donne la distance de chaque "
           "compte : CLI-019 à 3, CLI-024 à 027 à 4, tous suspendus et signalés. Dans Neo4j Browser, `RETURN p` "
           "affiche ces chemins en graphe, comme l'écran « Réseau » de l'analyste.",
}


def mongo_queries() -> list[dict]:
    """Requêtes de requetes_metier.js : numéro, catégorie, cas d'utilisation, besoin, code."""
    js = (ROOT / "mongo" / "requetes_metier.js").read_text(encoding="utf-8")
    heads = list(re.finditer(r'titre\("(Q\d\d)",\s*"(.*?)",\s*"(.*?)",\s*((?:"(?:[^"\\]|\\.)*"\s*\+?\s*)+)\);\n',
                             js, re.S))
    out = []
    for i, m in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(js)
        code = js[m.end():end]
        cut = code.find("// ====")
        code = (code[:cut] if cut >= 0 else code).strip("\n")
        if m.group(1) == "Q23":
            code = code.split('\nprint("\\nFin du script')[0]
        besoin = "".join(re.findall(r'"((?:[^"\\]|\\.)*)"', m.group(4)))
        out.append({"num": m.group(1), "categorie": m.group(2), "uc": m.group(3), "besoin": besoin,
                    "code": code.rstrip()})
    assert [q["num"] for q in out] == [f"Q{i:02d}" for i in range(1, 24)]
    return out


def cypher_queries() -> list[dict]:
    cy = (ROOT / "neo4j" / "requetes_metier.cypher").read_text(encoding="utf-8")
    parts = re.split(r"// -{20,}\n// (N\d\d) — (.*)\n", cy)
    out = []
    for num, uc, body in zip(parts[1::3], parts[2::3], parts[3::3]):
        comment, _, code = body.partition("// " + "-" * 20)
        code = code.split("\n", 1)[1] if "\n" in code else ""
        lines = [l[3:] if l.startswith("// ") else l[2:] for l in comment.strip().splitlines()]
        besoin = " ".join(lines)
        besoin = besoin.split("Besoin : ", 1)[1] if "Besoin : " in besoin else besoin
        out.append({"num": num, "uc": uc.strip(), "besoin": besoin.strip(), "code": code.strip("\n")})
    assert [q["num"] for q in out] == [f"N{i:02d}" for i in range(1, 10)]
    return out
