"""
rapport.py — génère le rapport Word du projet (rapport/Rapport_NoSQL_Fraude_Portefeuille.docx).

    .venv\\Scripts\\python rapport\\sources\\rapport.py

Entrées : diagrammes (rapport/diagrammes), captures (rapport/captures), sorties réelles des
requêtes (rapport/resultats), scripts du projet (mongo/, neo4j/, generator/schemas.py).
La table des matières, les listes et les numéros de page sont des champs Word : ils sont mis à
jour à l'export PDF (rapport/sources/exporter_pdf.ps1).
"""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.shared import Pt

sys.path.insert(0, str(Path(__file__).resolve().parent))
from code_format import shell_pretty, wrap_code                      # noqa: E402
from docx_outils import NAVY, Doc                                    # noqa: E402
from rapport_requetes import EXPLICATIONS, ROOT, TITRES, cypher_queries, mongo_queries  # noqa: E402

sys.path.insert(0, str(ROOT))
from generator.schemas import INDEXES, VALIDATORS                    # noqa: E402

RAP = ROOT / "rapport"
DIA, CAP, RES = RAP / "diagrammes", RAP / "captures", RAP / "resultats"
OUT = RAP / "Rapport_NoSQL_Fraude_Portefeuille.docx"
DEPOT = "https://github.com/astrak69/WalletGuard."
LEFT, CENTER = WD_ALIGN_PARAGRAPH.LEFT, WD_ALIGN_PARAGRAPH.CENTER

QNUMS = [f"Q{i:02d}" for i in range(1, 24)]
NNUMS = [f"N{i:02d}" for i in range(1, 10)]
FIGURES = ["gantt", "uc_global", "uc_client", "uc_analyste", "uc_admin", "seq_auth", "seq_dossier",
           "seq_operation", "classes", "modele_mongo", "architecture", "modele_neo4j", "pipeline_ia",
           "I01", "I02", "I03"] + QNUMS + NNUMS
TABLEAUX = ["existant", "objectifs", "familles", "taches", "acteurs", "bf", "bnf", "uc_auth", "uc_operation",
            "uc_dossier", "outils", "classes_collections", "index", "repartition", "roles", "entrees_ia",
            "regles", "evaluation", "volumes", "couverture"]

doc = Doc(figures=FIGURES, tables=TABLEAUX)
F, T = doc.F, doc.T


def lower_first(s: str) -> str:
    return s[0].lower() + s[1:]


# ===================================================================================== pages préliminaires
def page_de_garde() -> None:
    def ligne(text, size, bold=False, color=None, before=0, after=4, highlight=False):
        doc.p(text, align=CENTER, size=size, bold=bold, color=color, before=before, after=after)
        if highlight:
            doc.highlight_last()

    ligne("[Nom de l'établissement]", 15, bold=True, color=NAVY, before=20, highlight=True)
    ligne("Filière : [intitulé de la filière] – 4IIR", 12, highlight=True)
    ligne("Bases de données modernes – Module NoSQL", 12, after=70)
    ligne("Rapport de projet", 13, color="595959", after=10)
    ligne("WalletGuard", 30, bold=True, color=NAVY, after=4)
    ligne("Détection de fraude dans un portefeuille mobile", 18, bold=True, color=NAVY, after=8)
    ligne("Sujet n° 12 – MongoDB et Neo4j", 12, color="595959", after=90)
    ligne("Réalisé par", 11, color="595959", after=2)
    ligne("Rayane Bouallaga – Yassine Belmahi", 14, bold=True, after=22)
    ligne("Encadré par", 11, color="595959", after=2)
    ligne("[Nom de l'encadrant]", 14, bold=True, highlight=True, after=90)
    ligne("Année universitaire 2026-2027", 12, bold=True)


def preliminaires() -> None:
    doc.page_break()
    doc.title("Résumé")
    doc.p("Les portefeuilles mobiles rendent les paiements instantanés, et la fraude aussi : prise de "
          "contrôle de compte, vol de téléphone, faux comptes, comptes mules, blanchiment. WalletGuard "
          "analyse chaque opération en temps réel (montant, heure, appareil, lieu) et explique sa "
          "décision. MongoDB, base principale, stocke clients, portefeuilles, transactions, dossiers de "
          "fraude et journal d'audit, avec validation $jsonSchema, index et transactions ACID ; Neo4j "
          "relie comptes, appareils, cartes et transferts pour révéler les réseaux. Un score hybride "
          "(règles, Isolation Forest, signaux du graphe) approuve, met en revue ou bloque l'opération, "
          "et chaque alerte ouvre un dossier traité par un analyste. L'API FastAPI applique JWT, rôles, "
          "bcrypt et chiffrement AES-256-GCM. Sur 386 opérations de test : précision 95,7 %, rappel 66,7 %.")
    doc.p("**Mots-clés :** NoSQL, MongoDB, Neo4j, détection de fraude, portefeuille mobile, Isolation "
          "Forest, graphe, sécurité, FastAPI.", before=6)

    doc.page_break()
    doc.title("Table des matières")
    doc.field_par('TOC \\o "1-3" \\h \\z \\u', "Mettre à jour le champ pour afficher la table des matières.")
    doc.page_break()
    doc.title("Liste des figures")
    doc.field_par('TOC \\h \\z \\c "Figure"', "Mettre à jour le champ pour afficher la liste des figures.")
    doc.page_break()
    doc.title("Liste des tableaux")
    doc.field_par('TOC \\h \\z \\c "Tableau"', "Mettre à jour le champ pour afficher la liste des tableaux.")
    doc.page_break()
    doc.title("Liste des abréviations")
    abr = [("ACID", "Atomicité, Cohérence, Isolation, Durabilité (propriétés d'une transaction)"),
           ("AES-GCM", "Advanced Encryption Standard, mode Galois/Counter (chiffrement authentifié)"),
           ("API", "Application Programming Interface"),
           ("BSON", "Binary JSON, format de stockage des documents MongoDB"),
           ("COLLSCAN", "Parcours complet d'une collection (plan d'exécution MongoDB)"),
           ("CRUD", "Create, Read, Update, Delete"),
           ("CSP", "Content Security Policy (politique de sécurité du contenu web)"),
           ("ESR", "Equality, Sort, Range : ordre des champs d'un index composé"),
           ("HMAC", "Hash-based Message Authentication Code"),
           ("IA", "Intelligence artificielle"),
           ("IP", "Internet Protocol (adresse réseau)"),
           ("IXSCAN", "Parcours d'un index (plan d'exécution MongoDB)"),
           ("JSON", "JavaScript Object Notation"),
           ("JWT", "JSON Web Token (jeton d'authentification signé)"),
           ("KYC", "Know Your Customer (niveau de vérification d'identité du client)"),
           ("MAD", "Dirham marocain"),
           ("NoSQL", "Not only SQL : bases de données non relationnelles"),
           ("RBAC", "Role-Based Access Control (contrôle d'accès par rôle)"),
           ("REST", "Representational State Transfer (style d'API web)"),
           ("RIB", "Relevé d'identité bancaire"),
           ("UC", "Use case, cas d'utilisation"),
           ("UML", "Unified Modeling Language")]
    doc.grid([], [[f"**{a}**", d] for a, d in abr], [3.2, 12.8], size=10.5, zebra=False, borders=False)


# ===================================================================================== introduction
def introduction() -> None:
    doc.new_section(fmt="decimal", start=1)
    doc.h1("Introduction générale")
    doc.p("Le paiement mobile s'est imposé pour les transferts entre particuliers, les achats chez les "
          "commerçants, les recharges et les retraits. Sa rapidité profite aussi aux fraudeurs : une fois "
          "transféré, l'argent peut être retiré en quelques minutes. La détection doit donc intervenir "
          "pendant l'opération, avant que l'argent ne sorte, et rester compréhensible pour les analystes "
          "qui vérifient ensuite les cas douteux.")
    doc.p("Le sujet n° 12 du module NoSQL demande de gérer les comptes, paiements et transferts d'une "
          "application de paiement mobile, d'analyser chaque transaction (montant, heure, appareil, lieu) "
          "pour détecter les opérations frauduleuses que des analystes vérifient ensuite, et de protéger "
          "les données bancaires par chiffrement. Le projet doit utiliser MongoDB comme base principale et "
          "une seconde famille NoSQL, et comporter une partie sécurité et un volet d'intelligence "
          "artificielle.")
    doc.p("Nous avons réalisé **WalletGuard**, une application complète : une API FastAPI et une interface "
          "web à trois espaces (client, analyste, administrateur), une base MongoDB pour les données de "
          "l'application et une base Neo4j pour les liens entre comptes. Chaque opération reçoit un score "
          "de risque de 0 à 100, calculé par un moteur hybride et explicable ; selon ce score, elle est "
          "exécutée, mise en attente de vérification ou bloquée.")
    doc.p("Le rapport suit la démarche du projet. Le chapitre 1 présente le contexte, l'existant, nos "
          "objectifs et le choix des bases. Le chapitre 2 analyse les besoins fonctionnels et non "
          "fonctionnels. Le chapitre 3 décrit la conception : diagrammes UML, modèles de données MongoDB "
          "et Neo4j, sécurité et module d'IA. Le chapitre 4 présente la réalisation : installation, "
          "données de test et requêtes métier. La conclusion fait le bilan et ouvre des perspectives.")


# ===================================================================================== chapitre 1
def chapitre1() -> None:
    doc.h1("Chapitre 1 – Contexte général du projet")
    doc.h2("1.1 Domaine et problématique")
    doc.p("Un portefeuille mobile (*mobile wallet*) est un compte de monnaie électronique piloté depuis un "
          "téléphone. Il sert à quatre opérations : le transfert vers un autre portefeuille, le paiement "
          "chez un commerçant, la recharge et le retrait. Chaque opération laisse un contexte riche : "
          "montant, heure, appareil, adresse IP et position.")
    doc.p("Les fraudes visées par le projet sont celles que nos données de test simulent :", keep=True)
    doc.bullets([
        "**prise de contrôle de compte** : l'attaquant obtient le mot de passe, se connecte depuis un "
        "appareil inconnu, souvent la nuit, puis vide le compte ;",
        "**vol de téléphone** : le voleur utilise l'appareil de la victime, déjà connu du système, pour "
        "enchaîner des opérations ;",
        "**réseau de faux comptes** : des comptes récents partagent le même téléphone et la même carte ;",
        "**arnaque et compte mule** : des victimes envoient de l'argent à un même compte, qui le retire "
        "aussitôt ;",
        "**blanchiment circulaire** : l'argent tourne entre quelques comptes et revient à son point de "
        "départ en quelques heures ;",
        "**déplacement impossible** : deux opérations d'un même client trop éloignées pour le temps écoulé."])
    doc.p("La problématique est triple : décider pendant l'opération, expliquer chaque décision, et voir "
          "au-delà d'une transaction isolée les liens (appareils, cartes, transferts) qui trahissent un "
          "réseau, tout en protégeant des données personnelles et bancaires sensibles.", before=4)

    doc.h2("1.2 Étude de l'existant et solution proposée")
    doc.h3("1.2.1 Existant")
    doc.p(f"Les solutions courantes reposent sur quatre approches, souvent combinées (tableau {T('existant')}).")
    doc.table("existant", "Approches existantes de la détection de fraude et leurs limites",
              ["Approche", "Principe", "Limites"],
              [["Règles fixes", "Un seuil de montant ou de fréquence déclenche une alerte",
                "Contournées en fractionnant les montants ; nombreux faux positifs ; ne voient pas les réseaux"],
               ["Contrôle manuel a posteriori", "Des agents examinent les opérations après coup",
                "Trop tardif : l'argent est déjà sorti ; ne suit pas le volume"],
               ["Modèle statistique seul", "Un score appris sur l'historique",
                "Décision difficile à expliquer ; ignore les liens entre comptes"],
               ["Base relationnelle seule", "Transactions en tables, analyse par jointures",
                "Chaînes et cycles de transferts = jointures récursives coûteuses ; schéma rigide pour "
                "des contextes variés"]],
              [3.6, 5.4, 7.0])
    doc.p("Aucune de ces approches ne couvre seule les trois besoins : décider vite, expliquer et voir les "
          "réseaux.")
    doc.h3("1.2.2 Solution proposée")
    doc.p("WalletGuard combine ces approches dans une architecture à deux bases :", keep=True)
    doc.bullets([
        "un **score hybride** : règles métier, modèle d'anomalies Isolation Forest et signaux du graphe, "
        "additionnés en points ; chaque point est justifié par un motif ;",
        "**trois décisions** : approuver (score inférieur à 40), mettre en revue (de 40 à 69 : l'argent ne "
        "bouge pas) ou bloquer (70 et plus) ; toute alerte ouvre un dossier de fraude ;",
        "**MongoDB** pour les données de l'application et **Neo4j** pour les liens entre comptes ;",
        "une **interface par rôle** : le client opère, l'analyste enquête et décide, l'administrateur gère "
        "les comptes et audite les accès."])
    doc.p("Sa valeur ajoutée tient dans l'explication : client, analyste et administrateur voient pourquoi "
          "une opération est retenue.", before=4)
    doc.h3("1.2.3 Objectifs vérifiables")
    doc.p(f"Le tableau {T('objectifs')} fixe les objectifs, l'indicateur qui permet de les vérifier et le "
          "résultat obtenu.")
    doc.table("objectifs", "Objectifs du projet et résultats obtenus",
              ["Objectif", "Indicateur vérifiable", "Résultat obtenu"],
              [["Décider pour chaque opération", "Score, décision et motifs enregistrés avec la transaction",
                "386 opérations évaluées (sous-document `fraud`)"],
               ["Détecter les fraudes simulées", "Précision et rappel sur les opérations étiquetées",
                "Précision 95,7 %, rappel 66,7 % (22 fraudes sur 33)"],
               ["Expliquer chaque décision", "Motifs codés, libellés et pondérés", "15 motifs distincts (Q16)"],
               ["Révéler les réseaux", "Requêtes Cypher sur appareils, mules et cycles",
                "Réseau DEV-RING-X9, mule MW-000020, boucle MW-000021 → 22 → 23 (N01 à N03)"],
               ["Garantir la cohérence des soldes", "Transfert en transaction ACID, tout ou rien",
                "Débit et crédit validés ensemble (Q02)"],
               ["Protéger les données", "Mots de passe hachés, données bancaires chiffrées, accès par rôle",
                "bcrypt coût 12, AES-256-GCM, 3 rôles (Q22)"],
               ["Couvrir les requêtes exigées", "Nombre de requêtes par catégorie",
                f"23 requêtes MongoDB et 9 Cypher (tableau {T('couverture')})"]],
              [4.4, 5.8, 5.8])

    doc.h2("1.3 Choix des bases NoSQL et planification")
    doc.h3("1.3.1 MongoDB, base principale")
    doc.p("Les données de l'application sont des documents : une transaction porte son contexte (appareil, "
          "IP, position) et son évaluation (score, motifs pondérés), dont le contenu varie selon le type "
          "d'opération et les motifs déclenchés. MongoDB les stocke en un seul document, écrit et lu d'un "
          "bloc, tout en garantissant leur forme par des validateurs $jsonSchema. Il offre aussi ce que la "
          "gestion d'argent exige : transactions ACID multi-documents (replica set), type Decimal128 pour "
          "les montants, index composés et géographiques, pipeline d'agrégation pour le tableau de bord, "
          "et *change streams* pour alimenter Neo4j.")
    doc.h3("1.3.2 Neo4j, seconde base")
    doc.p("La fraude organisée se voit dans les liens : un téléphone partagé par quatre comptes, un compte "
          "alimenté par six émetteurs dans la journée, de l'argent qui revient à son point de départ. Ce "
          "sont des parcours de graphe de longueur variable. Neo4j les exprime directement en Cypher "
          "(`[:TRANSFERRED*3..5]`, `shortestPath`) et les exécute en suivant les relations, sans jointure. "
          "Neo4j gère donc les entités qu'il traite mieux que MongoDB : clients, portefeuilles, appareils, "
          "cartes et commerçants comme nœuds ; possession, utilisation, financement, transferts et "
          "paiements comme relations.")
    doc.p("Cassandra, l'autre famille étudiée, est conçue pour des écritures massives selon des requêtes "
          "connues d'avance ; elle n'offre ni parcours de liens ni transactions sur plusieurs partitions. "
          f"Le tableau {T('familles')} résume la comparaison.")
    doc.table("familles", "Besoins du projet et familles NoSQL",
              ["Besoin du projet", "MongoDB", "Neo4j", "Cassandra"],
              [["Documents riches et validés (transaction, contexte, évaluation)", "Oui : documents imbriqués, $jsonSchema",
                "Propriétés simples sur nœuds et relations", "Lignes larges, modèle guidé par les requêtes"],
               ["Transactions sur plusieurs entités (débit et crédit)", "Oui (replica set)", "Oui",
                "Non : transactions légères sur une seule partition"],
               ["Parcours de liens à plusieurs sauts (cycles, mules, proximité)", "Limité ($graphLookup)",
                "Natif : chemins variables, shortestPath", "Non"],
               ["Indicateurs du tableau de bord", "Pipeline d'agrégation", "Possible", "Limité"]],
              [5.2, 3.6, 3.6, 3.6])
    doc.h3("1.3.3 Planification et rôles")
    doc.p("Le projet a été mené du vendredi 18 au mardi 22 décembre 2026, avant la soutenance du mercredi "
          f"23 décembre à 15 h. Le tableau {T('taches')} détaille les tâches et la figure {F('gantt')} leur "
          "enchaînement.")
    doc.table("taches", "Découpage du projet en tâches",
              ["Tâche", "Période", "Livrable", "Responsable"],
              [["T1 Étude du sujet et des consignes", "18/12", "Choix validés", "Binôme"],
               ["T2 Choix des bases, conception UML et modèles", "18 – 19/12", "Diagrammes, modèles de données", "Binôme"],
               ["T3 Environnement Docker (MongoDB rs0, Neo4j)", "19/12", "docker-compose.yml", "Binôme"],
               ["T4 Données de test et requêtes métier", "19 – 20/12", "Scripts .js et .cypher", "Binôme"],
               ["T5 Moteur de score hybride (volet IA)", "20 – 21/12", "app/fraud, modèle entraîné", "Binôme"],
               ["T6 API FastAPI et sécurité", "20 – 21/12", "app/ (routes, sécurité, synchronisation)", "Binôme"],
               ["T7 Interface web (client, analyste, admin)", "21 – 22/12", "static/", "Binôme"],
               ["T8 Tests de bout en bout et corrections", "21 – 22/12", "Scénarios vérifiés", "Binôme"],
               ["T9 Rapport", "21 – 22/12", "Rapport PDF", "Binôme"],
               ["T10 Diapositives et répétition", "22/12", "Présentation", "Binôme"]],
              [6.4, 2.3, 5.0, 2.3], center_cols=(1, 3))
    doc.figure("gantt", DIA / "gantt.png", "Diagramme de Gantt du projet (18 au 23 décembre 2026)")
    doc.p("Toutes les tâches ont été réalisées en binôme par Rayane Bouallaga et Yassine Belmahi : chacun "
          "peut ainsi présenter et justifier l'ensemble du projet.")


# ===================================================================================== chapitre 2
def chapitre2() -> None:
    doc.h1("Chapitre 2 – Analyse des besoins fonctionnels et non fonctionnels")
    doc.h2("2.1 Acteurs et besoins fonctionnels")
    doc.h3("2.1.1 Acteurs")
    doc.p(f"L'application a trois acteurs humains, qui correspondent aux trois rôles techniques (tableau "
          f"{T('acteurs')}). Le moteur de score n'est pas un acteur : c'est un composant interne, déclenché "
          "par chaque opération.")
    doc.table("acteurs", "Acteurs de l'application",
              ["Acteur", "Rôle dans l'application", "Rôle technique"],
              [["Client", "Titulaire d'un portefeuille : effectue des opérations, consulte son solde et son "
                          "historique", "CLIENT"],
               ["Analyste fraude", "Examine les alertes, traite les dossiers de fraude, enquête sur les réseaux",
                "ANALYST"],
               ["Administrateur", "Gère les comptes (déverrouillage, suspension), audite les accès, supervise "
                                  "les dossiers", "ADMIN"]],
              [3.2, 9.8, 3.0], center_cols=(2,), bold_first=True)
    doc.h3("2.1.2 Besoins fonctionnels")
    doc.p(f"Le tableau {T('bf')} liste les besoins avec leur cas d'utilisation et leur réalisation. Les "
          "besoins sans écran (inscription, confirmation d'un appareil, enquête sur une adresse IP) sont "
          "réalisés par des requêtes métier.")
    W = "Interface web + API"
    doc.table("bf", "Besoins fonctionnels",
              ["Besoin : le système doit permettre…", "UC", "Réalisation"],
              [["à un visiteur de s'inscrire comme client (mot de passe haché, premier appareil)", "UC1",
                "Requête Q01"],
               ["au client d'effectuer un transfert, un paiement, une recharge ou un retrait", "UC2", W],
               ["au client de consulter son solde et l'historique de ses opérations", "UC3", W],
               ["au client de confirmer un nouvel appareil", "UC4", "Requête Q10"],
               ["à l'analyste de consulter les alertes classées par priorité et par score", "UC5", W],
               ["à l'analyste de prendre en charge, d'annoter et de clôturer un dossier (fraude confirmée ou "
                "faux positif), avec gel éventuel du portefeuille", "UC6", W],
               ["à l'analyste d'enquêter sur un appareil ou une adresse IP", "UC7", "Requêtes Q07, Q12, N01"],
               ["à l'analyste d'analyser les réseaux de fraude (appareils partagés, mules, cycles)", "UC8",
                W + " (écran Réseau), N01 à N09"],
               ["à l'administrateur de déverrouiller ou de suspendre un compte", "UC9", W],
               ["à l'analyste et à l'administrateur de consulter le tableau de bord", "UC10", W],
               ["à l'administrateur d'auditer les accès (journal filtré)", "UC11", W],
               ["à chaque utilisateur de s'authentifier et de n'accéder qu'aux fonctions de son rôle", "–", W],
               ["**Volet IA** : d'évaluer chaque opération en temps réel et de lui attribuer un score de 0 à 100, "
                "une décision et des motifs", "UC2", "Moteur hybride, à chaque opération"]],
              [10.0, 1.4, 4.6], center_cols=(1,))
    doc.h3("2.1.3 Volet IA")
    doc.p("L'IA est chargée de la détection d'anomalies sur les opérations. Elle porte sur les transactions "
          "(montant, heure, appareil, lieu, vélocité) et sur les liens entre comptes du graphe. Pour chaque "
          "opération, elle produit un score de 0 à 100, une décision et des motifs pondérés, enregistrés "
          "dans le sous-document `fraud` de la transaction. L'analyste étiquette ensuite les cas (fraude "
          "confirmée ou faux positif), et le tableau de bord en déduit la part d'alertes confirmées.")

    doc.h2("2.2 Besoins non fonctionnels")
    doc.p(f"Chaque exigence est associée à un critère mesurable (tableau {T('bnf')}).")
    doc.table("bnf", "Besoins non fonctionnels et critères mesurables",
              ["Exigence", "Critère mesurable", "Mise en œuvre"],
              [["Sécurité : authentification", "Toute route de l'API, sauf la connexion, refuse une requête "
                "sans jeton valide (401) ; jeton valable 30 min", "JWT HS256 ; utilisateur relu en base à "
                "chaque requête"],
               ["Sécurité : rôles et droits", "Une route hors du rôle renvoie 403 ; un analyste ne voit que "
                "ses dossiers et les dossiers libres", "RBAC CLIENT, ANALYST, ADMIN (Q22)"],
               ["Sécurité : mots de passe", "Aucun mot de passe en clair en base ; compte verrouillé après "
                "5 échecs consécutifs", "bcrypt, coût 12 ; statut LOCKED"],
               ["Sécurité : données bancaires", "Aucun numéro de carte ou de RIB en clair en base",
                "AES-256-GCM, empreinte HMAC, 4 derniers chiffres"],
               ["Sécurité : injections", "Une entrée au champ inconnu ou mal typé (objet `$ne`…) est "
                "rejetée (422)", "Modèles Pydantic stricts ; Cypher paramétré ; CSP"],
               ["Sécurité : journalisation", "Chaque connexion et chaque action sensible crée une entrée "
                "datée (IP, appareil, résultat)", "Collection `audit_logs` (Q20 à Q23)"],
               ["Performance", "Les requêtes fréquentes passent par un index : documents examinés égaux aux "
                "résultats", "20 index ; Q19 : de 387 à 19 documents examinés"],
               ["Disponibilité et fiabilité", "Un transfert est appliqué entièrement ou pas du tout ; une "
                "panne de Neo4j ne bloque pas les opérations", "Transactions ACID ; mode dégradé ; reprise "
                "par jeton (*resume token*)"],
               ["Évolutivité", "Ajouter une règle ne change pas le schéma ; le graphe se reconstruit depuis "
                "MongoDB", "Motifs en tableau de sous-documents ; option `--rebuild`"],
               ["Ergonomie", "Chaque décision affiche son score et ses motifs en français ; un espace par "
                "rôle", "Interface web à trois espaces"],
               ["Maintenabilité", "La base de test se recrée à l'identique en une commande ; versions du "
                "moteur et du modèle tracées", "`donnees_test.js` ; `engine_version`, `model_version`"]],
              [3.6, 7.0, 5.4], bold_first=True)

    doc.h2("2.3 Diagrammes de cas d'utilisation")
    doc.p(f"La figure {F('uc_global')} donne la vue d'ensemble : onze cas d'utilisation répartis entre les "
          "trois acteurs ; l'évaluation du risque par le score hybride est incluse dans chaque opération "
          "(UC2).")
    doc.figure("uc_global", DIA / "cas_utilisation_global.png", "Diagramme de cas d'utilisation global",
               width=12.5)
    doc.p(f"Les figures {F('uc_client')} à {F('uc_admin')} détaillent chaque module. Côté client, "
          "l'ouverture d'un dossier de fraude étend l'opération lorsque le score atteint 40.")
    doc.figure("uc_client", DIA / "cas_utilisation_client.png", "Cas d'utilisation du module client", width=11.5)
    doc.p("Côté analyste, traiter un dossier inclut sa prise en charge et sa clôture ; le gel du "
          "portefeuille étend la clôture lorsque la fraude est confirmée.")
    doc.figure("uc_analyste", DIA / "cas_utilisation_analyste.png", "Cas d'utilisation du module analyste",
               width=11.5)
    doc.p("Le module d'administration regroupe la gestion des comptes, l'audit des accès, le tableau de "
          "bord et la supervision des dossiers.")
    doc.figure("uc_admin", DIA / "cas_utilisation_admin.png", "Cas d'utilisation du module administration",
               width=11.5)

    doc.h3("2.3.1 Descriptions textuelles")
    doc.p(f"Les tableaux {T('uc_auth')} à {T('uc_dossier')} décrivent les trois cas les plus importants.")

    def fiche(key, titre, lignes):
        doc.table(key, titre, [], [[f"**{k}**", v] for k, v in lignes], [3.4, 12.6], zebra=False)

    fiche("uc_auth", "Description du cas « S'authentifier »", [
        ("Acteurs", "Client, analyste, administrateur"),
        ("Préconditions", "Le compte existe et son statut est ACTIVE."),
        ("Scénario nominal", "1. L'utilisateur saisit son e-mail et son mot de passe.\n"
                             "2. Le système retrouve le compte et vérifie le mot de passe contre le hash bcrypt.\n"
                             "3. Il remet à zéro le compteur d'échecs et journalise LOGIN_SUCCESS (IP, appareil, "
                             "nouvel appareil ou non).\n"
                             "4. Il renvoie un jeton JWT valable 30 minutes.\n"
                             "5. L'interface ouvre l'espace correspondant au rôle."),
        ("Scénarios alternatifs", "2a. E-mail inconnu : vérification d'un hash factice (même temps de "
                                  "réponse), refus « Identifiants invalides » (401).\n"
                                  "2b. Mot de passe faux : le compteur d'échecs augmente ; au 5e échec "
                                  "consécutif, le compte passe à LOCKED (ACCOUNT_LOCKED).\n"
                                  "2c. Compte verrouillé ou suspendu : refus (403) et entrée LOGIN_FAILED."),
        ("Postconditions", "L'utilisateur dispose d'un jeton ; à chaque requête, son compte et son rôle sont "
                           "relus en base.")])
    fiche("uc_operation", "Description du cas « UC2 Effectuer une opération »", [
        ("Acteur", "Client"),
        ("Préconditions", "Le client est authentifié et son portefeuille est actif."),
        ("Scénario nominal", "1. Le client choisit le type d'opération, le montant, le bénéficiaire ou le "
                             "commerçant, et la ville.\n"
                             "2. Le système contrôle le plafond par opération, le plafond journalier et le solde.\n"
                             "3. Il calcule les caractéristiques (historique MongoDB) et les signaux du graphe "
                             "(Neo4j).\n"
                             "4. Le moteur hybride renvoie un score, une décision et des motifs.\n"
                             "5. Score inférieur à 40 : une transaction ACID débite, crédite et enregistre "
                             "l'opération (COMPLETED).\n"
                             "6. Le client voit le résultat, le score, les motifs et son nouveau solde."),
        ("Scénarios alternatifs", "2a. Plafond dépassé, solde insuffisant ou bénéficiaire inactif : refus "
                                  "sans écriture.\n"
                                  "3a. Neo4j indisponible : score calculé sans les signaux du graphe "
                                  "(`graph_available` à false).\n"
                                  "5a. Score de 40 à 69 : opération PENDING_REVIEW, aucun mouvement d'argent, "
                                  "dossier de fraude ouvert.\n"
                                  "5b. Score de 70 ou plus : opération BLOCKED, dossier de priorité haute."),
        ("Postconditions", "L'opération est enregistrée avec son évaluation ; le graphe Neo4j est mis à jour "
                           "par la synchronisation.")])
    fiche("uc_dossier", "Description du cas « UC6 Traiter un dossier de fraude »", [
        ("Acteur", "Analyste fraude (l'administrateur peut aussi clôturer)"),
        ("Préconditions", "L'analyste est authentifié ; le dossier est ouvert et non attribué."),
        ("Scénario nominal", "1. L'analyste ouvre la liste des dossiers visibles (les siens et les dossiers "
                             "libres), triés par priorité.\n"
                             "2. Il consulte le détail : transaction, motifs, historique et réseau du client "
                             "(Neo4j).\n"
                             "3. Il prend le dossier en charge : statut IN_REVIEW, journalisé (CASE_ASSIGNED).\n"
                             "4. Il ajoute des notes d'enquête.\n"
                             "5. Il clôture : fraude confirmée (opération rejetée) ou faux positif "
                             "(opération exécutée).\n"
                             "6. Le système enregistre l'étiquette `fraud.label` et journalise CASE_RESOLVED."),
        ("Scénarios alternatifs", "3a. Le dossier vient d'être pris par un autre analyste : refus (409).\n"
                                  "5a. Fraude confirmée avec gel : portefeuille FROZEN, compte SUSPENDED "
                                  "(WALLET_FROZEN).\n"
                                  "5b. Faux positif mais solde devenu insuffisant : l'opération n'est pas "
                                  "exécutée et une note l'indique.\n"
                                  "5c. Clôture demandée par un autre analyste que l'assigné : refus (403)."),
        ("Postconditions", "Le dossier, la transaction et éventuellement le portefeuille sont mis à jour dans "
                           "une seule transaction ACID ; chaque étape est dans le journal d'audit.")])


# ===================================================================================== chapitre 3
def chapitre3() -> None:
    doc.h1("Chapitre 3 – Conception")
    doc.h2("3.1 Conception UML")
    doc.h3("3.1.1 Diagrammes de séquence")
    doc.p(f"La figure {F('seq_auth')} détaille l'authentification : le serveur compare le mot de passe au "
          "hash bcrypt, compte les échecs, journalise chaque tentative et renvoie un jeton JWT ; à chaque "
          "requête suivante, le compte et le rôle sont relus en base.")
    doc.figure("seq_auth", DIA / "sequence_authentification.png", "Diagramme de séquence « S'authentifier »",
               width=12)
    doc.p(f"La figure {F('seq_dossier')} suit le traitement d'un dossier : prise en charge conditionnelle (le "
          "dossier doit être ouvert), consultation du réseau dans Neo4j, puis clôture dans une transaction qui "
          "met à jour le dossier, l'opération et, si besoin, le portefeuille.")
    doc.figure("seq_dossier", DIA / "sequence_dossier.png",
               "Diagramme de séquence « UC6 Traiter un dossier de fraude »", width=15)
    doc.p(f"La figure {F('seq_operation')} montre une opération : contrôles métier, caractéristiques calculées "
          "depuis MongoDB, signaux du graphe lus dans Neo4j, score, puis écriture atomique de la décision ; "
          "Neo4j est mis à jour ensuite par la synchronisation.")
    doc.h3("3.1.2 Diagramme de classes")
    doc.p(f"Le diagramme de classes (figure {F('classes')}) compte douze classes. Une transaction possède un "
          "contexte (appareil, IP, position) et une évaluation composée de motifs ; un dossier de fraude concerne "
          "une transaction, appartient à un client, peut être assigné à un analyste et contient des notes. Les "
          "classes qui n'existent qu'à l'intérieur d'une autre (appareil, moyen de paiement, contexte, "
          "évaluation, motif, note) deviennent des sous-documents du modèle MongoDB (figure "
          f"{F('modele_mongo')}, détaillée en section 3.2.2). Ces trois grands diagrammes occupent les pages "
          "suivantes, en orientation paysage.")
    doc.new_section(landscape=True)
    doc.figure("seq_operation", DIA / "sequence_operation.png",
               "Diagramme de séquence « UC2 Effectuer une opération »", width=24, max_h=14.5)
    doc.figure("classes", DIA / "diagramme_classes.png", "Diagramme de classes", width=24, max_h=14.5)
    doc.figure("modele_mongo", DIA / "modele_mongodb.png", "Modèle de données MongoDB (en jaune les "
               "sous-documents, en pointillés les références)", width=24, max_h=14.5)
    doc.new_section(landscape=False)

    doc.h2("3.2 Conception de la base de données")
    doc.h3("3.2.1 Outils et architecture")
    doc.p(f"Le tableau {T('outils')} liste les outils utilisés.")
    doc.table("outils", "Outils du projet",
              ["Outil", "Version", "Usage"],
              [["MongoDB", "8.0 (Docker, replica set rs0)", "Base principale"],
               ["mongosh, MongoDB Compass", "–", "Scripts de création et de requêtes, exploration"],
               ["Neo4j Community", "5 (Docker)", "Base orientée graphe"],
               ["Neo4j Browser, cypher-shell", "–", "Requêtes Cypher, visualisation du graphe"],
               ["Docker Compose", "–", "Lancement des deux bases"],
               ["Python, FastAPI, PyMongo, pilote neo4j", "Python 3.13, FastAPI 0.115+", "API, synchronisation, générateur de données"],
               ["scikit-learn", "1.5+", "Modèle Isolation Forest"],
               ["HTML, CSS, JavaScript", "–", "Interface web"],
               ["draw.io", "–", "Diagrammes UML"]],
              [5.2, 4.6, 6.2], bold_first=True)
    doc.p(f"L'architecture (figure {F('architecture')}) est en trois couches : l'interface web appelle "
          "l'API REST ; l'API lit et écrit dans MongoDB et interroge Neo4j pour les signaux du graphe ; un "
          "processus de synchronisation projette les changements de MongoDB dans Neo4j. Les deux bases "
          "tournent dans Docker et n'écoutent que sur la machine locale (127.0.0.1).")
    doc.figure("architecture", DIA / "architecture.png", "Architecture de WalletGuard", width=13)

    doc.h3("3.2.2 Du diagramme de classes aux collections")
    doc.p(f"Le tableau {T('classes_collections')} donne, pour chaque classe, la collection qui la stocke et "
          "le choix entre imbrication et référence. La règle suivie : on imbrique ce qui est lu avec le "
          "document parent, borné en taille et sans existence propre ; on référence ce qui est partagé ou "
          "croît sans limite.")
    doc.table("classes_collections", "Passage des classes UML aux collections MongoDB",
              ["Classe(s)", "Collection", "Choix", "Justification"],
              [["User, Device", "users", "Device imbriqué (10 au plus)",
                "Lu avec le client à chaque opération (nouvel appareil ?) ; nombre borné"],
               ["Wallet, PaymentMethod", "wallets", "PaymentMethod imbriqué",
                "Peu nombreux et propres au portefeuille ; numéro chiffré"],
               ["Merchant", "merchants", "Collection référencée", "Partagé par de nombreuses transactions"],
               ["Transaction, TransactionContext, FraudAssessment, Reason", "transactions",
                "Contexte et évaluation imbriqués ; client, portefeuilles, commerçant référencés",
                "L'évaluation est écrite avec l'opération et lue avec elle ; les entités liées vivent seules"],
               ["FraudCase, CaseNote", "fraud_cases", "Notes imbriquées ; transaction, client, analyste "
                "référencés", "Historique propre au dossier ; un dossier par transaction (index unique)"],
               ["AuditLog", "audit_logs", "Collection référencée",
                "Volume croissant, écriture seule : jamais dans users (document non borné)"],
               ["–", "counters", "Compteurs ($inc atomique)", "Références lisibles TX-… et FC-…"]],
              [3.6, 2.4, 4.6, 5.4])
    doc.p(f"Le modèle obtenu est représenté à la figure {F('modele_mongo')}, à la suite du diagramme de classes "
          "dont il découle.")

    doc.h3("3.2.3 Exemples de documents")
    doc.p("Voici un document réel de chaque collection, tiré des données de test ; les tableaux longs sont "
          "raccourcis (« // … »).")
    ex = json.loads((RES / "exemples_documents.json").read_text(encoding="utf-8"))
    trims = {"users": {"devices": 1}, "transactions": {"reasons": 2}}
    for name in ("users", "wallets", "merchants", "transactions", "fraud_cases", "audit_logs"):
        doc.p(f"Collection `{name}`", bold=True, keep=True, before=4, after=2, align=LEFT)
        doc.code(shell_pretty(ex[name], trims=trims.get(name), depth=3 if name == "transactions" else 1))
    doc.p("Collection `counters`", bold=True, keep=True, before=4, after=2, align=LEFT)
    doc.code(ex["counters"])

    doc.h3("3.2.4 Index et validation")
    doc.p(f"Chaque index répond à une requête identifiée (tableau {T('index')}). Les index composés suivent "
          "la règle ESR : champs d'égalité, puis de tri, puis de plage.")
    usage = {
        ("users", "email"): "Connexion (unique)", ("users", "user_code"): "Q04, Q10 (unique)",
        ("users", "role"): "Q08, Q23", ("users", "devices.device_id"): "Q12 (multiclé)",
        ("wallets", "wallet_number"): "Bénéficiaire d'un transfert (unique)",
        ("wallets", "user_id"): "Un portefeuille par client (unique)",
        ("wallets", "payment_methods.fingerprint"): "Carte partagée",
        ("merchants", "merchant_code"): "Code commerçant (unique)", ("merchants", "location"): "Recherche géographique",
        ("transactions", "reference"): "Référence TX-… (unique)",
        ("transactions", "wallet_id"): "Historique et vélocité du moteur, Q06",
        ("transactions", "status"): "File des analystes, Q14, Q18",
        ("transactions", "context.device_id"): "Enquête par appareil, Q03",
        ("transactions", "context.location"): "Recherche géographique",
        ("fraud_cases", "case_number"): "Q11 (unique)", ("fraud_cases", "transaction_id"): "Un dossier par transaction",
        ("fraud_cases", "status"): "Q13, Q17", ("fraud_cases", "assigned_to"): "Dossiers visibles, Q22",
        ("audit_logs", "user_id"): "Q20, Q23", ("audit_logs", "action"): "Q21"}
    rows = []
    for coll, idx in INDEXES.items():
        for keys, opts in idx:
            spec = "{ " + ", ".join(f"{k}: {json.dumps(v)}" for k, v in keys.items()) + " }"
            rows.append([coll, f"`{spec}`", usage[(coll, next(iter(keys)))]])
    rows.append(["transactions", "`{ user_id: 1, created_at: -1 }`", "Historique d'un client, créé dans Q19"])
    doc.table("index", "Index MongoDB et requêtes qu'ils servent", ["Collection", "Index", "Usage"], rows,
              [2.6, 7.4, 6.0], size=9)
    doc.p("Chaque collection a un validateur $jsonSchema en mode *strict*, qui rejette tout document non "
          "conforme (`validationAction: \"error\"`) : champs obligatoires, types BSON (Decimal128 pour les "
          "montants, int pour le score), valeurs permises (`enum`) et formats (`pattern` des références, "
          "des e-mails et des numéros marocains). Extrait simplifié du validateur des transactions :",
          keep=True)
    doc.code("""db.createCollection("transactions", {
  validator: { $jsonSchema: {
    bsonType: "object",
    required: ["reference", "type", "user_id", "wallet_id", "amount", "currency", "status",
               "context", "fraud", "created_at"],
    properties: {
      reference: { bsonType: "string", pattern: "^TX-\\\\d{8}$" },
      type: { enum: ["TRANSFER", "PAYMENT", "TOPUP", "WITHDRAWAL"] },
      amount: { bsonType: "decimal" },
      status: { enum: ["COMPLETED", "PENDING_REVIEW", "BLOCKED", "REJECTED"] },
      fraud: { bsonType: "object", required: ["score", "decision", "reasons", "engine_version"],
               properties: { score: { bsonType: "int", minimum: 0, maximum: 100 },
                             decision: { enum: ["APPROVE", "REVIEW", "BLOCK"] } } }
      // … context (appareil, IP, point GeoJSON), dates : voir l'annexe C
    } } },
  validationLevel: "strict", validationAction: "error"
});""")

    doc.h3("3.2.5 Modèle Neo4j et répartition des données")
    doc.p(f"Le graphe (figure {F('modele_neo4j')}) contient cinq types de nœuds et cinq types de relations. "
          "Les identifiants des nœuds sont les ObjectId de MongoDB, ce qui relie les deux bases ; des "
          "contraintes d'unicité les indexent, et un index porte sur la date des transferts.")
    doc.figure("modele_neo4j", DIA / "modele_neo4j.png", "Modèle de données Neo4j", width=14)
    doc.p(f"Le tableau {T('repartition')} précise la répartition des données entre les deux bases.")
    doc.table("repartition", "Répartition des données entre MongoDB et Neo4j",
              ["Donnée", "MongoDB", "Neo4j", "Raison"],
              [["Identité du client (nom, e-mail, téléphone, hash)", "Oui", "Non : code, ville, statut, "
                "indicateur « signalé »", "Données personnelles dans une seule base"],
               ["Solde, plafonds", "Oui", "Non", "Les montants qui font foi restent sous ACID"],
               ["Appareils", "Tableau `devices`", "Nœud Device, relation USES",
                "Un appareil relie plusieurs comptes"],
               ["Moyens de paiement", "Chiffrés, empreinte, 4 chiffres", "Nœud PaymentMethod (empreinte)",
                "Une carte partagée relie des portefeuilles"],
               ["Transactions", "Document complet (contexte, évaluation)",
                "Relations TRANSFERRED et PAID (montant, date, statut, score)", "Parcours de chaînes et de cycles"],
               ["Dossiers, journal d'audit", "Oui", "Non", "Aucun parcours de liens"]],
              [3.8, 3.6, 4.4, 4.2])
    doc.p("MongoDB est la source de vérité et Neo4j une projection. Un processus de synchronisation lit les "
          "*change streams* de MongoDB et applique des écritures MERGE idempotentes (requête N08). Il "
          "enregistre son jeton de reprise après chaque événement traité : après un arrêt, il reprend sans "
          "perte ; si le jeton a expiré, il reconstruit le graphe depuis MongoDB.")

    doc.h2("3.3 Sécurité et module d'intelligence artificielle")
    doc.h3("3.3.1 Rôles et droits")
    doc.p(f"Le tableau {T('roles')} croise les rôles et les actions. Le rôle est toujours lu en base, jamais "
          "fourni par le client.")
    o, n = "Oui", "–"
    doc.table("roles", "Matrice des rôles et des actions",
              ["Action", "CLIENT", "ANALYST", "ADMIN"],
              [["Se connecter, consulter son profil", o, o, o],
               ["Consulter son portefeuille et son historique", o, n, n],
               ["Effectuer une opération", o, n, n],
               ["Consulter les dossiers de fraude", n, "Les siens et les libres", "Tous"],
               ["Prendre en charge un dossier", n, o, n],
               ["Annoter, clôturer un dossier", n, "S'il lui est assigné", o],
               ["Consulter le réseau Neo4j d'un dossier", n, o, o],
               ["Consulter le tableau de bord", n, o, o],
               ["Lister, déverrouiller, suspendre des comptes", n, n, o],
               ["Consulter le journal d'audit", n, n, o]],
              [7.6, 2.4, 3.2, 2.8], center_cols=(1, 2, 3))
    doc.h3("3.3.2 Authentification et protection des données")
    doc.bullets([
        "**Mots de passe** : hash bcrypt de coût 12 (salé et lent), jamais renvoyé par l'API.",
        "**Connexion** : jeton JWT HS256 de 30 minutes ; l'utilisateur est relu en base à chaque requête, "
        "donc un compte suspendu perd l'accès immédiatement ; verrouillage après 5 échecs consécutifs ; "
        "un e-mail inconnu est traité en temps constant (hash factice).",
        "**Données bancaires** : numéros de carte et de RIB chiffrés en AES-256-GCM (nonce aléatoire, "
        "préfixe de version `v1:` pour changer de clé) ; une empreinte HMAC-SHA256 reconnaît une même carte "
        "sans la déchiffrer ; seuls les 4 derniers chiffres s'affichent. Les clés viennent de "
        "l'environnement (`.env`), jamais du code.",
        "**Injections** : toutes les entrées passent par des modèles Pydantic stricts (champ inconnu refusé, "
        "types contrôlés) : aucun opérateur `$` ne peut atteindre une requête ; les requêtes Cypher sont "
        "paramétrées ; l'interface applique une politique CSP sans script en ligne.",
        "**Journalisation** : connexions, verrouillages, prises en charge, clôtures, gels et suspensions sont "
        "enregistrés dans `audit_logs` (date, IP, appareil, résultat), dans la même transaction que "
        "l'action quand elle modifie des données."])

    doc.h3("3.3.3 Module d'intelligence artificielle")
    doc.p("**Entrées.** Pour chaque opération, le moteur calcule les caractéristiques du tableau "
          f"{T('entrees_ia')} à partir de l'opération, de l'historique du portefeuille (60 derniers jours, "
          "200 opérations au plus, lus par l'index `{ wallet_id: 1, created_at: -1 }`) et du graphe.")
    doc.table("entrees_ia", "Entrées du moteur de score",
              ["Caractéristique", "Calcul", "Utilisée par"],
              [["Montant relatif", "Montant / médiane des 30 derniers montants du même type", "Règles de montant, modèle"],
               ["Heure locale", "Heure de l'opération (sinus et cosinus pour le modèle)", "NIGHT_HOUR, modèle"],
               ["Vélocité", "Opérations sur 10 minutes et sur 1 heure", "Règles de vélocité, modèle"],
               ["Déplacement", "Distance et vitesse depuis l'opération précédente ; distance au domicile",
                "IMPOSSIBLE_TRAVEL, FAR_FROM_HOME, modèle"],
               ["Appareil", "Appareil connu du client ou non", "NEW_DEVICE, modèle"],
               ["Historique du compte", "Ancienneté, bénéficiaire nouveau, alerte dans l'heure",
                "Règles de compte et de bénéficiaire"],
               ["Signaux du graphe", "Comptes sur l'appareil, émetteurs sur 24 h, distance au fraudeur, cycle",
                "Règles du graphe (N06)"]],
              [3.4, 7.4, 5.2], bold_first=True)
    doc.p("**Traitement.** Trois sources de points s'additionnent (tableau "
          f"{T('regles')}, figure {F('pipeline_ia')}) : des règles métier, quatre signaux du graphe et un "
          "modèle Isolation Forest. Ce modèle non supervisé apprend la forme des opérations normales sur "
          "l'historique antérieur au 10/12/2026 (200 arbres, contamination de 3 %) à partir de huit "
          "caractéristiques ; il n'a besoin d'aucun exemple de fraude étiqueté. Son score d'anomalie, "
          "ramené entre 0 et 1, ajoute jusqu'à 20 points à partir de 0,5.")
    R, G = "Règle", "Graphe"
    doc.table("regles", "Motifs du score hybride",
              ["Motif", "Source", "Condition", "Points"],
              [["HIGH_AMOUNT", R, "Montant au moins 5 fois supérieur aux habitudes", "25"],
               ["UNUSUAL_AMOUNT", R, "Sinon, au moins 3 fois", "12"],
               ["NEW_DEVICE", R, "Appareil jamais utilisé par le client", "15"],
               ["NIGHT_HOUR", R, "Entre 0 h et 6 h, heure locale", "10"],
               ["VELOCITY_BURST", R, "Au moins 4 opérations précédentes en 10 min", "25"],
               ["HIGH_VELOCITY", R, "Sinon, au moins 6 en 1 h", "15"],
               ["IMPOSSIBLE_TRAVEL", R, "Plus de 100 km depuis l'opération précédente, à plus de 500 km/h", "35"],
               ["FAR_FROM_HOME", R, "Sinon, à plus de 300 km du domicile", "8"],
               ["NEW_ACCOUNT_HIGH_AMOUNT", R, "Compte de moins de 7 jours et montant d'au moins 2 000 MAD", "10"],
               ["RECENT_ALERT", R, "Une opération du compte a été signalée il y a moins d'1 h", "30"],
               ["NEW_BENEFICIARY_HIGH_AMOUNT", R, "Transfert vers un bénéficiaire nouveau, montant au moins 3 fois "
                "supérieur", "10"],
               ["SHARED_DEVICE", G, "Au moins 3 comptes sur l'appareil", "25"],
               ["MULE_PATTERN", G, "Bénéficiaire alimenté par au moins 5 comptes en 24 h", "20"],
               ["FRAUD_PROXIMITY", G, "Bénéficiaire à 2 transferts au plus d'un fraudeur confirmé", "20"],
               ["CIRCULAR_FLOW", G, "Le transfert ferme un cycle (7 jours, montants comparables)", "40"],
               ["ANOMALY_MODEL", "Modèle", "Score d'anomalie d'au moins 0,5", "Jusqu'à 20"]],
              [4.6, 1.8, 7.6, 2.0], size=9, center_cols=(1, 3))
    doc.figure("pipeline_ia", DIA / "pipeline_ia.png", "Chaîne de traitement du moteur de score hybride",
               width=12.5)
    doc.p("**Résultat et stockage.** Le score est plafonné à 100. En dessous de 40, l'opération est "
          "approuvée ; de 40 à 69, elle attend un analyste ; à partir de 70, elle est bloquée. Le résultat "
          "est stocké dans le sous-document `fraud` de la transaction : score, décision, motifs (code, "
          "libellé, points, source), points par source, score d'anomalie, versions du moteur et du modèle, "
          "date d'évaluation et étiquette de l'analyste. Chaque décision peut ainsi être expliquée et "
          "auditée.")
    doc.p("**Évaluation.** Sur les 386 opérations des données de test, dont 33 frauduleuses, le moteur en "
          f"signale 23 : 22 fraudes et 1 faux positif (tableau {T('evaluation')}).")
    doc.table("evaluation", "Évaluation du moteur sur les données de test",
              ["Scénario simulé", "Fraudes détectées", "Scénario simulé", "Fraudes détectées"],
              [["Réseau d'appareil partagé", "8 / 8", "Retrait par le compte mule", "1 / 1"],
               ["Boucle de blanchiment", "5 / 6", "Déplacement impossible", "1 / 1"],
               ["Prise de contrôle de compte", "2 / 2", "Fraudeur déjà connu", "2 / 2"],
               ["Vol de téléphone", "3 / 7", "Arnaque vers le compte mule", "0 / 6"],
               ["**Total**", "**22 / 33**", "**Précision / rappel / F1**", "**0,957 / 0,667 / 0,786**"]],
              [4.6, 3.0, 5.0, 3.4], center_cols=(1, 3))
    doc.p("Deux faiblesses ressortent. Les six virements des victimes vers la mule obtiennent de 0 à 35 "
          "points : vue depuis chaque victime, l'opération reste peu suspecte, et le signal MULE_PATTERN "
          "(20 points) n'apparaît qu'à partir du cinquième émetteur. Le retrait de 5 600 MAD par la mule "
          "est en revanche retenu (score 65) puis rejeté par l'analyste. Pour le vol de téléphone, le "
          "voleur utilise l'appareil déjà connu de la victime : la règle NEW_DEVICE ne joue pas, et "
          "3 opérations sur 7 seulement sont détectées.")


# ===================================================================================== chapitre 4
def bloc_requete(q: dict, outil: str) -> None:
    num = q["num"]
    cat = q.get("categorie", "").split(" — ")[0]
    entete = f"**{num} – {TITRES[num]}**" + (f" ({cat})" if cat else "")
    doc.p(f"{entete}. *{q['uc']}.* {q['besoin']}", keep=True, before=8, after=3)
    doc.figure(num, CAP / f"{num}.png", f"Résultat de {num} : {lower_first(TITRES[num])} ({outil})",
               px_per_cm=78)
    doc.p(f"**Explication** : {EXPLICATIONS[num]}")


def chapitre4() -> None:
    doc.h1("Chapitre 4 – Réalisation")
    doc.h2("4.1 Installation, création des bases et données de test")
    doc.h3("4.1.1 Installation et lancement")
    doc.p("Le projet se lance avec Docker et Python (annexe B). `docker compose up -d` démarre MongoDB 8.0 "
          "en replica set `rs0`, nécessaire aux transactions et aux *change streams*, et Neo4j 5 ; les ports "
          f"ne sont ouverts que sur 127.0.0.1 (figure {F('I01')}).", keep=True)
    doc.code("docker compose up -d\n"
             "docker exec wallet-mongo mongosh \"mongodb://localhost:27017/?directConnection=true\" "
             "/scripts/donnees_test.js\n"
             "docker exec wallet-neo4j cypher-shell -u neo4j -p fraudgraph2026 -f /scripts/donnees_test.cypher\n"
             ".venv\\Scripts\\python -m uvicorn app.main:app --port 8000      # http://localhost:8000")
    doc.figure("I01", CAP / "I01.png", "Conteneurs MongoDB et Neo4j démarrés (docker compose ps)", px_per_cm=78)
    doc.p(f"Les scripts de données recréent les deux bases à l'identique (figures {F('I02')} et "
          f"{F('I03')}). MongoDB Compass (`mongodb://localhost:27017/?directConnection=true`) et Neo4j "
          "Browser (http://localhost:7474) servent à les explorer.")
    doc.figure("I02", CAP / "I02.png", "Replica set, collections, validation et index dans mongosh",
               px_per_cm=78)
    doc.figure("I03", CAP / "I03.png", "Nœuds, relations, contraintes et index dans Neo4j (cypher-shell)",
               px_per_cm=78)

    doc.h3("4.1.2 Collections, validation et index")
    doc.p("Le script `donnees_test.js` supprime la base, crée les six collections avec leur validateur "
          f"(section 3.2.4), crée les 20 index prévus en conception (tableau {T('index')}), puis insère "
          "les données avec `insertMany`. Le script `donnees_test.cypher` vide le graphe, crée cinq "
          "contraintes d'unicité et l'index des transferts, puis crée nœuds et relations par lots "
          "(`UNWIND`). Extrait :", keep=True)
    doc.code("""db.transactions.createIndex({"reference": 1}, {"unique": true});
db.transactions.createIndex({"wallet_id": 1, "created_at": -1});
db.transactions.createIndex({"status": 1, "fraud.score": -1});
// donnees_test.cypher
CREATE CONSTRAINT device_id IF NOT EXISTS FOR (d:Device) REQUIRE d.device_id IS UNIQUE;
CREATE INDEX transfer_at IF NOT EXISTS FOR ()-[t:TRANSFERRED]-() ON (t.at);""")
    doc.h3("4.1.3 Données de test")
    doc.p("Les données viennent d'un générateur Python déterministe (graine fixe) qui simule l'activité du "
          "1er novembre au 19 décembre 2026 dans dix villes marocaines et y injecte les scénarios de fraude "
          "de la section 1.1. Chaque opération est notée par le vrai moteur de score. Le tableau "
          f"{T('volumes')} donne les volumes ; chaque collection principale compte au moins 20 documents.")
    doc.table("volumes", "Volumes des données de test",
              ["MongoDB : collection", "Documents", "Index", "Neo4j", "Nombre"],
              [["users (27 clients, 3 analystes, 2 admins)", "32", "5", "Nœuds User / Wallet", "27 / 27"],
               ["wallets", "27", "4", "Nœuds Device", "31"],
               ["merchants", "20", "3", "Nœuds PaymentMethod / Merchant", "40 / 20"],
               ["transactions", "386", "6", "Relations PAID / TRANSFERRED", "190 / 84"],
               ["fraud_cases", "23", "5", "Relations FUNDED_BY / USES", "41 / 34"],
               ["audit_logs", "151", "3", "Relations OWNS", "27"],
               ["counters", "2", "1", "Contraintes / index", "5 / 1"]],
              [5.2, 2.0, 1.4, 5.0, 2.4], center_cols=(1, 2, 4))

    mq, cq = mongo_queries(), cypher_queries()
    doc.h2("4.2 Requêtes métier MongoDB")
    doc.p("Le script `requetes_metier.js` contient 23 requêtes, exécutées dans l'ordre et sans erreur sur "
          "une base créée par `donnees_test.js` ; il peut être relancé sans erreur. Le tableau "
          f"{T('couverture')} montre la couverture des catégories exigées. Pour chaque requête : le besoin "
          "et son cas d'utilisation, la capture du résultat sur les données de test, puis les opérateurs "
          "et l'index utilisés (plans vérifiés avec `explain()`). Le code complet de chaque requête figure "
          "en annexe E, dans l'ordre et sous le même numéro.")
    doc.table("couverture", "Couverture des catégories de requêtes exigées",
              ["Catégorie", "Minimum (binôme)", "Réalisé", "Requêtes"],
              [["CRUD", "4", "4", "Q01 à Q04"], ["Recherche", "4", "4", "Q05 à Q08"],
               ["Documents imbriqués et tableaux", "2", "4", "Q09 à Q12"], ["Relations", "2", "2", "Q13, Q14"],
               ["Agrégation (tableau de bord)", "3", "4", "Q15 à Q18"], ["Performance", "1", "1", "Q19"],
               ["Sécurité", "1", "4", "Q20 à Q23"], ["**Total MongoDB**", "**20**", "**23**", ""],
               ["**Cypher (Neo4j)**", "**5**", "**9**", "N01 à N09"]],
              [6.0, 3.2, 2.4, 4.4], center_cols=(1, 2, 3))
    groupes = [("4.2.1 CRUD", QNUMS[0:4]), ("4.2.2 Recherche", QNUMS[4:8]),
               ("4.2.3 Documents imbriqués et tableaux", QNUMS[8:12]), ("4.2.4 Relations", QNUMS[12:14]),
               ("4.2.5 Agrégation", QNUMS[14:18]), ("4.2.6 Performance", QNUMS[18:19]),
               ("4.2.7 Sécurité", QNUMS[19:23])]
    by = {q["num"]: q for q in mq}
    for titre, nums in groupes:
        doc.h3(titre)
        for num in nums:
            bloc_requete(by[num], "mongosh")

    doc.h2("4.3 Requêtes Cypher (Neo4j)")
    doc.p("Le script `requetes_metier.cypher` contient 9 requêtes, exécutées avec cypher-shell sur le graphe "
          "créé par `donnees_test.cypher` ; leur code complet figure en annexe F. N06 et N08 sont celles "
          "qu'utilise l'application (signaux du score et synchronisation) ; les autres servent l'enquête (UC8).")
    for q in cq:
        for cut in (" Mêmes définitions", " Dans Neo4j Browser", " MERGE rend"):
            q["besoin"] = q["besoin"].split(cut)[0]
        q["besoin"] = q["besoin"][0].upper() + q["besoin"][1:]
        bloc_requete(q, "cypher-shell")


# ===================================================================================== conclusion
def conclusion() -> None:
    doc.h1("Conclusion générale")
    doc.p("WalletGuard répond au sujet : les comptes, paiements et transferts sont gérés de bout en bout, "
          "chaque opération est analysée en temps réel (montant, heure, appareil, lieu et liens), les cas "
          "douteux sont vérifiés par des analystes et les données bancaires sont chiffrées. MongoDB porte "
          "les données de l'application avec des garanties fortes (validation, index, transactions ACID) ; "
          "Neo4j révèle les réseaux que les documents ne montrent pas. Le moteur hybride détecte 22 des 33 "
          "fraudes simulées avec un seul faux positif, et explique chacune de ses décisions.")
    doc.p("**Difficultés rencontrées**", keep=True, after=2)
    doc.bullets([
        "**Transactions et replica set** : les transactions multi-documents et les *change streams* "
        "exigent un replica set, même à un seul nœud ; il est initialisé automatiquement au démarrage du "
        "conteneur.",
        "**Cohérence entre les deux bases** : Neo4j est alimenté après coup ; il a fallu des écritures "
        "idempotentes (MERGE), un point de reprise conservé et un mode dégradé quand Neo4j ne répond pas.",
        "**Montants exacts** : Decimal128 de bout en bout (MongoDB, API, scripts) pour éviter les erreurs "
        "d'arrondi des nombres flottants.",
        "**Données de test crédibles** : un générateur déterministe rend les scénarios, les scores et les "
        "captures reproductibles à l'identique sur chaque poste.",
        "**IA et explicabilité** : un modèle seul est opaque ; le combiner à des règles et à des signaux du "
        "graphe, en points motivés, garde chaque décision lisible."])
    doc.p("**Perspectives**", keep=True, before=4, after=2)
    doc.bullets([
        "mieux détecter l'arnaque vers un compte mule, par exemple en tenant compte des fonds reçus de "
        "plusieurs émetteurs avant le cinquième ;",
        "réentraîner la détection avec les étiquettes posées par les analystes (`fraud.label`), en passant "
        "à un apprentissage supervisé ;",
        "demander une double authentification lors d'une connexion depuis un nouvel appareil, et indexer "
        "`context.ip` pour les enquêtes (Q07) ;",
        "passer à un replica set de trois nœuds, puis au partitionnement (sharding) par portefeuille si le "
        "volume l'exige."])


# ===================================================================================== annexes
def annexes() -> None:
    doc.h1("Annexes")
    doc.h2("Annexe A – Dépôt du code et arborescence")
    doc.p(f"Dépôt GitHub (privé, accès sur invitation) : {DEPOT}")
    doc.code("""WalletGuard/
├── docker-compose.yml        MongoDB 8.0 (replica set rs0) et Neo4j 5
├── requirements.txt          dépendances Python
├── .env.example              configuration (clés de développement)
├── app/                      API FastAPI
│   ├── routers/              auth, wallet, cases, admin
│   ├── services/             opérations, dossiers, tableau de bord
│   ├── fraud/                moteur de score : règles, modèle, signaux du graphe
│   ├── security/             JWT, RBAC, bcrypt, AES-256-GCM, HMAC
│   └── sync/                 synchronisation MongoDB -> Neo4j (change streams)
├── static/                   interface web (HTML, CSS, JavaScript)
├── generator/                générateur des données de test, validateurs et index
├── mongo/                    donnees_test.js, requetes_metier.js
├── neo4j/                    donnees_test.cypher, requetes_metier.cypher
└── rapport/                  rapport, diagrammes, captures et leurs scripts""")
    doc.h2("Annexe B – Lancement du projet")
    doc.code("""Copy-Item .env.example .env
docker compose up -d
python -m venv .venv
.venv\\Scripts\\python -m pip install -r requirements.txt
docker exec wallet-mongo mongosh "mongodb://localhost:27017/?directConnection=true" /scripts/donnees_test.js
docker exec wallet-neo4j cypher-shell -u neo4j -p fraudgraph2026 -f /scripts/donnees_test.cypher
.venv\\Scripts\\python -m uvicorn app.main:app --port 8000
# Requêtes métier
docker exec wallet-mongo mongosh "mongodb://localhost:27017/?directConnection=true" /scripts/requetes_metier.js
docker exec wallet-neo4j cypher-shell -u neo4j -p fraudgraph2026 -f /scripts/requetes_metier.cypher""")
    doc.p("Interface : http://localhost:8000 ; documentation de l'API : http://localhost:8000/docs ; "
          "Neo4j Browser : http://localhost:7474.")

    doc.h2("Annexe C – Création des collections, validateurs et index")
    doc.p("Définitions de `mongo/donnees_test.js`, présentées en JSON compact (le script les écrit indentées).")
    parts = []
    for coll, schema in VALIDATORS.items():
        parts.append(f'db.createCollection("{coll}", {{\n  validator: {{ $jsonSchema: '
                     f'{json.dumps(schema, ensure_ascii=False)} }},\n'
                     '  validationLevel: "strict", validationAction: "error"\n});')
    for coll, idx in INDEXES.items():
        for keys, opts in idx:
            o = f", {json.dumps(opts)}" if opts else ""
            parts.append(f"db.{coll}.createIndex({json.dumps(keys)}{o});")
    doc.code(wrap_code("\n".join(parts)))
    cy = (ROOT / "neo4j" / "donnees_test.cypher").read_text(encoding="utf-8").splitlines()
    doc.p("Contraintes et index de `neo4j/donnees_test.cypher` :", keep=True)
    doc.code(wrap_code("\n".join(l for l in cy if l.startswith(("CREATE CONSTRAINT", "CREATE INDEX")))))

    doc.h2("Annexe D – Extrait du script d'insertion")
    doc.p("Premier document de chaque `insertMany` de `mongo/donnees_test.js` (1 344 lignes au total) et "
          "premier lot de `neo4j/donnees_test.cypher`.")
    js = (ROOT / "mongo" / "donnees_test.js").read_text(encoding="utf-8").splitlines()
    out = []
    for i, line in enumerate(js):
        if line.startswith("db.") and ".insertMany([" in line:
            first = js[i + 1].strip().rstrip(",")
            out += [line, "  " + first + ",", "  // …", "]);"]
    doc.code(wrap_code("\n".join(out)))
    lot = next(l for l in cy if l.startswith("UNWIND"))
    first_row = lot[:lot.index("}, {") + 1] + ", …] AS row"
    doc.code(wrap_code(first_row + "\n" + cy[cy.index(lot) + 1]))

    doc.h2("Annexe E – Script complet des requêtes MongoDB")
    doc.p("`mongo/requetes_metier.js`, tel qu'exécuté pour les captures du chapitre 4.")
    doc.code(wrap_code((ROOT / "mongo" / "requetes_metier.js").read_text(encoding="utf-8")), size=8)
    doc.h2("Annexe F – Script complet des requêtes Cypher")
    doc.p("`neo4j/requetes_metier.cypher`.")
    doc.code(wrap_code((ROOT / "neo4j" / "requetes_metier.cypher").read_text(encoding="utf-8")), size=8)


def bibliographie() -> None:
    doc.h1("Bibliographie et webographie")
    refs = [
        "F. T. Liu, K. M. Ting, Z.-H. Zhou, « Isolation Forest », *8th IEEE International Conference on "
        "Data Mining (ICDM)*, 2008, p. 413-422.",
        "M. Jones, J. Bradley, N. Sakimura, *RFC 7519 – JSON Web Token (JWT)*, IETF, 2015.",
        "H. Krawczyk, M. Bellare, R. Canetti, *RFC 2104 – HMAC: Keyed-Hashing for Message "
        "Authentication*, IETF, 1997.",
        "M. Dworkin, *NIST SP 800-38D – Recommendation for Block Cipher Modes of Operation: Galois/Counter "
        "Mode (GCM) and GMAC*, NIST, 2007.",
        "MongoDB, *MongoDB Manual* (validation de schéma, index, agrégation, transactions, change streams) : "
        "https://www.mongodb.com/docs/manual/",
        "Neo4j, *Cypher Manual* (Neo4j 5) : https://neo4j.com/docs/cypher-manual/current/",
        "FastAPI, documentation officielle : https://fastapi.tiangolo.com/",
        "scikit-learn, *IsolationForest* : https://scikit-learn.org/stable/modules/generated/"
        "sklearn.ensemble.IsolationForest.html",
        "OWASP, *Password Storage Cheat Sheet* : https://cheatsheetseries.owasp.org/cheatsheets/"
        "Password_Storage_Cheat_Sheet.html"]
    doc.numbered(refs)


# ===================================================================================== assemblage
def main() -> None:
    doc.header_footer("WalletGuard – Détection de fraude dans un portefeuille mobile")
    doc.page_numbers(doc.d.sections[0], "lowerRoman", 1)
    page_de_garde()
    preliminaires()
    introduction()
    chapitre1()
    chapitre2()
    chapitre3()
    chapitre4()
    conclusion()
    annexes()
    bibliographie()
    doc.save(OUT)
    print(OUT)


if __name__ == "__main__":
    main()
