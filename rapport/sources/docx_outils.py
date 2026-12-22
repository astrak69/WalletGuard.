"""
docx_outils.py — mise en page Word (python-docx) commune au rapport et à la fiche de révision.

Conventions du rapport (consignes du module) : Calibri 11, interligne 1,15, texte justifié,
titres numérotés, pages numérotées, en-tête avec l'intitulé du projet, figures et tableaux
numérotés et légendés (champs SEQ, repris par la liste des figures et la liste des tableaux).
Balisage léger dans les textes : **gras**, *italique*, `code`.
"""
from __future__ import annotations

import re
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.style import WD_STYLE_TYPE
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_CELL_VERTICAL_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK, WD_COLOR_INDEX
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor
from PIL import Image

NAVY, BLUE, GRAY, ZEBRA, CODE_BG, RULE = "1F3864", "2E5597", "595959", "F3F6FA", "F4F6F9", "BFC8D6"
NBSP = "\u00a0"
INLINE = re.compile(r"(\*\*.+?\*\*|`[^`]+`|(?<![\w*])\*[^*\s][^*]*?\*(?![\w*]))")


def fr(s: str) -> str:
    """Typographie française : espaces insécables avant : ; ? ! et dans « », milliers."""
    s = re.sub(r" ([:;?!»])", NBSP + r"\1", s)
    s = s.replace("« ", "«" + NBSP)
    s = re.sub(r"(?<=\d) (?=\d{3}\b)", NBSP, s)
    return s


def _el(tag: str, **attrs) -> OxmlElement:
    e = OxmlElement(tag)
    for k, v in attrs.items():
        e.set(qn(k), str(v))
    return e


def shade(target, fill: str) -> None:
    """Fond d'une cellule (`_tc`) ou d'un paragraphe (`_p`)."""
    pr = target.get_or_add_tcPr() if target.tag.endswith("}tc") else target.get_or_add_pPr()
    pr.append(_el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": fill}))


def add_field(p, instr: str, cached: str = "") -> None:
    """Champ Word (TOC, SEQ, PAGE…) avec un résultat provisoire, recalculé à l'ouverture."""
    for kind, payload in (("begin", None), ("instr", instr), ("separate", None), ("text", cached), ("end", None)):
        r = p.add_run()
        if kind == "instr":
            t = _el("w:instrText", **{"xml:space": "preserve"})
            t.text = f" {payload} "
            r._r.append(t)
        elif kind == "text":
            r.text = payload
        else:
            r._r.append(_el("w:fldChar", **{"w:fldCharType": kind}))


def _drop_theme_fonts(style) -> None:
    rpr = style.element.get_or_add_rPr()
    fonts = rpr.find(qn("w:rFonts"))
    if fonts is not None:
        for a in ("w:asciiTheme", "w:hAnsiTheme", "w:eastAsiaTheme", "w:cstheme"):
            if fonts.get(qn(a)) is not None:
                del fonts.attrib[qn(a)]


class Doc:
    """Document avec styles, numérotation des figures/tableaux et sections portrait/paysage."""

    TEXT_W = 16.0       # largeur utile en portrait (A4, marges de 2,5 cm)
    LAND_W = 24.7       # largeur utile en paysage

    def __init__(self, font: str = "Calibri", size: float = 11, figures: list[str] = (), tables: list[str] = ()):
        self.d = Document()
        self.font, self.size = font, size
        self.fig_keys, self.tab_keys = list(figures), list(tables)
        self.fig_done, self.tab_done = 0, 0
        self._setup()

    # ------------------------------------------------------------------ styles et page
    def _setup(self) -> None:
        st = self.d.styles
        normal = st["Normal"]
        normal.font.name, normal.font.size = self.font, Pt(self.size)
        normal.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), self.font)
        pf = normal.paragraph_format
        pf.line_spacing, pf.space_after, pf.space_before = 1.15, Pt(6), Pt(0)
        pf.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        pf.widow_control = True
        for name, size, color, before, after in (("Heading 1", 18, NAVY, 0, 14), ("Heading 2", 14, BLUE, 14, 6),
                                                 ("Heading 3", 12, BLUE, 10, 4)):
            s = st[name]
            _drop_theme_fonts(s)
            s.font.name, s.font.size, s.font.bold, s.font.italic = self.font, Pt(size), True, False
            s.font.color.rgb = RGBColor.from_string(color)
            f = s.paragraph_format
            f.space_before, f.space_after, f.keep_with_next = Pt(before), Pt(after), True
            f.alignment, f.line_spacing = WD_ALIGN_PARAGRAPH.LEFT, 1.0
            f.page_break_before = name == "Heading 1"
        cap = st["Caption"]
        _drop_theme_fonts(cap)
        cap.font.name, cap.font.size, cap.font.bold, cap.font.italic = self.font, Pt(9.5), False, True
        cap.font.color.rgb = RGBColor.from_string("404040")
        cap.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.CENTER
        cap.paragraph_format.space_before, cap.paragraph_format.space_after = Pt(3), Pt(10)
        code = st.add_style("Code", WD_STYLE_TYPE.PARAGRAPH)
        code.base_style = normal
        code.font.name, code.font.size = "Consolas", Pt(8.5)
        code.element.get_or_add_rPr().get_or_add_rFonts().set(qn("w:eastAsia"), "Consolas")
        cf = code.paragraph_format
        cf.space_after, cf.space_before, cf.line_spacing = Pt(0), Pt(0), 1.0
        cf.alignment, cf.left_indent, cf.right_indent = WD_ALIGN_PARAGRAPH.LEFT, Cm(0.15), Cm(0.15)
        ppr = code.element.get_or_add_pPr()
        bdr = _el("w:pBdr")
        for side, sz, color in (("top", 4, RULE), ("left", 18, BLUE), ("bottom", 4, RULE), ("right", 4, RULE)):
            bdr.append(_el(f"w:{side}", **{"w:val": "single", "w:sz": sz, "w:space": 4, "w:color": color}))
        ppr.append(bdr)
        ppr.append(_el("w:shd", **{"w:val": "clear", "w:color": "auto", "w:fill": CODE_BG}))
        lb = st["List Bullet"]
        lb.paragraph_format.space_after = Pt(2)
        lb.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        sec = self.d.sections[0]
        sec.page_width, sec.page_height = Cm(21), Cm(29.7)
        for m in ("left_margin", "right_margin", "top_margin", "bottom_margin"):
            setattr(sec, m, Cm(2.5))
        sec.header_distance, sec.footer_distance = Cm(1.2), Cm(1.2)

    def header_footer(self, header_text: str, first_page_blank: bool = True) -> None:
        sec = self.d.sections[0]
        hp = sec.header.paragraphs[0]
        hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = hp.add_run(fr(header_text))
        r.font.size, r.font.color.rgb = Pt(9), RGBColor.from_string(GRAY)
        hp._p.get_or_add_pPr().append(_bdr_bottom())
        fp = sec.footer.paragraphs[0]
        fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
        add_field(fp, "PAGE", "1")
        for run in fp.runs:
            run.font.size = Pt(9)
        if first_page_blank:
            sec.different_first_page_header_footer = True
            sec.first_page_header.paragraphs[0].text = ""
            sec.first_page_footer.paragraphs[0].text = ""

    def page_numbers(self, sec, fmt: str | None, start: int | None) -> None:
        """Format et premier numéro de page d'une section (w:pgNumType, placé avant w:cols)."""
        sp = sec._sectPr
        pg = sp.find(qn("w:pgNumType"))
        if pg is None:
            pg = _el("w:pgNumType")
            anchor = next((sp.find(qn(t)) for t in ("w:cols", "w:formProt", "w:vAlign", "w:noEndnote",
                                                     "w:titlePg", "w:textDirection", "w:bidi", "w:rtlGutter",
                                                     "w:docGrid") if sp.find(qn(t)) is not None), None)
            (anchor.addprevious(pg) if anchor is not None else sp.append(pg))
        for a in ("w:fmt", "w:start"):
            if pg.get(qn(a)) is not None:
                del pg.attrib[qn(a)]
        fmt = fmt or getattr(self, "_fmt", None)
        if fmt:
            pg.set(qn("w:fmt"), fmt)
            self._fmt = fmt
        if start is not None:
            pg.set(qn("w:start"), str(start))

    def new_section(self, landscape: bool | None = None, fmt: str | None = None, start: int | None = None,
                    page: bool = True):
        sec = self.d.add_section(WD_SECTION.NEW_PAGE if page else WD_SECTION.CONTINUOUS)
        sec.different_first_page_header_footer = False
        self.page_numbers(sec, fmt, start)
        if landscape is not None:
            w, h = (Cm(29.7), Cm(21)) if landscape else (Cm(21), Cm(29.7))
            sec.orientation = WD_ORIENT.LANDSCAPE if landscape else WD_ORIENT.PORTRAIT
            sec.page_width, sec.page_height = w, h
        return sec

    # ------------------------------------------------------------------ texte
    def runs(self, p, text: str, size: float | None = None, color: str | None = None, bold: bool | None = None,
             italic: bool | None = None) -> None:
        for part in INLINE.split(text):
            if not part:
                continue
            if part.startswith("**") and part.endswith("**") and len(part) > 4:
                r = p.add_run(fr(part[2:-2]))
                r.bold = True
            elif part.startswith("`") and part.endswith("`"):
                r = p.add_run(part[1:-1].replace(" ", NBSP) if len(part) < 40 else part[1:-1])
                r.font.name = "Consolas"
                r.font.size = Pt((size or self.size) - 1.5)
                r.font.color.rgb = RGBColor.from_string("1F3864")
            elif part.startswith("*") and part.endswith("*") and len(part) > 2:
                r = p.add_run(fr(part[1:-1]))
                r.italic = True
            else:
                r = p.add_run(fr(part))
            if size and not part.startswith("`"):
                r.font.size = Pt(size)
            if color:
                r.font.color.rgb = RGBColor.from_string(color)
            if bold is not None and not part.startswith("**"):
                r.bold = bold
            if italic is not None:
                r.italic = italic

    def p(self, text: str = "", style: str | None = None, align=None, size: float | None = None,
          color: str | None = None, bold: bool | None = None, italic: bool | None = None, keep: bool = False,
          before: float | None = None, after: float | None = None, indent: float | None = None):
        par = self.d.add_paragraph(style=style)
        if text:
            self.runs(par, text, size, color, bold, italic)
        f = par.paragraph_format
        if align is not None:
            f.alignment = align
        if keep:
            f.keep_with_next = True
        if before is not None:
            f.space_before = Pt(before)
        if after is not None:
            f.space_after = Pt(after)
        if indent is not None:
            f.left_indent = Cm(indent)
        return par

    def h1(self, text: str):
        return self.d.add_paragraph(fr(text), style="Heading 1")

    def h2(self, text: str):
        return self.d.add_paragraph(fr(text), style="Heading 2")

    def h3(self, text: str):
        return self.d.add_paragraph(fr(text), style="Heading 3")

    def title(self, text: str, size: float = 18, before: float = 0, after: float = 14):
        """Titre hors table des matières (pages préliminaires)."""
        return self.p(text, size=size, bold=True, color=NAVY, align=WD_ALIGN_PARAGRAPH.LEFT, before=before,
                      after=after, keep=True)

    def bullets(self, items: list[str], size: float | None = None) -> None:
        for it in items:
            self.p(it, style="List Bullet", size=size)

    def numbered(self, items: list[str], size: float | None = None, indent: float = 0.6) -> None:
        for i, it in enumerate(items, 1):
            par = self.p(f"{i}. {it}", size=size, align=WD_ALIGN_PARAGRAPH.LEFT, after=2, indent=indent)
            par.paragraph_format.first_line_indent = Cm(-0.5)

    def code(self, text: str, size: float = 8.5) -> None:
        lines = text.rstrip("\n").split("\n")
        for i, line in enumerate(lines):
            par = self.d.add_paragraph(style="Code")
            r = par.add_run(line if line else " ")
            if size != 8.5:
                r.font.size = Pt(size)
            if i == 0:
                par.paragraph_format.space_before = Pt(2)
            if i == len(lines) - 1:
                par.paragraph_format.space_after = Pt(8)
            if len(lines) <= 14:
                par.paragraph_format.keep_with_next = i < len(lines) - 1
                par.paragraph_format.keep_together = True

    def page_break(self) -> None:
        self.d.add_paragraph().add_run().add_break(WD_BREAK.PAGE)

    def field_par(self, instr: str, cached: str = "") -> None:
        add_field(self.d.add_paragraph(), instr, cached)

    # ------------------------------------------------------------------ figures et tableaux
    def F(self, key: str) -> int:
        return self.fig_keys.index(key) + 1

    def T(self, key: str) -> int:
        return self.tab_keys.index(key) + 1

    def caption(self, kind: str, n: int, text: str) -> None:
        par = self.d.add_paragraph(style="Caption")
        par.add_run(f"{kind} ")
        add_field(par, f"SEQ {kind} \\* ARABIC", str(n))
        self.runs(par, " – " + text)
        if kind == "Tableau":
            par.paragraph_format.keep_with_next = True
            par.paragraph_format.space_after = Pt(4)

    def figure(self, key: str, path: Path, text: str, width: float | None = None, max_h: float | None = None,
               px_per_cm: float | None = None) -> None:
        assert self.fig_keys[self.fig_done] == key, f"figure inattendue {key}, attendue {self.fig_keys[self.fig_done]}"
        self.fig_done += 1
        w_px, h_px = Image.open(path).size
        if width is None:
            width = min(self.TEXT_W, w_px / px_per_cm) if px_per_cm else self.TEXT_W
        if max_h and width * h_px / w_px > max_h:
            width = max_h * w_px / h_px
        par = self.d.add_paragraph()
        par.alignment = WD_ALIGN_PARAGRAPH.CENTER
        par.paragraph_format.keep_with_next = True
        par.paragraph_format.space_before, par.paragraph_format.space_after = Pt(4), Pt(0)
        par.paragraph_format.line_spacing = 1.0
        par.add_run().add_picture(str(path), width=Cm(width))
        self.caption("Figure", self.F(key), text)

    def table(self, key: str, text: str, headers: list[str], rows: list[list[str]], widths: list[float],
              size: float = 9.5, center_cols: tuple[int, ...] = (), header_fill: str = NAVY, zebra: bool = True,
              bold_first: bool = False) -> None:
        assert self.tab_keys[self.tab_done] == key, f"tableau inattendu {key}, attendu {self.tab_keys[self.tab_done]}"
        self.tab_done += 1
        self.caption("Tableau", self.T(key), text)
        self.grid(headers, rows, widths, size, center_cols, header_fill, zebra, bold_first)

    def grid(self, headers, rows, widths, size=9.5, center_cols=(), header_fill=NAVY, zebra=True, bold_first=False,
             borders: bool = True):
        t = self.d.add_table(rows=(1 if headers else 0) + len(rows), cols=len(widths))
        t.alignment = WD_TABLE_ALIGNMENT.CENTER
        t.autofit = False
        tblpr = t._tbl.tblPr
        tblpr.append(_el("w:tblLayout", **{"w:type": "fixed"}))
        mar = _el("w:tblCellMar")
        for side, v in (("top", 45), ("left", 85), ("bottom", 45), ("right", 85)):
            mar.append(_el(f"w:{side}", **{"w:w": v, "w:type": "dxa"}))
        tblpr.append(mar)
        b = _el("w:tblBorders")
        for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
            b.append(_el(f"w:{side}", **({"w:val": "single", "w:sz": 4, "w:space": 0, "w:color": RULE}
                                          if borders else {"w:val": "nil"})))
        tblpr.append(b)
        all_rows = ([headers] if headers else []) + rows
        for i, row in enumerate(all_rows):
            tr = t.rows[i]
            if i == 0 and headers:
                trpr = tr._tr.get_or_add_trPr()
                trpr.append(_el("w:tblHeader", **{"w:val": "true"}))
            tr._tr.get_or_add_trPr().append(_el("w:cantSplit", **{"w:val": "true"}))
            for j, (cell, w) in enumerate(zip(tr.cells, widths)):
                cell.width = Cm(w)
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                is_head = i == 0 and headers
                par = cell.paragraphs[0]
                parts = str(row[j]).split("\n")
                for k, txt in enumerate(parts):
                    cp = par if k == 0 else cell.add_paragraph()
                    cp.paragraph_format.space_after = Pt(1 if k < len(parts) - 1 else 0)
                    cp.paragraph_format.line_spacing = 1.0
                    cp.paragraph_format.alignment = (WD_ALIGN_PARAGRAPH.CENTER if j in center_cols or is_head
                                                     else WD_ALIGN_PARAGRAPH.LEFT)
                    self.runs(cp, txt, size=size, color="FFFFFF" if is_head else None,
                              bold=True if (is_head or (bold_first and j == 0)) else None)
                if is_head:
                    shade(cell._tc, header_fill)
                elif zebra and (i - (1 if headers else 0)) % 2 == 1:
                    shade(cell._tc, ZEBRA)
        self.d.add_paragraph().paragraph_format.space_after = Pt(2)
        return t

    def highlight_last(self) -> None:
        for r in self.d.paragraphs[-1].runs:
            r.font.highlight_color = WD_COLOR_INDEX.YELLOW

    def save(self, path: Path) -> None:
        missing_f = self.fig_keys[self.fig_done:]
        missing_t = self.tab_keys[self.tab_done:]
        assert not missing_f and not missing_t, f"non insérés : {missing_f} {missing_t}"
        self.d.save(str(path))


def _bdr_bottom():
    b = _el("w:pBdr")
    b.append(_el("w:bottom", **{"w:val": "single", "w:sz": 4, "w:space": 4, "w:color": RULE}))
    return b
