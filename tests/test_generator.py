# Generator: output checks, code-built Sources/notice, repair step, backend guards.
import json, os, re
import generator, rag
from _ctx import BASE_REQUEST as base, WEAK_REQUEST, raises

NAME = "generator"


def _fake(text):
    return lambda p: {"text": text, "backend": "fake", "model": "fake-1", "latency_s": 0.0}


def run(ctx):
    col, _, _ = ctx.index()
    prep = rag.prepare(base, col, "sandbox")
    res = generator.generate_lesson_plan(prep, generator.stub_backend, "sandbox")
    good, srcs, raw = res["text"], res["sources"], res["raw_text"]
    B = generator.BANNERS["sandbox"]
    chk = lambda t, ev="ok": generator.check_output(t, 35, "sandbox", srcs, ev)

    def boom(p):
        raise AssertionError("backend must not be called")

    fake_remote = lambda p: boom(p)
    fake_remote.third_party = True
    no_ev = rag.prepare(dict(base, grade="7"), col, "sandbox")
    weak = rag.prepare(WEAK_REQUEST, col, "sandbox")
    res_w = generator.generate_lesson_plan(weak, generator.stub_backend, "sandbox")
    md, js = generator.save_result(res, ctx.tmp, "stub_test", repo_dir=ctx.repo_dir)

    # repair step
    bad = raw.replace("(S1)", "(S1a)", 1).replace("(S2)", "(S42)", 1)
    r_bad = generator.generate_lesson_plan(prep, _fake(bad.replace(B + "\n", "", 1).lstrip()), "sandbox")
    only_a = generator.generate_lesson_plan(prep, _fake(raw.replace("(S1)", "(S1a)", 1)), "sandbox")
    # echoed instruction
    leak = "**Evidence is weak: the excerpts may not match this topic. Label every curriculum-related statement.**"
    r_leak = generator.generate_lesson_plan(prep, _fake(raw.replace("## 1. Curriculum context", leak + "\n\n## 1. Curriculum context", 1)), "sandbox")

    return [
        ("stub plan passes every check", res["status"] == "generated" and chk(good) == {"errors": [], "warnings": []}),
        ("missing heading is an error", any("missing heading" in e for e in chk(good.replace("## 5. Learning resources\n", ""))["errors"])),
        ("wrong first line is an error", any("banner" in e for e in chk("Hello!\n" + good)["errors"])),
        ("unknown source tag (S9) is an error", any("S9" in e for e in chk(good + "\nSee (S9).")["errors"])),
        ("malformed citation (S1a) is an error in the checker", any("malformed" in e for e in chk(good + "\nSee (S1a).")["errors"])),
        ("timing mismatch is a warning", any("add up to" in w for w in chk(re.sub(r"\| Introduction \| \d+ minutes", "| Introduction | 50 minutes", good))["warnings"])),
        ("official-approval claim is an error", any("official" in e for e in chk(good + "\nThis plan is officially approved by KICD.")["errors"])),
        ("weak evidence without labels is a warning", any("weak" in w for w in chk(good.replace("Suggested pedagogical addition", "Note"), "weak")["warnings"])),
        ("weak request still generates", res_w["status"] == "generated" and res_w["evidence"] == "weak"),
        ("weak plan gets the code-built notice under the banner", "NOTICE: The curriculum excerpts match this topic only weakly" in res_w["text"].splitlines()[2]),
        ("ok plan has no weak notice", "NOTICE:" not in good),
        ("Sources section is built by code", "Curriculum excerpts retrieved" in good and "(cited in the plan)" in good),
        ("no-evidence request never calls the backend", generator.generate_lesson_plan(no_ev, boom, "sandbox")["status"] == "no_evidence"),
        ("third-party backend refused outside sandbox", raises(PermissionError, lambda: generator.generate_lesson_plan(prep, fake_remote, "production"))),
        ("profile/prompt mismatch refused", raises(ValueError, lambda: generator.generate_lesson_plan(prep, generator.stub_backend, "production"))),
        ("result files saved with metadata", os.path.exists(md) and "checks" in json.load(open(js))),
        ("repair: S1a rewritten to S1", not re.search(r"\bS\d+[a-z]\b", r_bad["text"])),
        ("repair: missing banner added", r_bad["text"].splitlines()[0] == B),
        ("repair: invented tag S42 is NOT repaired and stays an error", any("S42" in e for e in r_bad["checks"]["errors"]) and r_bad["status"] == "needs_review"),
        ("repair: repairs listed in warnings", sum(("rewritten" in w) or ("banner line was missing" in w) for w in r_bad["warnings"]) == 2),
        ("repair: raw errors recorded before repair", any("malformed" in e for e in r_bad["raw_errors"]) and any("banner" in e for e in r_bad["raw_errors"])),
        ("repair: raw_text left untouched", r_bad["raw_text"] != r_bad["text"] and "S1a" in r_bad["raw_text"]),
        ("repair: malformed-only plan becomes clean", only_a["checks"]["errors"] == [] and len(only_a["raw_errors"]) == 1),
        ("repair: clean plan needs no repair", res["repairs"] == [] and res["raw_errors"] == []),
        ("leak: echoed instruction removed from final text", "Label every curriculum-related" not in r_leak["text"]),
        ("leak: checker warns about it", any("repeated an instruction" in w for w in r_leak["checks"]["warnings"])),
    ]
