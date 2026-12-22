"""
captures.py — exécute les requêtes métier et rend leur sortie RÉELLE en images pour le rapport.

    .venv\\Scripts\\python rapport\\sources\\captures.py --executer   # lance les requêtes puis dessine
    .venv\\Scripts\\python rapport\\sources\\captures.py --rerender   # redessine depuis les sorties enregistrées

--executer : conteneurs wallet-mongo et wallet-neo4j démarrés, API arrêtée, données de test
fraîchement chargées (voir README). requetes_metier.js modifie des données (Q01-Q04, Q10, Q11,
Q19) et N08 écrit dans le graphe : recharger les deux bases après la capture.

Sorties : rapport/captures/Qxx.png et Nxx.png (une image par requête) et la sortie texte
complète dans rapport/resultats/.
"""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[2]
CAP = ROOT / "rapport" / "captures"
RES = ROOT / "rapport" / "resultats"
MONGO_OUT = RES / "sortie_requetes_metier_mongosh.txt"
CYPHER_OUT = RES / "sortie_requetes_metier_cypher.txt"
MONGO_URI = "mongodb://localhost:27017/?directConnection=true"
NEO4J_PWD = "fraudgraph2026"  # mot de passe de développement, celui de docker-compose.yml

FONT = ImageFont.truetype("C:/Windows/Fonts/consola.ttf", 20)
UI = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 16)
CW, LH, PAD, BAR, GAP = 11, 26, 18, 34, 40   # largeur d'un caractère, interligne, marge, barre, gouttière
MAX_LINES, ONE_COL, TWO_COL = 20, 100, 54     # lignes par colonne, caractères par ligne (1 ou 2 colonnes)

BG, FG, BAR_BG, BAR_FG = "#282c34", "#dcdfe4", "#3b4048", "#b8bfcc"
C_STR, C_NUM, C_DATE, C_TYPE, C_DIM = "#98c379", "#e5c07b", "#c678dd", "#56b6c2", "#8b929e"
TOKEN = re.compile(r"(?P<date>ISODate\('[^']*'\))|(?P<str>'(?:[^'\\]|\\.)*'|\"(?:[^\"\\]|\\.)*\")"
                   r"|(?P<type>\b(?:ObjectId|Decimal128|Long|Int32|Double)\b)"
                   r"|(?P<num>(?<![\w.-])-?\d+(?:\.\d+)?(?![\w.]))|(?P<kw>\b(?:true|false|null|NULL|TRUE|FALSE)\b)")
COLORS = {"date": C_DATE, "str": C_STR, "type": C_TYPE, "num": C_NUM, "kw": C_NUM}
SEP = r"={100}"
TITLE = re.compile(rf"\n{SEP}\n(Q\d\d) \[(.+?)\] (.*)\n     Cas d'utilisation : (.*)\n{SEP}\n")


def wrap(line: str, width: int) -> list[str]:
    if len(line) <= width:
        return [line]
    indent = " " * min(len(line) - len(line.lstrip()) + 2, width // 2)
    out, cur = [line[:width]], line[width:]
    while cur:
        out.append(indent + cur[: width - len(indent)])
        cur = cur[width - len(indent):]
    return out


def is_doc_end(line: str) -> bool:
    return line.rstrip() in ("  },", "  }")


def split_columns(lines: list[str], cap: int, ncols: int) -> list[list[str]]:
    """Répartit les lignes en au plus `ncols` colonnes de `cap` lignes, coupées après une fin de
    document ; ce qui ne tient pas est résumé par une note (« … n documents de plus »)."""
    ends = [i + 1 for i, l in enumerate(lines) if is_doc_end(l)]
    cols, start = [], 0
    for c in range(ncols):
        if len(lines) - start <= cap:
            cols.append(lines[start:])
            start = len(lines)
            break
        limit = start + cap - (1 if c == ncols - 1 else 0)   # une ligne réservée à la note
        cut = max((e for e in ends if start < e <= limit), default=limit)
        cols.append(lines[start:cut])
        start = cut
    rest = lines[start:]
    if rest and all(l.strip() in ("]", "") for l in rest):
        cols[-1] += rest
    elif rest:
        n = sum(1 for l in rest if is_doc_end(l))
        cols[-1].append(f"… {n} document{'s' if n > 1 else ''} de plus" if n else f"… {len(rest)} lignes de plus")
    return cols


def draw_line(d: ImageDraw.ImageDraw, x: int, y: int, line: str) -> None:
    if line.startswith("… "):
        d.text((x, y), line, font=FONT, fill=C_DIM)
        return
    pos = 0
    for m in TOKEN.finditer(line):
        if m.start() > pos:
            d.text((x + pos * CW, y), line[pos:m.start()], font=FONT, fill=FG)
        d.text((x + m.start() * CW, y), m.group(0), font=FONT, fill=COLORS[m.lastgroup])
        pos = m.end()
    if pos < len(line):
        d.text((x + pos * CW, y), line[pos:], font=FONT, fill=FG)


def render(title: str, lines: list[str], out: Path, table: bool = False,
           columns: list[list[str]] | None = None) -> None:
    """Dessine une fenêtre de terminal. `table` : sortie tabulaire (cypher-shell), jamais repliée ;
    `columns` : colonnes imposées (plusieurs sorties courtes côte à côte)."""
    if columns:
        _draw(title, [[l.rstrip() for l in c] for c in columns], out)
        return
    lines = [l.rstrip() for l in lines]
    while lines and not lines[-1]:
        lines.pop()
    while lines and not lines[0]:
        lines.pop(0)
    longest = max((len(l) for l in lines), default=0)
    if table:
        cols = split_columns(lines, MAX_LINES, 1)
    elif len(lines) > MAX_LINES and longest <= TWO_COL:
        cols = split_columns(lines, MAX_LINES, 2)
    else:
        cols = split_columns([w for l in lines for w in wrap(l, ONE_COL)], MAX_LINES, 1)
    _draw(title, cols, out)


def _draw(title: str, cols: list[list[str]], out: Path) -> None:
    widths = [max((len(l) for l in c), default=0) * CW for c in cols]
    width = max(460, 2 * PAD + sum(widths) + GAP * (len(cols) - 1))
    height = BAR + 2 * PAD + max(len(c) for c in cols) * LH - (LH - 22)
    img = Image.new("RGB", (width, height), BG)
    d = ImageDraw.Draw(img)
    d.rectangle((0, 0, width, BAR), fill=BAR_BG)
    d.text((PAD, BAR // 2), title, font=UI, fill=BAR_FG, anchor="lm")
    x = PAD
    for col, w in zip(cols, widths):
        for i, line in enumerate(col):
            draw_line(d, x, BAR + PAD + i * LH, line)
        x += w + GAP
    sep = PAD
    for w in widths[:-1]:
        sep += w + GAP
        d.line((sep - GAP // 2, BAR + 10, sep - GAP // 2, height - 10), fill="#4b5263", width=1)
    img.save(out)


# --------------------------------------------------------------------------- dessin des sorties
def draw_mongo(out: str) -> None:
    parts = TITLE.split(out)
    for k in range(1, len(parts), 5):
        num, body = parts[k], parts[k + 4].split("\nFin du script")[0]
        render(f"mongosh  —  fraud_wallet  —  {num}", body.splitlines(), CAP / f"{num}.png")
        print(num, len(body.splitlines()), "lignes")


def draw_cypher(chunks: list[tuple[str, str]]) -> None:
    for num, body in chunks:
        # Sortie « verbose » : un tableau, jamais replié. Sortie « plain » (tableaux trop larges) : repliée.
        render(f"cypher-shell  —  neo4j  —  {num}", body.splitlines(), CAP / f"{num}.png",
               table=body.lstrip().startswith("+-"))
        print(num, len(body.splitlines()), "lignes")


# --------------------------------------------------------------------------- exécution réelle
def run_mongo() -> str:
    run = subprocess.run(["docker", "exec", "wallet-mongo", "mongosh", MONGO_URI, "--quiet",
                          "/scripts/requetes_metier.js"], capture_output=True, text=True, encoding="utf-8")
    if run.returncode != 0:
        raise SystemExit(run.stdout + run.stderr)
    MONGO_OUT.write_text(run.stdout, encoding="utf-8")
    return run.stdout


def run_cypher() -> list[tuple[str, str]]:
    text = (ROOT / "neo4j" / "requetes_metier.cypher").read_text(encoding="utf-8")
    blocks = re.split(r"// -{20,}\n// (N\d\d) — .*\n", text)
    chunks, full = [], []
    for k in range(1, len(blocks), 2):
        num = blocks[k]
        query = "\n".join(l for l in blocks[k + 1].splitlines() if not l.startswith("//")).strip()
        run = subprocess.run(["docker", "exec", "-i", "wallet-neo4j", "cypher-shell", "-u", "neo4j", "-p", NEO4J_PWD,
                              "--format", "verbose"], input=query, capture_output=True, text=True, encoding="utf-8")
        if run.returncode != 0:
            raise SystemExit(f"{num} : {run.stdout}{run.stderr}")
        if max(len(l) for l in run.stdout.splitlines()) > 125:   # tableau illisible une fois réduit
            run = plain(query)
        chunks.append((num, run.stdout))
        full.append(f"// {num}\n{query}\n\n// résultat\n{run.stdout}")
    CYPHER_OUT.write_text("\n\n".join(full), encoding="utf-8")
    return chunks


def plain(query: str) -> subprocess.CompletedProcess:
    return subprocess.run(["docker", "exec", "-i", "wallet-neo4j", "cypher-shell", "-u", "neo4j", "-p", NEO4J_PWD,
                           "--format", "plain"], input=query, capture_output=True, text=True, encoding="utf-8",
                          check=True)


def saved_cypher() -> list[tuple[str, str]]:
    text = CYPHER_OUT.read_text(encoding="utf-8")
    return [(m.group(1), m.group(2)) for m in
            re.finditer(r"// (N\d\d)\n.*?\n// résultat\n(.*?)(?=\n\n// N\d\d\n|\Z)", text, re.S)]


if __name__ == "__main__":
    CAP.mkdir(parents=True, exist_ok=True)
    RES.mkdir(parents=True, exist_ok=True)
    if "--executer" in sys.argv:
        draw_cypher(run_cypher())   # d'abord le graphe : il ne doit pas voir les écritures de requetes_metier.js
        draw_mongo(run_mongo())
    elif "--rerender" in sys.argv:
        draw_cypher(saved_cypher())
        draw_mongo(MONGO_OUT.read_text(encoding="utf-8"))
    else:
        raise SystemExit(__doc__)
