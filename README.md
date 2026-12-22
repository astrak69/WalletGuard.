# WalletGuard — Détection de fraude dans un portefeuille mobile

Projet NoSQL 4IIR (sujet 12). MongoDB (base principale) + Neo4j (graphe de liens entre comptes).

## Démarrage

Prérequis : Docker Desktop, Python 3.12 ou plus récent. MongoDB Compass est facultatif.

```powershell
Copy-Item .env.example .env          # une seule fois
docker compose up -d                 # MongoDB (replica set rs0) + Neo4j
python -m venv .venv                 # une seule fois
.venv\Scripts\python -m pip install -r requirements.txt
```

Charger les données de test dans les deux bases, une fois que `docker compose ps` affiche les deux
conteneurs « healthy » (les bases vivent dans des volumes Docker, pas dans ce dossier : ces deux
scripts les recréent à l'identique, mêmes identifiants, mêmes hachages, mêmes chiffrements) :

```powershell
docker exec wallet-mongo mongosh "mongodb://localhost:27017/?directConnection=true" /scripts/donnees_test.js
docker exec wallet-neo4j cypher-shell -u neo4j -p fraudgraph2026 -f /scripts/donnees_test.cypher
```

`.env.example` contient des clés de développement : les numéros de carte des données de test
sont chiffrés avec la clé `DATA_ENCRYPTION_KEY_V1` qu'il contient. Données fictives uniquement.

Lancer l'application (API + interface web) :

```powershell
.venv\Scripts\python -m uvicorn app.main:app --port 8000
```

- Interface : http://localhost:8000 (comptes de démonstration proposés sur l'écran de connexion)
- Documentation de l'API : http://localhost:8000/docs
- Après un rechargement des données, redémarrer l'API (les compteurs de références sont lus au démarrage).
- La synchronisation MongoDB → Neo4j (change streams) démarre avec l'API. Reconstruction
  complète du graphe : `.venv\Scripts\python -m app.sync.neo4j_sync --rebuild`

Exécuter les requêtes métier :

```powershell
docker exec wallet-mongo mongosh "mongodb://localhost:27017/?directConnection=true" /scripts/requetes_metier.js
docker exec wallet-neo4j cypher-shell -u neo4j -p fraudgraph2026 -f /scripts/requetes_metier.cypher
```

- MongoDB Compass : `mongodb://localhost:27017/?directConnection=true`, base `fraud_wallet`
- Neo4j Browser : http://localhost:7474 (neo4j / fraudgraph2026)
- Mot de passe de tous les comptes de démonstration : `Wallet@2026`

## Régénérer les données

```powershell
.venv\Scripts\python -m generator.generate_test_data
```

Une seule simulation (1er nov. → 21 déc. 2026) produit `mongo/donnees_test.js`,
`neo4j/donnees_test.cypher`, le modèle `app/fraud/model/iforest.joblib`,
`generator/evaluation.json` et la liste des comptes de démonstration `static/demo_accounts.json`. Chaque transaction est notée par le vrai moteur de score
(`app/fraud`). Les hachages bcrypt et les chiffrements AES changent à chaque génération
(sels et nonces aléatoires) : c'est normal.

## Organisation

| Dossier | Rôle |
|---|---|
| `app/routers/`, `app/services/` | API REST (FastAPI) : authentification, portefeuille, dossiers, administration |
| `app/fraud/` | Moteur de score hybride : règles + Isolation Forest + signaux du graphe |
| `app/sync/` | Projection MongoDB → Neo4j par change streams |
| `static/` | Interface web (HTML/CSS/JS sans framework) : client, analyste, administrateur |
| `app/security/` | bcrypt (mots de passe), AES-256-GCM + empreinte HMAC (données bancaires) |
| `generator/` | Schémas `$jsonSchema`, index, simulation et scénarios de fraude |
| `mongo/` | Scripts mongosh (`donnees_test.js`, `requetes_metier.js`) |
| `neo4j/` | Scripts Cypher (`donnees_test.cypher`, `requetes_metier.cypher`) |
