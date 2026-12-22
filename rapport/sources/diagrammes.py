"""Diagrammes du rapport : fichiers draw.io (.drawio, modifiables dans draw.io) exportés en PNG.

Lancement :  .venv\\Scripts\\python rapport\\sources\\diagrammes.py [nom ...]
Chaque diagramme reprend les noms réels du code (collections, routes, règles, statuts).
"""
import html
import subprocess
import sys
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "diagrammes"
DRAWIO = Path(r"C:\Users\Admin\AppData\Local\Programs\draw.io\draw.io.exe")

PAL = {  # (remplissage, contour) : palette standard de draw.io
    "blue": ("#dae8fc", "#6c8ebf"), "green": ("#d5e8d4", "#82b366"), "orange": ("#ffe6cc", "#d79b00"),
    "purple": ("#e1d5e7", "#9673a6"), "gray": ("#f5f5f5", "#666666"), "red": ("#f8cecc", "#b85450"),
    "yellow": ("#fff2cc", "#d6b656"), "white": ("#ffffff", "#333333"), "pink": ("#fce4ec", "#c2185b"),
}
BASE = "html=1;whiteSpace=wrap;fontFamily=Helvetica;fontSize=14;"
EBASE = "html=1;fontFamily=Helvetica;fontSize=13;"


def esc(s: str) -> str:
    return html.escape(s, quote=True)


class Diagram:
    def __init__(self, name: str):
        self.name, self.cells, self.n = name, [], 1

    def _id(self) -> str:
        self.n += 1
        return f"c{self.n}"

    def vertex(self, label, x, y, w, h, style) -> str:
        i = self._id()
        self.cells.append(f'<mxCell id="{i}" value="{esc(label)}" style="{BASE}{style}" vertex="1" parent="1">'
                          f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        return i

    def box(self, label, x, y, w, h, color="blue", style="") -> str:
        f, s = PAL[color]
        return self.vertex(label, x, y, w, h, f"rounded=1;arcSize=6;fillColor={f};strokeColor={s};{style}")

    def text(self, label, x, y, w, h, style="") -> str:
        return self.vertex(label, x, y, w, h, f"text;strokeColor=none;fillColor=none;{style}")

    def edge(self, src, tgt, label="", style="", points=(), src_label=None, tgt_label=None, ends=(-0.45, 0.45),
             off=((0, 15), (0, 15)), lpos=None) -> str:
        i = self._id()
        pts = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in points)
        arr = f'<Array as="points">{pts}</Array>' if points else ""
        self.cells.append(
            f'<mxCell id="{i}" value="{esc(label)}" style="{EBASE}rounded=0;labelBackgroundColor=#ffffff;'
            f'endArrow=block;endFill=1;{style}" edge="1" parent="1" source="{src}" target="{tgt}">'
            f'<mxGeometry {f'x="{lpos}" ' if lpos is not None else ''}relative="1" as="geometry">{arr}</mxGeometry></mxCell>')
        for pos, lab, (dx, dy) in ((ends[0], src_label, off[0]), (ends[1], tgt_label, off[1])):
            if lab:
                self.cells.append(
                    f'<mxCell id="{self._id()}" value="{esc(lab)}" style="edgeLabel;html=1;fontSize=13;align=center;verticalAlign=middle;'
                    f'fontFamily=Helvetica;labelBackgroundColor=#ffffff;" vertex="1" connectable="0" parent="{i}">'
                    f'<mxGeometry x="{pos}" relative="1" as="geometry"><mxPoint x="{dx}" y="{dy}" as="offset"/></mxGeometry></mxCell>')
        return i

    def line(self, x1, y1, x2, y2, label="", style="", points=()) -> None:
        pts = "".join(f'<mxPoint x="{x}" y="{y}"/>' for x, y in points)
        arr = f'<Array as="points">{pts}</Array>' if points else ""
        self.cells.append(
            f'<mxCell id="{self._id()}" value="{esc(label)}" style="{EBASE}labelBackgroundColor=#ffffff;'
            f'{style}" edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
            f'<mxPoint x="{x1}" y="{y1}" as="sourcePoint"/><mxPoint x="{x2}" y="{y2}" as="targetPoint"/>{arr}'
            f'</mxGeometry></mxCell>')

    # --- éléments UML
    def actor(self, label, x, y) -> str:
        return self.vertex(label, x, y, 34, 64, "shape=umlActor;verticalLabelPosition=bottom;verticalAlign=top;"
                                                "outlineConnect=0;fillColor=#ffffff;strokeColor=#333333;fontStyle=1;")

    def usecase(self, label, x, y, w=240, h=56, color="blue") -> str:
        f, s = PAL[color]
        return self.vertex(label, x, y, w, h, f"ellipse;fillColor={f};strokeColor={s};fontSize=13;")

    def boundary(self, label, x, y, w, h) -> str:
        return self.vertex(label, x, y, w, h, "rounded=0;fillColor=#fbfbfb;strokeColor=#888888;verticalAlign=top;"
                                              "fontStyle=1;fontSize=15;spacingTop=6;")

    def assoc(self, a, b, points=(), side="left"):
        tip = "entryX=0;entryY=0.5;" if side == "left" else "entryX=1;entryY=0.5;"
        return self.edge(a, b, style="endArrow=none;edgeStyle=none;" + tip, points=points)

    def dep(self, a, b, kind):
        return self.edge(a, b, f"«{kind}»", "endArrow=open;endFill=0;endSize=10;dashed=1;edgeStyle=none;fontSize=12;")

    def klass(self, name, attrs, x, y, w=200, color="white") -> str:
        f, s = PAL[color]
        body = "<br>".join(esc(a) for a in attrs)
        label = (f"<div style='text-align:center;font-size:14px'><b>{esc(name)}</b></div>"
                 f"<hr style='margin:3px 0'>{body}")
        h = 40 + 16 * len(attrs)
        i = self._id()
        st = (f"{BASE}rounded=0;align=left;verticalAlign=top;spacingLeft=8;spacingTop=2;fontSize=13;"
              f"fillColor={f};strokeColor={s};")
        self.cells.append(f'<mxCell id="{i}" value="{esc(label)}" style="{st}" vertex="1" parent="1">'
                          f'<mxGeometry x="{x}" y="{y}" width="{w}" height="{h}" as="geometry"/></mxCell>')
        return i

    def save(self) -> Path:
        xml = (f'<mxfile host="drawio"><diagram name="{esc(self.name)}" id="{self.name}">'
               '<mxGraphModel grid="0" page="0" math="0" shadow="0"><root><mxCell id="0"/>'
               '<mxCell id="1" parent="0"/>' + "".join(self.cells) + "</root></mxGraphModel></diagram></mxfile>")
        path = OUT / f"{self.name}.drawio"
        path.write_text(xml, encoding="utf-8")
        png = path.with_suffix(".png")
        subprocess.run([str(DRAWIO), "-x", "-f", "png", "-s", "2", "-b", "16", "-o", str(png), str(path)],
                       check=True, capture_output=True)
        return png


# ---------------------------------------------------------------------------------------------
# Diagrammes de séquence : petit langage décrivant les messages, cadres alt/opt et retours.
# ---------------------------------------------------------------------------------------------
def sequence(name, parts, steps, gap=170):
    d = Diagram(name)
    xs = {p[0]: 20 + gap / 2 + i * gap for i, p in enumerate(parts)}
    y, stack, frames = 86, [], []
    for st in steps:
        kind = st[0]
        if kind in ("msg", "ret"):
            _, a, b, label = st
            arrow_y = y + 17 * (label.count("<br>") + 1) + 2
            style = ("verticalAlign=bottom;endArrow=block;endFill=1;" if kind == "msg"
                     else "verticalAlign=bottom;dashed=1;endArrow=open;endFill=0;")
            d.line(xs[a], arrow_y, xs[b], arrow_y, label, style)
            y = arrow_y + 12
        elif kind == "self":
            _, a, label = st
            x, n = xs[a], label.count("<br>") + 1
            d.line(x, y + 6, x, y + 26, "", "endArrow=block;endFill=1;", points=[(x + 30, y + 6), (x + 30, y + 26)])
            d.text(label, x + 36, y, 250, 17 * n + 8, "align=left;verticalAlign=top;fontSize=13;labelBackgroundColor=#ffffff;")
            y += max(38, 17 * n + 16)
        elif kind in ("alt", "opt"):
            _, guard, a, b = st
            stack.append({"kind": kind, "y0": y, "a": a, "b": b, "seps": [(y, guard)]})
            y += 32
        elif kind == "else":
            stack[-1]["seps"].append((y, st[1]))
            y += 28
        elif kind == "end":
            f = stack.pop()
            f["y1"], f["depth"] = y + 4, len(stack)
            frames.append(f)
            y += 16
    height = y + 24
    head = []
    for i, (key, label, kind, color) in enumerate(parts):
        f, s = PAL[color]
        w = gap - 34
        if kind == "actor":
            head.append(f'<mxCell id="ll{i}" value="{esc(label)}" style="{BASE}shape=umlActor;verticalLabelPosition=bottom;'
                        f'verticalAlign=top;outlineConnect=0;fillColor=#ffffff;strokeColor=#333333;fontStyle=1;fontSize=13;" '
                        f'vertex="1" parent="1"><mxGeometry x="{xs[key] - 15}" y="6" width="30" height="46" as="geometry"/>'
                        f'</mxCell>')
            head.append(f'<mxCell id="lx{i}" value="" style="endArrow=none;dashed=1;html=1;strokeColor=#333333;" edge="1" '
                        f'parent="1"><mxGeometry relative="1" as="geometry"><mxPoint x="{xs[key]}" y="76" as="sourcePoint"/>'
                        f'<mxPoint x="{xs[key]}" y="{height + 10}" as="targetPoint"/></mxGeometry></mxCell>')
            continue
        extra = ""
        head.append(f'<mxCell id="ll{i}" value="{esc(label)}" style="{BASE}fontSize=13;fontStyle=1;shape=umlLifeline;'
                    f'perimeter=lifelinePerimeter;container=1;collapsible=0;recursiveResize=0;size=56;'
                    f'fillColor={f};strokeColor={s};{extra}" vertex="1" parent="1">'
                    f'<mxGeometry x="{xs[key] - w / 2}" y="10" width="{w}" height="{height}" as="geometry"/></mxCell>')
    fcells = []
    for k, f in enumerate(frames):
        inset = 6 + f["depth"] * 8
        x = xs[f["a"]] - gap / 2 + inset
        w = xs[f["b"]] - xs[f["a"]] + gap - 2 * inset
        fcells.append(f'<mxCell id="fr{k}" value="{f["kind"]}" style="{BASE}shape=umlFrame;width=44;height=22;'
                      f'fillColor=none;strokeColor=#555555;fontStyle=1;fontSize=12;" vertex="1" parent="1">'
                      f'<mxGeometry x="{x}" y="{f["y0"]}" width="{w}" height="{f["y1"] - f["y0"]}" as="geometry"/>'
                      f'</mxCell>')
        for j, (sy, guard) in enumerate(f["seps"]):
            gx, gy = (x + 52, sy + 2) if j == 0 else (x + 8, sy + 4)
            if j:
                fcells.append(f'<mxCell id="fs{k}_{j}" value="" style="endArrow=none;dashed=1;html=1;strokeColor=#555555;"'
                              f' edge="1" parent="1"><mxGeometry relative="1" as="geometry">'
                              f'<mxPoint x="{x}" y="{sy}" as="sourcePoint"/><mxPoint x="{x + w}" y="{sy}" as="targetPoint"/>'
                              f'</mxGeometry></mxCell>')
            fcells.append(f'<mxCell id="fg{k}_{j}" value="{esc("[" + guard + "]")}" style="text;html=1;fontFamily=Helvetica;'
                          f'fontSize=12;fontStyle=2;align=left;verticalAlign=top;strokeColor=none;fillColor=none;" '
                          f'vertex="1" parent="1"><mxGeometry x="{gx}" y="{gy}" width="320" height="20" as="geometry"/>'
                          f'</mxCell>')
    d.cells = head + fcells + d.cells
    return d


# ---------------------------------------------------------------------------------------------
def architecture():
    d = Diagram("architecture")
    browser = d.box("<b>Navigateur web</b><br>interface HTML · CSS · JavaScript (client, analyste, administrateur)",
                    270, 10, 360, 66, "gray")
    d.vertex("Application FastAPI (Python)", 40, 118, 820, 352,
             "rounded=0;fillColor=#ffffff;strokeColor=#333333;verticalAlign=top;align=left;spacingLeft=10;"
             "spacingTop=4;fontStyle=1;fontSize=14;")
    rest = d.box("<b>API REST</b> : /api/auth · /api/wallet · /api/cases · /api/admin · /api/dashboard",
                 60, 152, 780, 48, "white")
    d.box("<b>Sécurité</b><br>JWT HS256 (30 min) · contrôle des rôles<br>bcrypt (coût 12) · verrouillage<br>"
          "AES-256-GCM + empreinte HMAC", 60, 216, 250, 124, "red")
    services = d.box("<b>Services métier</b><br>opérations (transaction ACID)<br>dossiers de fraude<br>"
                     "tableau de bord · administration", 325, 216, 250, 124, "blue")
    engine = d.box("<b>Moteur de score hybride</b><br>règles métier explicables<br>Isolation Forest (scikit-learn)"
                   "<br>signaux du graphe", 590, 216, 250, 124, "orange")
    audit = d.box("<b>Journal d'audit</b><br>connexions, opérations, décisions", 60, 356, 250, 96, "purple")
    sync = d.box("<b>Projecteur MongoDB → Neo4j</b><br>change streams → MERGE Cypher", 590, 356, 250, 96, "green")
    d.vertex("Docker Compose (ports liés à 127.0.0.1)", 40, 538, 820, 272,
             "rounded=0;dashed=1;fillColor=none;strokeColor=#666666;verticalAlign=bottom;align=left;spacingLeft=10;"
             "spacingBottom=6;fontStyle=1;fontSize=13;")
    mongo = d.vertex("<b>MongoDB 8.0</b> · base principale<br>replica set rs0<br><br>users · wallets · merchants<br>"
                     "transactions · fraud_cases · audit_logs<br>$jsonSchema · index · Decimal128 · 2dsphere",
                     90, 574, 330, 192, "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=12;"
                                        "fillColor=#d5e8d4;strokeColor=#82b366;fontSize=13;")
    neo = d.vertex("<b>Neo4j 5</b> · base graphe<br><br>User, Wallet, Device,<br>Merchant, PaymentMethod<br>"
                   "OWNS · USES · FUNDED_BY<br>TRANSFERRED · PAID",
                   500, 574, 330, 192, "shape=cylinder3;boundedLbl=1;backgroundOutline=1;size=12;"
                                       "fillColor=#e1d5e7;strokeColor=#9673a6;fontSize=13;")
    d.edge(browser, rest, "HTTP + JSON, jeton JWT", "endArrow=block;startArrow=block;startFill=1;")
    d.edge(services, mongo, "PyMongo : CRUD, agrégations, transactions",
           "edgeStyle=orthogonalEdgeStyle;exitX=0.5;exitY=1;entryX=0.636;entryY=0;", points=[(450, 495), (300, 495)], lpos=-0.6)
    d.edge(audit, mongo, "", "edgeStyle=orthogonalEdgeStyle;exitX=0.5;exitY=1;entryX=0.288;entryY=0;")
    d.edge(mongo, sync, "change streams", "edgeStyle=orthogonalEdgeStyle;exitX=0.94;exitY=0;entryX=0.24;entryY=1;",
           points=[(400, 512), (650, 512)])
    d.edge(sync, neo, "Bolt (écriture)", "edgeStyle=orthogonalEdgeStyle;exitX=0.76;exitY=1;entryX=0.848;entryY=0;")
    d.edge(engine, neo, "Bolt (lecture)", "edgeStyle=orthogonalEdgeStyle;exitX=1;exitY=0.5;entryX=1;entryY=0.5;",
           points=[(885, 278), (885, 670)])
    return d


def uc_global():
    d = Diagram("cas_utilisation_global")
    d.boundary("Système WalletGuard", 175, -30, 580, 810)
    cli, ana, adm = d.actor("Client", 70, 120), d.actor("Analyste fraude", 70, 440), d.actor("Administrateur", 810, 540)
    uc = {}
    for key, label, x, y in [
        ("uc1", "UC1 S'inscrire", 195, 30), ("uc2", "UC2 Effectuer une opération", 195, 100),
        ("uc3", "UC3 Consulter son portefeuille et son historique", 195, 170), ("uc4", "UC4 Gérer ses appareils", 195, 240),
        ("risk", "Évaluer le risque de l'opération", 495, 100),
        ("uc5", "UC5 Consulter les alertes", 195, 330), ("uc6", "UC6 Traiter un dossier de fraude", 195, 395),
        ("uc7", "UC7 Enquêter sur un appareil ou une adresse IP", 195, 520), ("uc8", "UC8 Analyser les réseaux de fraude", 195, 590),
        ("uc10", "UC10 Consulter le tableau de bord", 495, 455), ("uc9", "UC9 Gérer les comptes", 495, 560),
        ("uc11", "UC11 Auditer les accès", 495, 630),
    ]:
        uc[key] = d.usecase(label, x, y, color="yellow" if key == "risk" else "blue")
    for k in ("uc1", "uc2", "uc3", "uc4"):
        d.assoc(cli, uc[k])
    for k in ("uc5", "uc6", "uc7", "uc8", "uc10"):
        d.assoc(ana, uc[k])
    for k in ("uc10", "uc9", "uc11"):
        d.assoc(adm, uc[k], side="right")
    d.assoc(adm, uc["uc5"], points=[(765, 330)], side="right")
    d.dep(uc["uc2"], uc["risk"], "include")
    d.box("Tous les cas d'utilisation, sauf UC1, incluent « S'authentifier » (détaillé dans les modules et "
          "le diagramme de séquence d'authentification).", 495, 700, 240, 72, "gray", "fontSize=12;align=left;spacingLeft=6;")
    return d


def uc_client():
    d = Diagram("cas_utilisation_client")
    d.boundary("Module Client", 165, -20, 640, 490)
    cli = d.actor("Client", 60, 200)
    uc1 = d.usecase("UC1 S'inscrire", 190, 40)
    uc2 = d.usecase("UC2 Effectuer une opération<br>(transfert, paiement, recharge, retrait)", 190, 150, h=64)
    uc3 = d.usecase("UC3 Consulter son portefeuille et son historique", 190, 270)
    uc4 = d.usecase("UC4 Gérer ses appareils", 190, 380)
    risk = d.usecase("Évaluer le risque (score hybride)", 540, 40, color="yellow")
    case = d.usecase("Ouvrir un dossier de fraude", 540, 150, color="yellow")
    auth = d.usecase("S'authentifier", 540, 300, color="green")
    for u in (uc1, uc2, uc3, uc4):
        d.assoc(cli, u)
    d.dep(uc2, risk, "include")
    d.edge(case, uc2, "«extend»<br>[score ≥ 40]", "endArrow=open;endFill=0;endSize=10;dashed=1;edgeStyle=none;fontSize=12;")
    for u in (uc2, uc3, uc4):
        d.dep(u, auth, "include")
    return d


def uc_analyste():
    d = Diagram("cas_utilisation_analyste")
    d.boundary("Module Analyste fraude", 165, -30, 650, 600)
    ana = d.actor("Analyste fraude", 60, 240)
    uc5 = d.usecase("UC5 Consulter les alertes", 190, 30)
    uc6 = d.usecase("UC6 Traiter un dossier de fraude", 190, 190)
    uc7 = d.usecase("UC7 Enquêter sur un appareil ou une adresse IP", 190, 350)
    uc8 = d.usecase("UC8 Analyser les réseaux de fraude", 190, 420)
    uc10 = d.usecase("UC10 Consulter le tableau de bord", 190, 490)
    take = d.usecase("Prendre en charge le dossier", 550, 60, color="green")
    note = d.usecase("Ajouter une note d'enquête", 550, 150, color="green")
    close = d.usecase("Clôturer : fraude confirmée ou faux positif", 550, 240, color="green")
    freeze = d.usecase("Geler le portefeuille et suspendre le compte", 550, 360, color="yellow")
    for u in (uc5, uc6, uc7, uc8, uc10):
        d.assoc(ana, u)
    d.dep(uc6, take, "include")
    d.dep(uc6, close, "include")
    d.edge(note, uc6, "«extend»", "endArrow=open;endFill=0;endSize=10;dashed=1;edgeStyle=none;fontSize=12;")
    d.edge(freeze, close, "«extend»<br>[fraude confirmée]", "endArrow=open;endFill=0;endSize=10;dashed=1;edgeStyle=none;fontSize=12;")
    d.box("Tous ces cas incluent « S'authentifier ».", 550, 480, 240, 44, "gray", "fontSize=12;")
    return d


def uc_admin():
    d = Diagram("cas_utilisation_admin")
    d.boundary("Module Administration", 165, -30, 650, 510)
    adm = d.actor("Administrateur", 60, 200)
    uc9 = d.usecase("UC9 Gérer les comptes", 190, 60)
    uc11 = d.usecase("UC11 Auditer les accès", 190, 200)
    uc10 = d.usecase("UC10 Consulter le tableau de bord", 190, 300)
    sup = d.usecase("Superviser les dossiers de fraude", 190, 390)
    unlock = d.usecase("Déverrouiller un compte", 550, 30, color="green")
    susp = d.usecase("Suspendre un compte et geler son portefeuille", 550, 120, color="green")
    filt = d.usecase("Filtrer par action et par résultat", 550, 220, color="green")
    for u in (uc9, uc11, uc10, sup):
        d.assoc(adm, u)
    ext = "endArrow=open;endFill=0;endSize=10;dashed=1;edgeStyle=none;fontSize=12;"
    d.edge(unlock, uc9, "«extend»", ext)
    d.edge(susp, uc9, "«extend»", ext)
    d.edge(filt, uc11, "«extend»", ext)
    d.box("Tous ces cas incluent « S'authentifier ».", 550, 400, 240, 44, "gray", "fontSize=12;")
    return d


def seq_auth():
    parts = [("U", "Utilisateur", "actor", "white"), ("I", "Interface web", "obj", "gray"),
             ("A", "API FastAPI", "obj", "orange"), ("M", "MongoDB", "obj", "green")]
    steps = [
        ("msg", "U", "I", "saisit e-mail et mot de passe"),
        ("msg", "I", "A", "POST /api/auth/login {email, password}"),
        ("msg", "A", "M", "users.findOne({email})"),
        ("ret", "M", "A", "utilisateur | null"),
        ("alt", "e-mail inconnu", "I", "M"),
        ("self", "A", "bcrypt sur un hachage factice<br>(temps de réponse constant)"),
        ("msg", "A", "M", "audit_logs : LOGIN_FAILED"),
        ("ret", "A", "I", "401 Identifiants invalides"),
        ("else", "compte verrouillé ou suspendu"),
        ("msg", "A", "M", "audit_logs : LOGIN_FAILED"),
        ("ret", "A", "I", "403 Compte verrouillé ou suspendu"),
        ("else", "mot de passe incorrect"),
        ("msg", "A", "M", "$inc failed_login_attempts (atomique), audit"),
        ("opt", "5e échec consécutif", "A", "M"),
        ("msg", "A", "M", "status = LOCKED, audit ACCOUNT_LOCKED"),
        ("end",),
        ("ret", "A", "I", "401 Identifiants invalides"),
        ("else", "mot de passe correct"),
        ("msg", "A", "M", "failed_login_attempts = 0, last_login_at,<br>audit LOGIN_SUCCESS"),
        ("self", "A", "signe un JWT HS256 (expire après 30 min)"),
        ("ret", "A", "I", "200 {access_token, user}"),
        ("end",),
        ("msg", "I", "A", "GET /api/auth/me (Authorization: Bearer)"),
        ("self", "A", "vérifie la signature et l'expiration"),
        ("msg", "A", "M", "users.findOne({_id}) : statut et rôle à jour"),
        ("ret", "M", "A", "utilisateur actif"),
        ("ret", "A", "I", "200 profil"),
        ("ret", "I", "U", "espace correspondant au rôle"),
    ]
    return sequence("sequence_authentification", parts, steps, gap=230)


def seq_operation():
    parts = [("C", "Client", "actor", "white"), ("I", "Interface web", "obj", "gray"),
             ("A", "API FastAPI", "obj", "orange"), ("F", "Moteur de score", "obj", "yellow"),
             ("M", "MongoDB", "obj", "green"), ("N", "Neo4j", "obj", "purple"),
             ("S", "Projecteur (change streams)", "obj", "blue")]
    steps = [
        ("msg", "C", "I", "montant, bénéficiaire"),
        ("msg", "I", "A", "POST /api/wallet/operations"),
        ("msg", "A", "M", "portefeuilles, plafonds, solde"),
        ("ret", "M", "A", "documents"),
        ("opt", "contrôle refusé", "I", "M"),
        ("ret", "A", "I", "4xx : solde, plafond, gel"),
        ("end",),
        ("msg", "A", "M", "historique récent (index wallet_id, created_at)"),
        ("msg", "A", "N", "signaux : appareil partagé, mule,<br>proximité d'un fraudeur, cycle"),
        ("ret", "N", "A", "signaux | indisponible (mode dégradé)"),
        ("msg", "A", "F", "évaluer(caractéristiques, signaux)"),
        ("self", "F", "règles métier<br>+ Isolation Forest"),
        ("ret", "F", "A", "score, décision, motifs"),
        ("msg", "A", "M", "transaction ACID : insert transaction,<br>débit/crédit ou fraud_case, appareil, audit"),
        ("alt", "APPROVE : score < 40", "I", "M"),
        ("ret", "A", "I", "exécutée : nouveau solde"),
        ("else", "REVIEW ou BLOCK : score ≥ 40"),
        ("ret", "A", "I", "non exécutée : n° de dossier"),
        ("end",),
        ("ret", "I", "C", "verdict, score, motifs"),
        ("msg", "M", "S", "événement d'insertion"),
        ("msg", "S", "N", "MERGE [:TRANSFERRED]"),
    ]
    return sequence("sequence_operation", parts, steps, gap=165)


def seq_case():
    parts = [("An", "Analyste fraude", "actor", "white"), ("I", "Interface web", "obj", "gray"),
             ("A", "API FastAPI", "obj", "orange"), ("M", "MongoDB", "obj", "green"),
             ("N", "Neo4j", "obj", "purple"), ("S", "Projecteur (change streams)", "obj", "blue")]
    steps = [
        ("msg", "An", "I", "ouvre la file des dossiers"),
        ("msg", "I", "A", "GET /api/cases"),
        ("msg", "A", "M", "agrégation fraud_cases + $lookup<br>(filtre de visibilité selon le rôle)"),
        ("ret", "A", "I", "dossiers triés"),
        ("msg", "I", "A", "GET /api/cases/{n} puis /network"),
        ("msg", "A", "M", "dossier, transaction, client, portefeuille"),
        ("msg", "A", "N", "chemins jusqu'à 3 relations autour du client"),
        ("ret", "A", "I", "détail du dossier + graphe"),
        ("msg", "An", "I", "prendre en charge"),
        ("msg", "I", "A", "POST /api/cases/{n}/assign"),
        ("msg", "A", "M", "OPEN → IN_REVIEW, assigned_to, audit"),
        ("msg", "An", "I", "note d'enquête (facultative)"),
        ("msg", "I", "A", "POST /api/cases/{n}/notes"),
        ("msg", "A", "M", "$push notes, audit"),
        ("msg", "An", "I", "décision + justification"),
        ("msg", "I", "A", "POST /api/cases/{n}/resolve"),
        ("msg", "A", "M", "transaction ACID : statut du dossier,<br>fraud.label, statut de l'opération"),
        ("alt", "faux positif", "A", "S"),
        ("msg", "A", "M", "exécute le mouvement (débit / crédit)"),
        ("else", "fraude confirmée, gel demandé"),
        ("msg", "A", "M", "wallet FROZEN, user SUSPENDED, audit"),
        ("msg", "M", "S", "modification de users"),
        ("msg", "S", "N", "SET u.flagged = true"),
        ("end",),
        ("ret", "A", "I", "décision enregistrée"),
        ("ret", "I", "An", "file mise à jour"),
    ]
    return sequence("sequence_dossier", parts, steps, gap=180)


def classes():
    d = Diagram("diagramme_classes")
    X, W = [20, 320, 620, 920], 210
    R1, R2, R3 = 20, 330, 580
    audit = d.klass("AuditLog", ["action : String", "success : Boolean", "email : String", "role : Role", "ip : String",
                                 "device_id : String", "details : Object", "timestamp : Date"], X[0], R1, W, "gray")
    user = d.klass("User", ["user_code : String", "full_name : String", "email : String", "phone : String",
                            "password_hash : String", "role : Role", "status : AccountStatus",
                            "failed_login_attempts : int", "kyc_level : int", "address : Address",
                            "home_location : GeoPoint", "created_at : Date", "last_login_at : Date"], X[1], R1, W, "blue")
    device = d.klass("Device", ["device_id : String", "model : String", "os : String", "first_seen : Date",
                                "last_seen : Date", "trusted : Boolean"], X[2], R1, W, "blue")
    case = d.klass("FraudCase", ["case_number : String", "score : int", "reason_codes : String[*]",
                                 "status : CaseStatus", "priority : Priority", "opened_at : Date",
                                 "resolved_at : Date"], X[3], R1, W, "red")
    pm = d.klass("PaymentMethod", ["type : MethodType", "label : String", "number_encrypted : String",
                                   "last4 : String", "fingerprint : String", "added_at : Date"], X[0], R2, W, "green")
    wallet = d.klass("Wallet", ["wallet_number : String", "balance : Decimal128", "currency : Currency",
                                "status : WalletStatus", "limits : Limits", "created_at : Date",
                                "updated_at : Date"], X[1], R2, W, "green")
    tx = d.klass("Transaction", ["reference : String", "type : TxType", "amount : Decimal128", "currency : Currency",
                                 "status : TxStatus", "created_at : Date"], X[2], R2, W, "orange")
    note = d.klass("CaseNote", ["action : String", "text : String", "created_at : Date"], X[3], R2, W, "red")
    merchant = d.klass("Merchant", ["merchant_code : String", "name : String", "category : Category",
                                    "city : String", "location : GeoPoint"], X[0], R3, W, "purple")
    ctx = d.klass("TransactionContext", ["device_id : String", "ip : String", "channel : Channel", "city : String",
                                         "location : GeoPoint"], X[1], R3, W, "orange")
    fa = d.klass("FraudAssessment", ["score : int", "decision : Decision", "anomaly_score : double",
                                     "engine_version : String", "label : Resolution"], X[2], R3, W, "yellow")
    reason = d.klass("Reason", ["code : String", "label : String", "points : int", "source : Source"], X[3], R3, W, "yellow")
    # hauteurs : 40 + 16 x nombre d'attributs
    comp = "startArrow=diamondThin;startFill=1;startSize=16;endArrow=none;edgeStyle=orthogonalEdgeStyle;"
    plain = "endArrow=none;edgeStyle=orthogonalEdgeStyle;"
    d.edge(audit, user, "concerne", plain + "exitX=1;exitY=0.41;entryX=0;entryY=0.28;", src_label="0..*", tgt_label="0..1")
    d.edge(user, device, "", comp + "exitX=1;exitY=0.24;entryX=0;entryY=0.435;", src_label="1", tgt_label="0..10")
    d.edge(user, wallet, "possède", plain + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;", src_label="1", tgt_label="0..1",
           ends=(-0.6, 0.6), off=((16, 0), (16, 0)))
    d.edge(wallet, pm, "", comp + "exitX=0;exitY=0.39;entryX=1;entryY=0.435;", src_label="1", tgt_label="0..*")
    d.edge(wallet, tx, "émet", plain + "exitX=1;exitY=0.26;entryX=0;entryY=0.29;", src_label="1", tgt_label="0..*")
    d.edge(wallet, tx, "reçoit", plain + "exitX=1;exitY=0.714;entryX=0;entryY=0.797;", src_label="0..1", tgt_label="0..*")
    d.edge(case, tx, "concerne", plain + "exitX=0;exitY=0.844;entryX=1;entryY=0.362;", points=[(875, 150), (875, 380)],
           src_label="0..1", tgt_label="1", ends=(-0.85, 0.8))
    d.edge(case, user, "assigné à", plain + "exitX=0.5;exitY=0;entryX=0.762;entryY=0;", points=[(1025, -26), (480, -26)],
           src_label="0..*", tgt_label="0..1", ends=(-0.9, 0.9), off=((16, 0), (16, 0)))
    d.edge(case, note, "", comp + "exitX=0.5;exitY=1;entryX=0.5;entryY=0;", src_label="1", tgt_label="1..*",
           ends=(-0.75, 0.75), off=((16, 0), (16, 0)))
    d.edge(tx, merchant, "chez", plain + "exitX=0.1;exitY=1;entryX=1;entryY=0.5;", points=[(641, 505), (275, 505), (275, 641)],
           src_label="0..*", tgt_label="0..1", ends=(-0.93, 0.923), off=((-18, 0), (0, 15)))
    d.edge(tx, ctx, "", comp + "exitX=0.3;exitY=1;entryX=0.5;entryY=0;", points=[(683, 530), (425, 530)],
           src_label="1", tgt_label="1", ends=(-0.9, 0.85), off=((16, 0), (16, 0)))
    d.edge(tx, fa, "", comp + "exitX=0.75;exitY=1;entryX=0.75;entryY=0;", src_label="1", tgt_label="1",
           ends=(-0.7, 0.7), off=((16, 0), (16, 0)))
    d.edge(fa, reason, "", comp + "exitX=1;exitY=0.5;entryX=0;entryY=0.575;", src_label="1", tgt_label="0..*")
    return d


def mongo_model():
    d = Diagram("modele_mongodb")
    coll = ("rounded=0;fillColor=#ffffff;strokeColor=#82b366;strokeWidth=2;verticalAlign=top;align=left;"
            "spacingLeft=10;spacingTop=4;fontSize=13;")
    emb = "fontSize=12;align=left;spacingLeft=8;verticalAlign=middle;"

    def c(title, lines, x, y, w, h):
        return d.vertex(f"<b style='font-size:15px'>{title}</b><br>" + "<br>".join(lines), x, y, w, h, coll)

    users = c("users", ["_id : ObjectId", "user_code (unique)", "email (unique)", "password_hash (bcrypt)",
                        "role, status", "failed_login_attempts", "kyc_level"], 20, 30, 270, 256)
    d.box("<b>devices [ ]</b> intégré, ≤ 10<br>device_id, model, os, trusted", 35, 172, 240, 46, "yellow", emb)
    d.box("<b>address { }</b>, <b>home_location</b><br>(point GeoJSON)", 35, 226, 240, 46, "yellow", emb)
    wallets = c("wallets", ["_id : ObjectId", "wallet_number (unique)", "user_id → users (unique)",
                            "balance : Decimal128", "currency, status"], 390, 30, 270, 256)
    d.box("<b>limits { }</b> daily, per_transaction", 405, 140, 240, 30, "yellow", emb)
    d.box("<b>payment_methods [ ]</b> intégré<br>type, label, last4<br>number_encrypted (AES-256-GCM)<br>"
          "fingerprint (HMAC, indexé)", 405, 178, 240, 94, "yellow", emb)
    merchants = c("merchants", ["_id : ObjectId", "merchant_code (unique)", "name, category, city",
                                "location : GeoJSON (2dsphere)"], 760, 30, 270, 110)
    audit = c("audit_logs", ["_id : ObjectId", "user_id → users", "email, role", "action, success", "ip, device_id",
                             "details { }", "timestamp"], 20, 350, 270, 145)
    tx = c("transactions", ["_id : ObjectId", "reference (unique)", "type, status", "user_id → users",
                            "wallet_id → wallets", "counterparty_wallet_id → wallets", "merchant_id → merchants",
                            "amount : Decimal128", "created_at"], 390, 350, 270, 300)
    d.box("<b>context { }</b> device_id, ip, channel,<br>city, location (2dsphere)", 405, 522, 240, 46, "yellow", emb)
    d.box("<b>fraud { }</b> score, decision, anomaly_score,<br>engine_version, label<br><b>reasons [ ]</b> code, "
          "points, source", 405, 576, 240, 62, "yellow", emb)
    cases = c("fraud_cases", ["_id : ObjectId", "case_number (unique)", "transaction_id → transactions (unique)",
                              "user_id → users", "wallet_id → wallets", "assigned_to → users",
                              "score, reason_codes [ ]", "status, priority", "opened_at, resolved_at"],
              760, 350, 270, 232)
    d.box("<b>notes [ ]</b> intégré<br>author_id, action, text, created_at", 775, 522, 240, 46, "yellow", emb)
    ref = "dashed=1;endArrow=open;endFill=0;endSize=10;edgeStyle=orthogonalEdgeStyle;fontSize=12;"
    d.edge(wallets, users, "user_id", ref + "exitX=0;exitY=0.25;entryX=1;entryY=0.25;")
    d.edge(tx, wallets, "wallet_id, counterparty_wallet_id", ref + "exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
    d.edge(tx, merchants, "merchant_id", ref + "exitX=0.88;exitY=0;entryX=0.5;entryY=1;", points=[(628, 318), (895, 318)])
    d.edge(cases, tx, "transaction_id", ref + "exitX=0;exitY=0.15;entryX=1;entryY=0.114;")
    d.edge(audit, users, "user_id", ref + "exitX=0.5;exitY=0;entryX=0.5;entryY=1;")
    d.edge(cases, users, "assigned_to", ref + "exitX=1;exitY=0.1;entryX=0.5;entryY=0;",
           points=[(1060, 373), (1060, 10), (155, 10)])
    d.text("Encadré jaune : sous-document ou tableau intégré (embedding) · flèche pointillée : référence (ObjectId)",
           20, 664, 1010, 24, "fontSize=12;fontStyle=2;align=left;")
    return d


def neo4j_model():
    d = Diagram("modele_neo4j")
    node = "ellipse;fontStyle=1;fontSize=15;"

    def n(label, x, y, color):
        f, s = PAL[color]
        return d.vertex(label, x, y, 120, 120, f"{node}fillColor={f};strokeColor={s};strokeWidth=2;")

    user, device = n("User", 380, 40, "blue"), n("Device", 40, 40, "orange")
    wallet, pm, merchant = n("Wallet", 380, 360, "green"), n("Payment<br>Method", 40, 360, "purple"), n("Merchant", 720, 360, "pink")
    rel = "edgeStyle=none;endArrow=block;endFill=1;strokeWidth=2;fontSize=12;"
    d.edge(user, device, "<b>USES</b><br>{first_seen, last_seen, trusted}", rel)
    d.edge(user, wallet, "<b>OWNS</b>", rel)
    d.edge(wallet, pm, "<b>FUNDED_BY</b>", rel)
    d.edge(wallet, merchant, "<b>PAID</b><br>{tx_id, ref, amount, at, status, score}", rel)
    d.edge(wallet, wallet, "<b>TRANSFERRED</b> {tx_id, ref, amount, at, status, score}",
           rel + "edgeStyle=orthogonalEdgeStyle;exitX=0.2;exitY=0.95;entryX=0.8;entryY=0.95;",
           points=[(404, 560), (476, 560)])
    small = "fontSize=12;align=left;verticalAlign=top;"
    d.text("user_id (unique)<br>code, city, status<br>flagged : compte suspendu", 515, 50, 220, 60, small)
    d.text("device_id (unique)", 40, 170, 200, 24, small)
    d.text("wallet_id (unique)<br>number, status", 250, 480, 130, 44, small)
    d.text("fingerprint (unique)<br>empreinte HMAC-SHA256", 30, 490, 200, 44, small)
    d.text("merchant_id (unique)<br>code, name, category, city", 700, 490, 220, 44, small)
    d.text("Index sur TRANSFERRED.at · contraintes d'unicité sur les identifiants issus de MongoDB",
           40, 600, 800, 24, "fontSize=12;fontStyle=2;align=left;")
    return d


def ai_pipeline():
    d = Diagram("pipeline_ia")
    top = d.box("<b>Opération soumise</b> : type, montant, heure, appareil, lieu, bénéficiaire", 190, 10, 500, 56, "gray")
    ctx = d.box("<b>Contexte</b> : historique du portefeuille (MongoDB), appareils connus, domicile", 190, 100, 500, 56, "gray")
    r = d.box("<b>Règles métier</b> (11 règles)<br>montant inhabituel, nouvel appareil, heure de nuit, vélocité, "
              "voyage impossible…<br>→ points par règle", 20, 200, 270, 150, "blue")
    m = d.box("<b>Isolation Forest</b><br>8 variables : montant, ratio, heure, vélocité, vitesse, distance, "
              "nouvel appareil<br>→ jusqu'à 20 pts si anomalie ≥ 0,5", 305, 200, 270, 150, "orange")
    g = d.box("<b>Signaux du graphe</b> (Neo4j)<br>appareil partagé, compte mule, proximité d'un fraudeur, "
              "flux circulaire<br>→ points par signal", 590, 200, 270, 150, "green")
    score = d.box("<b>Score</b> = somme des points, plafonnée à 100 · motifs conservés", 190, 390, 500, 52, "yellow")
    a = d.box("<b>0 – 39 : Accepter</b><br>opération exécutée", 20, 480, 270, 64, "green")
    v = d.box("<b>40 – 69 : Vérifier</b><br>non exécutée, dossier ouvert", 305, 480, 270, 64, "yellow")
    b = d.box("<b>70 – 100 : Bloquer</b><br>non exécutée, dossier ouvert", 590, 480, 270, 64, "red")
    store = d.box("<b>Stockage MongoDB</b><br>transactions.fraud : score, décision, motifs, anomalie, version<br>"
                  "fraud_cases pour les décisions Vérifier et Bloquer", 190, 584, 500, 74, "purple")
    ana = d.box("<b>Analyste</b> : fraude confirmée ou faux positif → fraud.label", 190, 694, 500, 52, "gray")
    s = "edgeStyle=orthogonalEdgeStyle;"
    d.edge(top, ctx, "", s)
    for e in (r, m, g):
        d.edge(ctx, e, "", s)
        d.edge(e, score, "", s)
    for e in (a, v, b):
        d.edge(score, e, "", s)
        d.edge(e, store, "", s)
    d.edge(store, ana, "dossiers", s)
    return d


def gantt():
    """Planification : du vendredi 18/12 au mardi 22/12/2026, puis la soutenance (23/12, 15 h)."""
    d = Diagram("gantt")
    slots = ["Ven.<br>18/12", "Sam.<br>19/12", "Dim.<br>20/12", "Lun.<br>21/12", "Mar.<br>22/12", "Mer.<br>23/12"]
    phases = {"Conception": "blue", "Réalisation": "green", "Tests": "orange", "Livrables": "purple"}
    tasks = [("T1", "Étude du sujet et des consignes", 0, 1, "Conception"),
             ("T2", "Choix des bases, conception UML et modèles", 0, 2, "Conception"),
             ("T3", "Environnement Docker (MongoDB rs0, Neo4j)", 1, 2, "Réalisation"),
             ("T4", "Données de test et requêtes métier", 1, 3, "Réalisation"),
             ("T5", "Moteur de score hybride (volet IA)", 2, 4, "Réalisation"),
             ("T6", "API FastAPI et sécurité", 2, 4, "Réalisation"),
             ("T7", "Interface web (client, analyste, admin)", 3, 5, "Réalisation"),
             ("T8", "Tests de bout en bout et corrections", 3, 5, "Tests"),
             ("T9", "Rapport", 3, 5, "Livrables"),
             ("T10", "Diapositives et répétition", 4, 5, "Livrables")]
    X0, LW, SW, RH, HH = 20, 390, 116, 34, 46
    cell = "rounded=0;fillColor=#ffffff;strokeColor=#d9d9d9;"
    d.vertex("<b>Tâche</b>", X0, 20, LW, HH, cell + "align=left;spacingLeft=10;fontSize=13;")
    for i, s in enumerate(slots):
        d.vertex(f"<b>{s}</b>", X0 + LW + i * SW, 20, SW, HH, "rounded=0;fillColor=#f2f2f2;strokeColor=#d9d9d9;fontSize=12;")
    for r, (tid, label, a, b, phase) in enumerate(tasks):
        y = 20 + HH + r * RH
        d.vertex(f"<b>{tid}</b>  {label}", X0, y, LW, RH, cell + "align=left;spacingLeft=10;fontSize=13;")
        for i in range(len(slots)):
            d.vertex("", X0 + LW + i * SW, y, SW, RH, cell)
        f, s = PAL[phases[phase]]
        d.vertex("", X0 + LW + a * SW + 6, y + 8, (b - a) * SW - 12, RH - 16,
                 f"rounded=1;arcSize=40;fillColor={s};strokeColor={s};")
    y = 20 + HH + len(tasks) * RH
    d.vertex("<b>Jalon</b>  Soutenance (23/12, 15 h)", X0, y, LW, RH, cell + "align=left;spacingLeft=10;fontSize=13;")
    for i in range(len(slots)):
        d.vertex("", X0 + LW + i * SW, y, SW, RH, cell)
    d.vertex("", X0 + LW + 5 * SW + SW / 2 - 11, y + 6, 22, 22, "rhombus;fillColor=#b85450;strokeColor=#b85450;")
    x = X0
    for name, color in phases.items():
        f, s = PAL[color]
        d.vertex("", x, y + RH + 18, 26, 12, f"rounded=1;arcSize=40;fillColor={s};strokeColor={s};")
        d.text(name, x + 32, y + RH + 12, 110, 24, "align=left;fontSize=12;")
        x += 150
    return d


ALL = {f.__name__: f for f in (architecture, uc_global, uc_client, uc_analyste, uc_admin, seq_auth, seq_operation,
                              seq_case, classes, mongo_model, neo4j_model, ai_pipeline, gantt)}

if __name__ == "__main__":
    OUT.mkdir(parents=True, exist_ok=True)
    for name in sys.argv[1:] or ALL:
        print(ALL[name]().save().name)
