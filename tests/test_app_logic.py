# App logic: form -> plan, refusal and error messages, no files when nothing is generated.
import os
import generator, rag, app_logic
from _ctx import raises

NAME = "app logic"


def run(ctx):
    col, _, _ = ctx.index()
    prepare_fn = lambda req: rag.prepare(req, col, "sandbox")
    form = dict(topic="Adding 4-digit numbers with regrouping", grade="Grade 4", learning_area="Mathematics",
                duration_minutes="35", learner_context="Class of 40", resources="", extra_instructions="")
    out = os.path.join(ctx.tmp, "app_out")
    ok = app_logic.run_request(form, prepare_fn, generator.stub_backend, "sandbox", out)
    weak = app_logic.run_request(dict(form, topic="parts of a whole"), prepare_fn, generator.stub_backend, "sandbox", out)
    empty = app_logic.run_request(dict(form, topic=" "), prepare_fn, generator.stub_backend, "sandbox", out)
    off = app_logic.run_request(dict(form, topic="Photosynthesis"), prepare_fn, generator.stub_backend, "sandbox", out)
    boom = lambda p: (_ for _ in ()).throw(RuntimeError("CUDA out of memory"))
    err = app_logic.run_request(form, prepare_fn, boom, "sandbox", out)
    return [
        ("valid request gives a plan with the banner first", ok["status"] in ("generated", "needs_review") and ok["plan_md"].startswith("SANDBOX DATA")),
        ("DOCX and PDF files are created", ok["docx"] and ok["pdf"] and os.path.getsize(ok["docx"]) > 5000 and os.path.getsize(ok["pdf"]) > 5000),
        ("sources table marks cited and retrieved-not-cited", "cited" in ok["sources_md"] and "SBX-001" in ok["sources_md"]),
        ("checks box is never empty", len(ok["checks_md"]) > 10),
        ("weak evidence gives the strong status message", "Weak curriculum evidence" in weak["message"]),
        ("weak warning appears once in the checks box", weak["checks_md"].lower().count("weak curriculum evidence") <= 1),
        ("empty topic: message, no files", empty["status"] == "invalid" and empty["docx"] is None and "topic" in empty["message"].lower()),
        ("off-topic request: refused, no plan, no files", off["status"] == "no_evidence" and off["plan_md"] == "" and off["docx"] is None),
        ("model crash: short message, no traceback text", err["status"] == "error" and "RuntimeError" in err["message"] and "CUDA" not in err["message"]),
        ("production output inside the repo is refused", raises(PermissionError, lambda: app_logic.run_request(form, prepare_fn, generator.stub_backend, "production", os.path.join(ctx.repo_dir, "x"), repo_dir=ctx.repo_dir))),
    ]
