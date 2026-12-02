# Exporter: turn a finalized lesson plan (markdown subset) into an editable DOCX and a PDF.
import os, re, datetime as dt
from xml.sax.saxutils import escape
from rag import BANNERS, HEADINGS

TABLE_SEP = re.compile(r"^:?-{2,}:?$")
BULLET = re.compile(r"^(\s*)[*\-•]\s+(.*)$")
NUMBERED = re.compile(r"^(\s*)(\d+)[.)]\s+(.*)$")
HEADING = re.compile(r"^(#{1,4})\s+(.*?)\s*#*\s*$")
BASIS = re.compile(r"^[*_]*basis\s*:", re.I)
INLINE = re.compile(r"(\*\*[^*]+?\*\*|__[^_]+?__|\*[^*\s][^*]*?\*)")


def _plain(s):
    # models sometimes write LaTeX-style maths; strip the markers so Word/PDF show clean text
    s = s.replace("\\times", "×").replace("\\div", "÷").replace("\\cdot", "·")
    return re.sub(r"\$(.+?)\$", r"\1", s)


def parse_blocks(text):
    lines, blocks, i = text.splitlines(), [], 0
    while i < len(lines):
        s = lines[i].strip()
        if not s or re.fullmatch(r"[-*_]{3,}", s):
            i += 1
            continue
        m = HEADING.match(s)
        if m:
            blocks.append({"type": "heading", "level": len(m.group(1)), "text": _plain(m.group(2))})
            i += 1
            continue
        if s.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].strip().startswith("|"):
                cells = [_plain(c.strip()) for c in lines[i].strip().strip("|").split("|")]
                if not (cells and all(TABLE_SEP.match(c) for c in cells)):
                    rows.append(cells)
                i += 1
            width = max(len(r) for r in rows)
            blocks.append({"type": "table", "rows": [r + [""] * (width - len(r)) for r in rows]})
            continue
        b = BULLET.match(lines[i])
        if b:
            blocks.append({"type": "bullet", "level": 1 if len(b.group(1)) >= 2 else 0, "text": _plain(b.group(2))})
            i += 1
            continue
        n = NUMBERED.match(lines[i])
        if n:
            blocks.append({"type": "numbered", "n": n.group(2), "text": _plain(n.group(3))})
            i += 1
            continue
        blocks.append({"type": "basis" if BASIS.match(s) else "para", "text": _plain(s)})
        i += 1
    return blocks


def inline_runs(s):
    out = []
    for part in INLINE.split(s):
        if not part:
            continue
        if (part.startswith("**") and part.endswith("**") and len(part) > 4) or \
           (part.startswith("__") and part.endswith("__") and len(part) > 4):
            out.append((part[2:-2], True, False))
        elif part.startswith("*") and part.endswith("*") and len(part) > 2:
            out.append((part[1:-1], False, True))
        else:
            out.append((part, False, False))
    return out


def _body_blocks(text, profile):
    blocks = parse_blocks(text)
    if blocks and blocks[0]["type"] == "para" and blocks[0]["text"].strip(" *_") == BANNERS[profile]:
        blocks = blocks[1:]          # the banner is shown in the page header instead
    return blocks


# ------------------------------- DOCX -------------------------------
def export_docx(text, path, meta, profile):
    from docx import Document
    from docx.shared import Pt, Cm, RGBColor
    from docx.enum.text import WD_ALIGN_PARAGRAPH
    from docx.oxml import OxmlElement
    from docx.oxml.ns import qn

    def shade(el_pr, fill):
        shd = OxmlElement("w:shd")
        shd.set(qn("w:val"), "clear"); shd.set(qn("w:color"), "auto"); shd.set(qn("w:fill"), fill)
        el_pr.append(shd)

    def field(run, code):
        for kind, txt in (("begin", None), (None, code), ("end", None)):
            if kind:
                el = OxmlElement("w:fldChar"); el.set(qn("w:fldCharType"), kind)
            else:
                el = OxmlElement("w:instrText"); el.set(qn("xml:space"), "preserve"); el.text = txt
            run._r.append(el)

    def add_runs(par, s, size=None, color=None, italic=False):
        for t, b, it in inline_runs(s):
            r = par.add_run(t)
            r.bold = b or None
            r.italic = (it or italic) or None
            if size: r.font.size = Pt(size)
            if color: r.font.color.rgb = RGBColor(*color)

    doc = Document()
    sec = doc.sections[0]
    sec.page_width, sec.page_height = Cm(21), Cm(29.7)
    for side in ("left_margin", "right_margin"): setattr(sec, side, Cm(2.0))
    sec.top_margin, sec.bottom_margin = Cm(2.4), Cm(2.0)
    normal = doc.styles["Normal"]
    normal.font.name = "Calibri"; normal.font.size = Pt(11)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), "Calibri")
    normal.paragraph_format.space_after = Pt(4)

    # header: review banner on every page; footer: page x of y
    hp = sec.header.paragraphs[0]
    hp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = hp.add_run(BANNERS[profile]); r.bold = True; r.font.size = Pt(9); r.font.color.rgb = RGBColor(0x7F, 0x30, 0x00)
    shade(hp._p.get_or_add_pPr(), "FFF2CC")
    fp = sec.footer.paragraphs[0]
    fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = fp.add_run("Walimu-Assistant draft · Page "); r.font.size = Pt(9)
    r = fp.add_run(); r.font.size = Pt(9); field(r, "PAGE")
    r = fp.add_run(" of "); r.font.size = Pt(9)
    r = fp.add_run(); r.font.size = Pt(9); field(r, "NUMPAGES")

    doc.add_paragraph(meta["title"], style="Title")
    sp = doc.add_paragraph()
    add_runs(sp, meta["subtitle"], size=10, color=(0x59, 0x59, 0x59))

    for b in _body_blocks(text, profile):
        t = b["type"]
        if t == "heading":
            doc.add_paragraph(b["text"], style=f"Heading {max(1, min(b['level'] - 1, 3))}")
        elif t == "para":
            add_runs(doc.add_paragraph(), b["text"])
        elif t == "basis":
            add_runs(doc.add_paragraph(), b["text"], size=9, color=(0x59, 0x59, 0x59), italic=True)
        elif t == "bullet":
            add_runs(doc.add_paragraph(style="List Bullet 2" if b["level"] else "List Bullet"), b["text"])
        elif t == "numbered":
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.9); p.paragraph_format.first_line_indent = Cm(-0.6)
            add_runs(p, f"{b['n']}.  " + b["text"])
        elif t == "table":
            rows = b["rows"]
            tbl = doc.add_table(rows=len(rows), cols=len(rows[0]))
            tbl.style = "Table Grid"
            for ri, row in enumerate(rows):
                for ci, cell_text in enumerate(row):
                    cell = tbl.cell(ri, ci)
                    par = cell.paragraphs[0]
                    par.paragraph_format.space_after = Pt(2)
                    if ri == 0:
                        par.paragraph_format.keep_with_next = True
                        r = par.add_run(cell_text.replace("**", "")); r.bold = True
                        shade(cell._tc.get_or_add_tcPr(), "D9E2F3")
                    else:
                        add_runs(par, cell_text)
            trPr = tbl.rows[0]._tr.get_or_add_trPr()
            th = OxmlElement("w:tblHeader"); th.set(qn("w:val"), "true"); trPr.append(th)
            doc.add_paragraph().paragraph_format.space_after = Pt(2)

    cp = doc.core_properties
    cp.title = meta["title"]; cp.author = "Walimu-Assistant (AI-generated draft)"
    cp.subject = "Lesson plan draft for teacher review"
    cp.keywords = f"corpus_profile={profile}; model={meta.get('model', '')}"
    cp.comments = BANNERS[profile]
    doc.save(path)
    return path


# ------------------------------- PDF -------------------------------
_FONT_DIRS = ["/usr/share/fonts/truetype/dejavu/", "/usr/share/fonts/dejavu/"]


def _register_fonts():
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont
    for d in _FONT_DIRS:
        files = {n: os.path.join(d, f) for n, f in
                 [("DejaVu", "DejaVuSans.ttf"), ("DejaVu-B", "DejaVuSans-Bold.ttf"),
                  ("DejaVu-I", "DejaVuSans-Oblique.ttf"), ("DejaVu-BI", "DejaVuSans-BoldOblique.ttf")]}
        if all(os.path.exists(p) for p in files.values()):
            for n, p in files.items():
                pdfmetrics.registerFont(TTFont(n, p))
            pdfmetrics.registerFontFamily("DejaVu", normal="DejaVu", bold="DejaVu-B",
                                          italic="DejaVu-I", boldItalic="DejaVu-BI")
            return "DejaVu", "DejaVu-B", "DejaVu-I", True
    return "Helvetica", "Helvetica-Bold", "Helvetica-Oblique", False


def export_pdf(text, path, meta, profile):
    from reportlab.lib.pagesizes import A4
    from reportlab.lib.units import cm
    from reportlab.lib import colors
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.pdfgen import canvas as rl_canvas
    from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, KeepTogether

    base, bold, ital, unicode_ok = _register_fonts()
    fix = (lambda s: s) if unicode_ok else (lambda s: s.encode("latin-1", "replace").decode("latin-1"))

    def markup(s):
        out = []
        for t, b, it in inline_runs(fix(s)):
            t = escape(t)
            if b: t = f"<b>{t}</b>"
            if it: t = f"<i>{t}</i>"
            out.append(t)
        return "".join(out)

    S = {
        "title": ParagraphStyle("t", fontName=bold, fontSize=18, leading=22, spaceAfter=4),
        "sub": ParagraphStyle("s", fontName=base, fontSize=9, leading=12, textColor=colors.HexColor("#595959"), spaceAfter=10),
        "h": ParagraphStyle("h", fontName=bold, fontSize=12.5, leading=16, spaceBefore=10, spaceAfter=4,
                            textColor=colors.HexColor("#1F3864"), keepWithNext=1),
        "p": ParagraphStyle("p", fontName=base, fontSize=10, leading=14, spaceAfter=3),
        "b": ParagraphStyle("b", fontName=base, fontSize=10, leading=14, leftIndent=16, bulletIndent=5, spaceAfter=2),
        "b2": ParagraphStyle("b2", fontName=base, fontSize=10, leading=14, leftIndent=32, bulletIndent=21, spaceAfter=2),
        "n": ParagraphStyle("n", fontName=base, fontSize=10, leading=14, leftIndent=18, bulletIndent=2, spaceAfter=2),
        "basis": ParagraphStyle("ba", fontName=ital, fontSize=8.5, leading=11, textColor=colors.HexColor("#595959"), spaceAfter=4),
        "cell": ParagraphStyle("c", fontName=base, fontSize=9, leading=12),
        "cellh": ParagraphStyle("ch", fontName=bold, fontSize=9, leading=12),
    }
    W = A4[0] - 4 * cm
    story = [Paragraph(markup(meta["title"]), S["title"]), Paragraph(markup(meta["subtitle"]), S["sub"])]
    blocks_ = _body_blocks(text, profile)
    S["h_nokeep"] = ParagraphStyle("hn", parent=S["h"], keepWithNext=0)
    for bi, b in enumerate(blocks_):
        t = b["type"]
        if t == "heading":
            nxt = blocks_[bi + 1]["type"] if bi + 1 < len(blocks_) else ""
            story.append(Paragraph(markup(b["text"]), S["h_nokeep" if nxt == "table" else "h"]))
        elif t == "para":
            story.append(Paragraph(markup(b["text"]), S["p"]))
        elif t == "basis":
            story.append(Paragraph(markup(b["text"]), S["basis"]))
        elif t == "bullet":
            story.append(Paragraph(markup(b["text"]), S["b2" if b["level"] else "b"], bulletText="•" if unicode_ok else "-"))
        elif t == "numbered":
            story.append(Paragraph(markup(b["text"]), S["n"], bulletText=f"{b['n']}."))
        elif t == "table":
            rows = b["rows"]
            lens = [max(len(r[c]) for r in rows) for c in range(len(rows[0]))]
            weights = [min(max(l, 8), 60) for l in lens]
            widths = [W * w / sum(weights) for w in weights]
            data = [[Paragraph(markup(c.replace("**", "")), S["cellh" if ri == 0 else "cell"]) for c in r]
                    for ri, r in enumerate(rows)]
            tb = Table(data, colWidths=widths, repeatRows=1)
            tb.setStyle(TableStyle([("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#8C8C8C")),
                                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#D9E2F3")),
                                    ("VALIGN", (0, 0), (-1, -1), "TOP"),
                                    ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]))
            story += [tb, Spacer(1, 6)]

    banner = fix(BANNERS[profile])

    class Numbered(rl_canvas.Canvas):
        def __init__(self, *a, **k):
            super().__init__(*a, **k); self._saved = []
        def showPage(self):
            self._saved.append(dict(self.__dict__)); self._startPage()
        def save(self):
            total = len(self._saved)
            for st in self._saved:
                self.__dict__.update(st)
                self.setFont(base, 8); self.setFillColor(colors.HexColor("#595959"))
                self.drawCentredString(A4[0] / 2, 1.1 * cm, f"Walimu-Assistant draft · Page {self._pageNumber} of {total}")
                super().showPage()
            super().save()

    def header(c, d):
        c.saveState()
        c.setFillColor(colors.HexColor("#FFF2CC"))
        c.rect(2 * cm, A4[1] - 1.7 * cm, W, 0.7 * cm, stroke=0, fill=1)
        c.setFillColor(colors.HexColor("#7F3000")); c.setFont(bold, 7.5)
        c.drawCentredString(A4[0] / 2, A4[1] - 1.42 * cm, banner)
        c.restoreState()

    doc = SimpleDocTemplate(path, pagesize=A4, leftMargin=2 * cm, rightMargin=2 * cm, topMargin=2.4 * cm,
                            bottomMargin=2 * cm, title=meta["title"], author="Walimu-Assistant (AI-generated draft)",
                            subject="Lesson plan draft for teacher review")
    doc.build(story, onFirstPage=header, onLaterPages=header, canvasmaker=Numbered)
    return path


# ------------------------------- driver and verification -------------------------------
def export_plan(result, out_dir, name):
    if not result.get("text"):
        raise ValueError("nothing to export: result has no text")
    os.makedirs(out_dir, exist_ok=True)
    req, profile = result["request"], result["profile"]
    meta = {"title": f"Lesson plan: {req['topic']}",
            "subtitle": (f"{req['grade']} {req['learning_area']} · {req['duration_minutes']} minutes · "
                         f"Corpus profile: {profile} · Generated {result['generated_at'][:10]} by Walimu-Assistant "
                         f"({result['backend']['model']})"),
            "model": result["backend"]["model"]}
    d = export_docx(result["text"], os.path.join(out_dir, name + ".docx"), meta, profile)
    p = export_pdf(result["text"], os.path.join(out_dir, name + ".pdf"), meta, profile)
    return d, p


def verify_export(docx_path, pdf_path, text, profile, sources):
    # Returns a list of (check name, passed). Confirms the review warning and source references survived.
    from docx import Document
    import pdfplumber
    banner = BANNERS[profile]
    blocks = _body_blocks(text, profile)
    n_tables = sum(b["type"] == "table" for b in blocks)
    doc = Document(docx_path)
    hdr = " ".join(p.text for p in doc.sections[0].header.paragraphs)
    body = "\n".join(p.text for p in doc.paragraphs)
    heads = [p.text for p in doc.paragraphs if p.style.name.startswith("Heading")]
    with pdfplumber.open(pdf_path) as pdf:
        pages = [(pg.extract_text() or '') for pg in pdf.pages]
    alltext = "\n".join(pages)
    ids = sorted({s["doc_id"] for s in sources})
    return [
        ("DOCX header carries the review banner", banner in hdr),
        ("DOCX has all 11 section headings", [h.strip() for h in heads if re.match(r"^\d+\.", h)] ==
         [h[3:] for h in HEADINGS]),
        ("DOCX tables match the plan", len(doc.tables) == n_tables),
        ("DOCX keeps every source document ID", all(i in body for i in ids)),
        ("DOCX has no stray markdown markers", "**" not in body and "##" not in body),
        ("PDF shows the banner on every page", all(banner[:40] in pg for pg in pages)),
        ("PDF has all 11 section headings", all(h[3:] in alltext for h in HEADINGS)),
        ("PDF keeps every source document ID", all(i in alltext for i in ids)),
        ("PDF has no stray markdown markers", "**" not in alltext and "##" not in alltext),
        ("PDF pages numbered 'Page x of y'", f"of {len(pages)}" in alltext),
    ]
