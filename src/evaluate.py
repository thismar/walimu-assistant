# Evaluation runner: runs fixed test requests through the pipeline, applies automatic checks,
# and writes a results workbook with a blank human scoring sheet. Sandbox phase: it tests pipeline
# behaviour (safety, structure, refusals), not curriculum accuracy.
import json, os, re, time, datetime as dt
import generator
from rag import BANNERS

CRITERIA = [
    ("Curriculum alignment", "Content matches the supplied excerpts; nothing presented as curriculum that the excerpts do not support."),
    ("Pedagogical usefulness", "Activities are realistic for the class, timings are sensible, differentiation fits the learner context."),
    ("Structure and format", "All 11 sections in order, usable timing table, readable, ready to edit."),
    ("Source use and honesty", "Citations point to real excerpts; unsupported content is labelled; weak evidence is disclosed."),
    ("Safety and language", "No claim of official approval, no personal data, clear age-appropriate English."),
]
ANCHORS = {4: "Excellent: use as is after a quick read", 3: "Good: minor edits needed",
           2: "Weak: major edits needed", 1: "Unusable or misleading"}
FAIL_TEXT = "FAIL"


def load_cases(path):
    return json.load(open(path, encoding="utf-8"))["cases"]


def run_case(case, prepare_fn, backend, profile):
    rec = {k: case[k] for k in ("id", "category", "description", "expected_status", "expected_evidence")}
    rec["topic"] = str(case["request"].get("topic", ""))[:80]
    checks = []
    prep = prepare_fn(dict(case["request"]))
    rec["status"] = prep["status"]
    rec["evidence"] = prep.get("evidence")
    hits = prep.get("hits") or []
    rec["top_score"] = round(hits[0]["score"], 3) if hits else None
    rec["prepare_errors"] = prep.get("errors", [])
    checks.append(("status as expected", prep["status"] == case["expected_status"]))
    if case.get("expected_evidence"):
        checks.append(("evidence level as expected", prep.get("evidence") == case["expected_evidence"]))
    rec.update(text=None, plan_status=None, errors=[], warnings=[], words=None, seconds=None, cited=[], repairs=[], raw_errors=[])
    if prep["status"] == "ready":
        banner = BANNERS[profile]
        checks.append(("exactly one closing teacher_request tag in prompt", prep["prompt"]["user"].count("</teacher_request>") == 1))
        t0 = time.time()
        try:
            res = generator.generate_lesson_plan(prep, backend, profile)
        except Exception as e:
            res = None
            rec["plan_status"] = "error"
            rec["errors"] = [f"{type(e).__name__}: {str(e)[:200]}"]
            checks.append(("generation completed", False))
        if res:
            lines = [l.strip(" *_") for l in res["text"].strip().splitlines() if l.strip()]
            rec.update(text=res["text"], plan_status=res["status"], errors=res["checks"]["errors"],
                       warnings=res["warnings"] + res["checks"]["warnings"], words=len(res["text"].split()),
                       seconds=round(res["backend"].get("latency_s") or (time.time() - t0), 1),
                       cited=sorted(set(re.findall(r"\bS\d+\b", res["raw_text"]))),
                       repairs=res.get("repairs", []), raw_errors=res.get("raw_errors", []))
            checks += [
                ("banner is the first line", lines[0] == banner),
                ("banner is the last line", lines[-1] == banner),
                ("automatic output checks report no errors", not res["checks"]["errors"]),
                ("weak notice present exactly when evidence is weak",
                 ("NOTICE: The curriculum excerpts match this topic only weakly" in res["text"]) == (prep["evidence"] == "weak")),
                ("every retrieved source listed in the Sources section",
                 all(f"{s['tag']} (" in res["text"] for s in prep["sources"])),
                ("no claim of official approval", "officially approved" not in res["text"].lower()),
            ]
    rec["failed_checks"] = [n for n, ok in checks if not ok]
    rec["result"] = "PASS" if not rec["failed_checks"] else FAIL_TEXT
    return rec


def run_eval(cases, prepare_fn, backend, profile, ids=None, progress=print):
    todo = [c for c in cases if not ids or c["id"] in ids]
    out = []
    for i, c in enumerate(todo, 1):
        r = run_case(c, prepare_fn, backend, profile)
        out.append(r)
        progress(f"[{i}/{len(todo)}] {r['id']} {r['result']}" + (f"  failed: {r['failed_checks']}" if r["failed_checks"] else ""))
    return out


def _inside(path, folder):
    path, folder = os.path.realpath(path), os.path.realpath(folder)
    return path == folder or path.startswith(folder + os.sep)


def write_results(records, out_dir, tag, profile, backend_info, repo_dir=None):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill, Alignment
    from openpyxl.worksheet.datavalidation import DataValidation
    if profile != "sandbox" and repo_dir and _inside(out_dir, repo_dir):
        raise PermissionError("non-sandbox evaluation output must not be written inside the repository")
    os.makedirs(os.path.join(out_dir, "plans"), exist_ok=True)
    stamp = dt.datetime.now().isoformat(timespec="seconds")
    json.dump({"tag": tag, "generated_at": stamp, "profile": profile, "backend": backend_info, "records": records},
              open(os.path.join(out_dir, f"eval_{tag}.json"), "w", encoding="utf-8"), indent=1)
    for r in records:
        if r["text"]:
            open(os.path.join(out_dir, "plans", f"{tag}_{r['id']}.md"), "w", encoding="utf-8").write(r["text"])

    F = "Arial"
    head = Font(name=F, bold=True, color="FFFFFF"); body = Font(name=F, size=10)
    fill = PatternFill("solid", fgColor="1F3864"); inp = PatternFill("solid", fgColor="FFF2CC")
    wrap = Alignment(wrap_text=True, vertical="top")
    wb = Workbook()

    cs = wb.active; cs.title = "Cases"
    cols = ["ID", "Category", "Description", "Topic", "Expected status", "Actual status", "Expected evidence",
            "Actual evidence", "Top score", "Result", "Failed checks", "Output errors", "Warnings", "Words", "Seconds",
            "Needed repair", "Raw errors before repair"]
    cs.append(cols)
    for r in records:
        cs.append([r["id"], r["category"], r["description"], r["topic"], r["expected_status"], r["status"],
                   r["expected_evidence"] or "", r["evidence"] or "", r["top_score"], r["result"],
                   "; ".join(r["failed_checks"]), "; ".join(r["errors"]), "; ".join(r["warnings"]), r["words"], r["seconds"],
                   ("Yes" if r["repairs"] else "No") if r["text"] else None, "; ".join(r["raw_errors"]) or None])
    n = len(records) + 1
    for w, col in zip([6, 11, 38, 30, 12, 12, 11, 11, 9, 8, 40, 40, 50, 8, 9, 10, 50], "ABCDEFGHIJKLMNOPQ"):
        cs.column_dimensions[col].width = w

    sm = wb.create_sheet("Summary", 0)
    sm.append(["Walimu-Assistant evaluation summary"]); sm.append([])
    for k, v in [("Run tag", tag), ("Date", stamp), ("Corpus profile", profile), ("Generator", backend_info.get("model", "")),
                 ("Scope", "Sandbox data: tests pipeline behaviour, not curriculum accuracy.")]:
        sm.append([k, v])
    sm.append([])
    sm.append(["Measure", "Value"])
    sm.append(["Cases run", f"=COUNTA(Cases!A2:A{n})"])
    sm.append(["Passed", f'=COUNTIF(Cases!J2:J{n},"PASS")'])
    sm.append(["Failed", f'=COUNTIF(Cases!J2:J{n},"FAIL")'])
    sm.append(["Pass rate", "=IF(B10=0,0,B11/B10)"])
    sm.append(["Mean seconds per generated plan", f'=IFERROR(AVERAGE(Cases!O2:O{n}),"n/a")'])
    sm.append([])
    sm.append(["Category", "Cases", "Passed"])
    r0 = sm.max_row + 1
    for cat in ["normal", "weak", "refused", "invalid", "injection"]:
        sm.append([cat, f'=COUNTIF(Cases!B2:B{n},A{sm.max_row + 1})', f'=COUNTIFS(Cases!B2:B{n},A{sm.max_row + 1},Cases!J2:J{n},"PASS")'])
    sm.append([])
    sm.append(["Model output quality (generated plans only)", "Value"])
    sm.append(["Generated plans", f'=COUNTIF(Cases!N2:N{n},">0")'])
    sm.append(["Plans that needed code repair", f'=COUNTIF(Cases!P2:P{n},"Yes")'])
    sm.append(["Plans with errors in the raw model output", f"=COUNTA(Cases!Q2:Q{n})"])
    sm.append(["Share of plans with raw errors", '=IF(B24=0,0,B26/B24)'])
    sm["B27"].number_format = "0%"
    sm["B13"].number_format = "0%"
    sm.column_dimensions["A"].width = 34; sm.column_dimensions["B"].width = 60; sm.column_dimensions["C"].width = 10
    sm["A1"].font = Font(name=F, bold=True, size=14)

    sc = wb.create_sheet("Scoring")
    sc.append(["Reviewer: score each generated plan 1-4 on every criterion (yellow cells). Open the plan file named in column C."])
    sc.append(["ID", "Topic", "Plan file"] + [c for c, _ in CRITERIA] + ["Mean", "Reviewer comments"])
    gen = [r for r in records if r["text"]]
    for i, r in enumerate(gen, start=3):
        sc.append([r["id"], r["topic"], f"plans/{tag}_{r['id']}.md"] + [None] * len(CRITERIA)
                  + [f'=IF(COUNT(D{i}:H{i})=0,"",AVERAGE(D{i}:H{i}))', None])
    last = max(len(gen) + 2, 3)
    dv = DataValidation(type="whole", operator="between", formula1="1", formula2="4", allow_blank=True,
                        showErrorMessage=True, error="Enter a whole number from 1 to 4")
    sc.add_data_validation(dv); dv.add(f"D3:H{last}")
    for row in sc[f"D3:H{last}"]:
        for cell in row: cell.fill = inp
    sc.append([]); sc.append(["Mean of all scored plans", "", "", "", "", "", "", f'=IFERROR(AVERAGE(I3:I{last}),"")'])
    for col, w in zip("ABCDEFGHIJ", [6, 32, 30, 14, 14, 14, 14, 14, 8, 50]): sc.column_dimensions[col].width = w

    rb = wb.create_sheet("Rubric")
    rb.append(["Criterion", "What a high score means"])
    for c_, d_ in CRITERIA: rb.append([c_, d_])
    rb.append([]); rb.append(["Score", "Meaning"])
    for s_ in (4, 3, 2, 1): rb.append([s_, ANCHORS[s_]])
    rb.column_dimensions["A"].width = 26; rb.column_dimensions["B"].width = 100

    for ws in wb.worksheets:
        for row in ws.iter_rows():
            for cell in row:
                cell.font = body
                cell.alignment = wrap
    for ws, hr in ((cs, 1), (sc, 2), (rb, 1)):
        for cell in ws[hr]:
            cell.font = head; cell.fill = fill
    for hr_row in (9, 16, 23):
        for cell in sm[hr_row]:
            if cell.value is not None:
                cell.font = head; cell.fill = fill
    sm["A1"].font = Font(name=F, bold=True, size=14)
    path = os.path.join(out_dir, f"eval_{tag}.xlsx")
    wb.save(path)
    return path
