"""
code_format.py — mise en forme des extraits de code insérés dans le rapport.

- shell_pretty : ré-indente un document affiché par mongosh ({ clé: valeur, ... }) pour qu'aucune
  ligne ne dépasse la largeur d'un bloc de code ; les tableaux longs peuvent être raccourcis.
- wrap_code    : coupe les lignes trop longues d'un script (JavaScript ou Cypher) hors des chaînes
  de caractères, avec un retrait de continuation. Le contenu du script n'est pas modifié.
"""
from __future__ import annotations

import re

WIDTH = 92        # caractères par ligne d'un bloc de code (Consolas 8,5 pt sur 16 cm)


# ----------------------------------------------------------------------------- documents mongosh
class Comment(str):
    """Ligne de commentaire conservée dans un tableau (« // … n autres éléments »)."""


class Obj(list):
    """Liste de paires (clé, valeur)."""


class Arr(list):
    """Liste de valeurs (ou de commentaires)."""


_CALL = re.compile(r"[A-Za-z_$][\w$]*\(")
_ATOM = re.compile(r"-?\d+(?:\.\d+)?(?:[eE][-+]?\d+)?|null|true|false|undefined")
_KEY = re.compile(r"[A-Za-z_$][\w$.]*")


class _Parser:
    def __init__(self, text: str):
        self.s, self.i = text, 0

    def _ws(self) -> None:
        while self.i < len(self.s) and self.s[self.i] in " \t\r\n":
            self.i += 1

    def _comment(self) -> Comment | None:
        self._ws()
        if self.s.startswith("//", self.i):
            j = self.s.find("\n", self.i)
            j = len(self.s) if j < 0 else j
            c = Comment(self.s[self.i:j].rstrip())
            self.i = j
            return c
        return None

    def _string(self) -> str:
        q, j = self.s[self.i], self.i + 1
        while self.s[j] != q:
            j += 2 if self.s[j] == "\\" else 1
        tok = self.s[self.i:j + 1]
        self.i = j + 1
        return tok

    def value(self):
        self._ws()
        c = self.s[self.i]
        if c == "{":
            return self._container(Obj, "}")
        if c == "[":
            return self._container(Arr, "]")
        if c in "\"'":
            return self._string()
        m = _CALL.match(self.s, self.i)
        if m:
            self.i = m.end()
            if self.s[self.i] in "\"'":
                args = self._string()
            else:
                a = _ATOM.match(self.s, self.i)
                args = a.group(0) if a else ""
                self.i = a.end() if a else self.i
            assert self.s[self.i] == ")", self.s[self.i - 20:self.i + 20]
            self.i += 1
            return m.group(0) + args + ")"
        m = _ATOM.match(self.s, self.i)
        assert m, f"valeur illisible : {self.s[self.i:self.i + 30]!r}"
        self.i = m.end()
        return m.group(0)

    def _container(self, kind, close):
        self.i += 1
        out = kind()
        while True:
            com = self._comment()
            if com is not None:
                out.append(com)
                continue
            self._ws()
            if self.s[self.i] == close:
                self.i += 1
                return out
            if kind is Obj:
                if self.s[self.i] in "\"'":
                    key = self._string()
                else:
                    m = _KEY.match(self.s, self.i)
                    key, self.i = m.group(0), m.end()
                self._ws()
                assert self.s[self.i] == ":"
                self.i += 1
                out.append((key, self.value()))
            else:
                out.append(self.value())
            self._ws()
            if self.s[self.i] == ",":
                self.i += 1


def _flat(node) -> str:
    if isinstance(node, Obj):
        items = [f"{k}: {_flat(v)}" for k, v in node]
        return "{ " + ", ".join(items) + " }" if items else "{}"
    if isinstance(node, Arr):
        items = [_flat(v) if not isinstance(v, Comment) else "/* " + v[2:].strip() + " */" for v in node]
        out = ", ".join(i for i in items if not i.startswith("/*"))
        out += "".join(" " + i for i in items if i.startswith("/*"))
        return "[ " + out + " ]" if items else "[]"
    return node


def _has_comment(node) -> bool:
    if isinstance(node, Obj):
        return any(_has_comment(v) for _, v in node)
    if isinstance(node, Arr):
        return any(isinstance(v, Comment) or _has_comment(v) for v in node)
    return False


def _trim(node, trims: dict[str, int], key: str | None = None):
    if isinstance(node, Obj):
        return Obj((k, _trim(v, trims, k)) for k, v in node)
    if isinstance(node, Arr):
        values = [v for v in node if not isinstance(v, Comment)]
        comments = [v for v in node if isinstance(v, Comment)]
        keep = trims.get(key, len(values))
        out = Arr(_trim(v, trims) for v in values[:keep])
        if len(values) > keep:
            n = len(values) - keep
            out.append(Comment(f"// … {n} autre{'s' if n > 1 else ''} élément{'s' if n > 1 else ''}"))
        out.extend(comments)
        return out
    return node


def _lines(node, ind: int, prefix: str, suffix: str, width: int, depth: int = 99) -> list[str]:
    one = " " * ind + prefix + _flat(node) + suffix
    if not isinstance(node, (Obj, Arr)):
        return [one]
    if depth <= 0:                                    # niveau non déplié : une ligne, coupée si besoin
        return _wrap_line(one, width)
    if len(one) <= width and not _has_comment(node):
        return [one]
    opening, closing = ("{", "}") if isinstance(node, Obj) else ("[", "]")
    out = [" " * ind + prefix + opening]
    real = [i for i, v in enumerate(node) if not isinstance(v, Comment)]
    last = real[-1] if real else -1
    for i, item in enumerate(node):
        if isinstance(item, Comment):
            out.append(" " * (ind + 2) + item)
            continue
        sep = "" if i == last else ","
        if isinstance(node, Obj):
            k, v = item
            out += _lines(v, ind + 2, f"{k}: ", sep, width, depth - 1)
        else:
            out += _lines(item, ind + 2, "", sep, width, depth - 1)
    out.append(" " * ind + closing + suffix)
    return out


def shell_pretty(text: str, width: int = WIDTH, trims: dict[str, int] | None = None, depth: int = 99) -> str:
    """Ré-indente un document mongosh ; `trims` limite certains tableaux ({"reasons": 2}) ;
    au-delà de `depth` niveaux, les valeurs restent sur une ligne (coupée si elle est trop longue)."""
    node = _Parser(text).value()
    if trims:
        node = _trim(node, trims)
    return "\n".join(_lines(node, 0, "", "", width, depth))


# ----------------------------------------------------------------------------- lignes de script
def _breaks(line: str) -> tuple[list[int], int | None]:
    """Positions de coupure possibles (après « , » ou une espace) hors chaînes, et début d'un
    éventuel commentaire // de fin de ligne."""
    spots, quote, i = [], None, 0
    while i < len(line):
        c = line[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = None
        elif c in "\"'`":
            quote = c
        elif line.startswith("//", i):
            return spots, i
        elif c == " " and i > 0 and line[i - 1] != " ":
            spots.append(i)
        i += 1
    return spots, None


def _wrap_line(line: str, width: int, cont_ind: int | None = None) -> list[str]:
    if len(line) <= width:
        return [line]
    lead = len(line) - len(line.lstrip(" "))
    if line.lstrip().startswith("//"):                       # commentaire seul : coupé en mots
        words, out, cur = line.strip()[2:].split(), [], " " * lead + "//"
        for w in words:
            if len(cur) + 1 + len(w) > width and cur.strip() != "//":
                out.append(cur)
                cur = " " * lead + "//"
            cur += " " + w
        return out + [cur]
    spots, com = _breaks(line)
    if com is not None:                                      # commentaire de fin : placé au-dessus
        code = line[:com].rstrip()
        return _wrap_line(" " * lead + line[com:].strip(), width) + _wrap_line(code, width)
    cont_ind = lead + 4 if cont_ind is None else cont_ind   # retrait constant pour toutes les suites
    ok = [p for p in spots if lead + 8 < p <= width and line[p - 1] in ",;"] or \
         [p for p in spots if lead + 8 < p <= width and line[p - 1] in "{[("] or \
         [p for p in spots if lead < p <= width]
    if not ok:
        return [line]
    p = ok[-1]
    return [line[:p].rstrip()] + _wrap_line(" " * cont_ind + line[p:].lstrip(), width, cont_ind)


def wrap_code(text: str, width: int = WIDTH) -> str:
    return "\n".join(part for line in text.split("\n") for part in _wrap_line(line.rstrip(), width))
