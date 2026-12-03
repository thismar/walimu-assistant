# Exporter: DOCX and PDF keep the banner, headings, tables, source IDs and the weak notice.
import os
import generator, exporter, rag
from _ctx import BASE_REQUEST as base, WEAK_REQUEST

NAME = "exporter (DOCX/PDF)"


def run(ctx):
    col, _, _ = ctx.index()
    out = []
    for label, req in (("ok plan", base), ("weak plan", WEAK_REQUEST)):
        prep = rag.prepare(req, col, "sandbox")
        res = generator.generate_lesson_plan(prep, generator.stub_backend, "sandbox")
        d, p = exporter.export_plan(res, ctx.tmp, "t_" + label.split()[0])
        for name, ok in exporter.verify_export(d, p, res["text"], "sandbox", res["sources"]):
            out.append((f"{label}: {name}", ok))
        out.append((f"{label}: both files are non-trivial", os.path.getsize(d) > 1000 and os.path.getsize(p) > 1000))
        if label == "weak plan":
            import pdfplumber
            with pdfplumber.open(p) as pdf:
                txt = pdf.pages[0].extract_text() or ""
            out.append(("weak plan: PDF shows the weak-evidence notice", "NOTICE: The curriculum excerpts match" in txt))
    parsed = exporter.parse_blocks("## 1. A\nText with **bold**\n| a | b |\n| :--- | :--- |\n| 1 | 2 |\n* item\n")
    out.append(("parser: heading, paragraph, table (separator skipped), bullet",
                [b["type"] for b in parsed] == ["heading", "para", "table", "bullet"] and len(parsed[2]["rows"]) == 2))
    return out
