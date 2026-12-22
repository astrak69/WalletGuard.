"""
captures_installation.py — captures du chapitre 4.1 (mise en place des bases) et exemples de
documents du chapitre 3. Lecture seule : ne modifie aucune donnée.

    .venv\\Scripts\\python rapport\\sources\\captures_installation.py
"""
from __future__ import annotations

import json
import subprocess
from datetime import datetime
from decimal import Decimal

from bson import Decimal128, ObjectId
from pymongo import MongoClient

from captures import CAP, NEO4J_PWD, RES, ROOT, render

MONGO_URI = "mongodb://localhost:27017/?directConnection=true"


def sh(args: list[str], stdin: str | None = None) -> str:
    run = subprocess.run(args, input=stdin, capture_output=True, text=True, encoding="utf-8", cwd=ROOT, check=True)
    return run.stdout


def installation() -> None:
    ps = sh(["docker", "compose", "ps", "--format", "table {{.Name}}\t{{.Image}}\t{{.Status}}\t{{.Ports}}"])
    render("Terminal  —  docker compose ps", ps.splitlines(), CAP / "I01.png", table=True)

    js = r'''
print("> rs.status()  (replica set : transactions ACID et change streams)");
print("  " + rs.status().set + " : " + rs.status().members.map(m => m.name + " " + m.stateStr).join(", "));
print("> collections, volumes, index et validation $jsonSchema");
db.getCollectionInfos().sort((a, b) => a.name.localeCompare(b.name)).forEach(c => print("  " +
  c.name.padEnd(13) + String(db[c.name].countDocuments()).padStart(4) + " documents " +
  String(db[c.name].getIndexes().length).padStart(3) + " index   validation : " +
  (c.options.validator ? c.options.validationLevel + " / " + c.options.validationAction : "aucune")));
'''
    out = sh(["docker", "exec", "wallet-mongo", "mongosh", MONGO_URI.replace("/?", "/fraud_wallet?"), "--quiet",
              "--eval", js])
    render("mongosh  —  fraud_wallet", out.splitlines(), CAP / "I02.png", table=True)

    def cypher(q: str) -> list[str]:
        out = sh(["docker", "exec", "-i", "wallet-neo4j", "cypher-shell", "-u", "neo4j", "-p", NEO4J_PWD,
                  "--format", "verbose"], stdin=q)
        return [l for l in out.splitlines() if l and not l.startswith("ready to start")]
    left = (cypher("MATCH (n) RETURN labels(n)[0] AS label, count(*) AS noeuds ORDER BY label;") + [""]
            + cypher("MATCH ()-[r]->() RETURN type(r) AS relation, count(*) AS relations ORDER BY relation;"))
    right = (cypher("SHOW CONSTRAINTS YIELD name, labelsOrTypes, properties RETURN name, labelsOrTypes, properties;")
             + [""] + cypher("SHOW INDEXES YIELD name, entityType, labelsOrTypes, properties "
                             "WHERE name = 'transfer_at' RETURN name, entityType, labelsOrTypes, properties;"))
    render("cypher-shell  —  neo4j", [], CAP / "I03.png", columns=[left, right])


# ------------------------------------------------------------------ exemples de documents (chap. 3)
def fmt(v, indent: int = 0) -> str:
    """Affichage proche de mongosh, compact : un champ de premier niveau par ligne."""
    if isinstance(v, ObjectId):
        return f'ObjectId("{v}")'
    if isinstance(v, datetime):
        return f'ISODate("{v.strftime("%Y-%m-%dT%H:%M:%SZ")}")'
    if isinstance(v, (Decimal128, Decimal)):
        return f'Decimal128("{v}")'
    if isinstance(v, dict):
        inner = ", ".join(f"{k}: {fmt(x)}" for k, x in v.items())
        return "{ " + inner + " }"
    if isinstance(v, list):
        return "[ " + ", ".join(fmt(x) for x in v) + " ]"
    return json.dumps(v, ensure_ascii=False)


def document(doc: dict, keep: dict[str, int] | None = None, drop: tuple[str, ...] = ()) -> str:
    """`keep` : pour un tableau, nombre d'éléments affichés (les autres sont résumés)."""
    keep = keep or {}
    lines = ["{"]
    for k, v in doc.items():
        if k in drop:
            continue
        if isinstance(v, list) and v and isinstance(v[0], dict):
            n = keep.get(k, len(v))
            lines.append(f"  {k}: [")
            for x in v[:n]:
                lines.append(f"    {fmt(x)},")
            if len(v) > n:
                lines.append(f"    // … {len(v) - n} autre(s) élément(s)")
            lines.append("  ],")
        else:
            lines.append(f"  {k}: {fmt(v)},")
    lines.append("}")
    return "\n".join(lines)


def exemples() -> None:
    db = MongoClient(MONGO_URI)["fraud_wallet"]
    user = db.users.find_one({"user_code": "CLI-005"})
    wallet = db.wallets.find_one({"user_id": user["_id"]})
    tx = db.transactions.find_one({"reference": "TX-00000374"})
    case = db.fraud_cases.find_one({"case_number": "FC-0021"})
    out = {
        "users": document(user, keep={"devices": 2}),
        "wallets": document(wallet),
        "merchants": document(db.merchants.find_one({}, sort=[("merchant_code", 1)])),
        "transactions": document(tx, keep={"reasons": 9}),
        "fraud_cases": document(case, keep={"notes": 2}),
        "audit_logs": document(db.audit_logs.find_one({"action": "LOGIN_FAILED", "user_id": user["_id"]})),
        "counters": "\n".join(fmt(c) for c in db.counters.find()),
    }
    (RES / "exemples_documents.json").write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")
    for k, v in out.items():
        print(f"== {k}\n{v}\n")


if __name__ == "__main__":
    installation()
    exemples()
