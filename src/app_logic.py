# App logic for Walimu-Assistant: one function turns a form into a plan, checks and files.
# No Gradio in here, so it can be tested without a browser.
import os, re, datetime as dt
import generator, exporter
from rag import BANNERS

TOPIC_EXAMPLES = [
    "Adding 4-digit numbers with regrouping",
    "Fractions of a whole",
    "Area of rectangles and squares",
    "Plane figures",
    "Collecting and presenting data",
]
STATUS_TEXT = {
    "invalid": "Please fix the entries below and try again.",
    "no_evidence": "No matching curriculum content was found, so no plan was generated.",
}


def _inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    return path == folder or path.startswith(folder + os.sep)


def _sources_md(sources, cited_text):
    cited = set(re.findall(r"\bS\d+\b", cited_text or ""))
    if not sources:
        return "_No sources._"
    lines = ["| Tag | Document | Page | Section | Used in plan | Licence |", "|---|---|---|---|---|---|"]
    for s in sources:
        lines.append(f"| {s['tag']} | {s['doc_title']} [{s['doc_id']}] | {s.get('page', '')} | "
                     f"{s.get('section', '')} | {'cited' if s['tag'] in cited else 'retrieved, not cited'} | "
                     f"{s.get('licence', '')} |")
    return "\n".join(lines)


def _checks_md(res):
    out = []
    c = res.get("checks", {"errors": [], "warnings": []})
    for e in c["errors"]:
        out.append(f"- **Check failed:** {e}")
    for w in list(res.get("warnings", [])) + list(c["warnings"]):
        out.append(f"- {w}")
    if res.get("evidence") == "weak" and not any("eak" in w and "evidence" in w for w in res.get("warnings", [])):
        out.append("- Weak curriculum evidence: treat the whole plan as suggestions.")
    return "\n".join(out) if out else "- All automatic checks passed. A teacher must still review the plan."


def run_request(form, prepare_fn, backend, profile, out_dir, repo_dir=None):
    """Returns a dict the UI can show: status, message, plan_md, sources_md, checks_md, docx, pdf."""
    blank = {"status": "", "message": "", "plan_md": "", "sources_md": "", "checks_md": "", "docx": None, "pdf": None}
    if profile != "sandbox" and repo_dir and _inside(out_dir, repo_dir):
        raise PermissionError("non-sandbox output must not be written inside the repository")
    req = {"topic": form.get("topic", ""), "grade": form.get("grade", ""),
           "learning_area": form.get("learning_area", ""), "duration_minutes": form.get("duration_minutes", ""),
           "learner_context": form.get("learner_context", ""), "resources": form.get("resources", ""),
           "extra_instructions": form.get("extra_instructions", "")}
    prep = prepare_fn(req)
    if prep["status"] != "ready":
        errs = "\n".join(f"- {e}" for e in prep.get("errors", []))
        return {**blank, "status": prep["status"], "message": f"{STATUS_TEXT.get(prep['status'], 'Not generated.')}\n\n{errs}"}
    try:
        res = generator.generate_lesson_plan(prep, backend, profile)
    except PermissionError as e:
        return {**blank, "status": "blocked", "message": f"Blocked by a safety rule: {e}"}
    except Exception as e:                      # model or runtime failure: show a short message, no traceback
        return {**blank, "status": "error", "message": f"The model run failed ({type(e).__name__}). Try again or switch backend."}
    name = "plan_" + dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    docx_path, pdf_path = exporter.export_plan(res, out_dir, name)
    msg = {"generated": "Draft ready. Review it before use.",
           "needs_review": "Draft ready, but some automatic checks failed. Read the checks box before use."}[res["status"]]
    if res.get("evidence") == "weak":
        msg = ("Weak curriculum evidence: the sources do not clearly cover this topic. "
               "Treat this whole draft as suggestions, not curriculum-based content.")
    return {"status": res["status"], "message": msg, "plan_md": res["text"],
            "sources_md": _sources_md(res["sources"], res["raw_text"]), "checks_md": _checks_md(res),
            "docx": docx_path, "pdf": pdf_path}
