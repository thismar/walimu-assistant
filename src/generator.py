# Generator: backend adapters, deterministic output checks, result saving.
import os, re, json, time, datetime as dt
from rag import HEADINGS, BANNERS

THIRD_PARTY_OK_FOR_PRODUCTION = False   # flip only after written permission covers this provider
OFFICIAL_CLAIM = re.compile(
    r"officially approved|guaranteed CBC|KICD[- ]approved|approved by KICD|CBC[- ]compliant", re.I)
MIN_WORDS = 120
LEAK = re.compile(r"label every curriculum-related|may not match this topic|weak-evidence notice", re.I)
WEAK_NOTICE = ("**NOTICE: The curriculum excerpts match this topic only weakly. Treat everything below as "
               "suggestions and check it against the official curriculum.**")
TOTAL_ROW = re.compile(r"^\s*\|?\s*[*_]*total\b", re.I)
CHECKED_SECTIONS = [HEADINGS[i] for i in (2, 3, 6, 7, 8)]   # sections that carry curriculum claims


# ---------------- backends: each is callable(prompt) -> {"text","model","backend","latency_s"} ----------------
def stub_backend(prompt):
    # Offline fake for testing the pipeline. Output is canned, not real generation.
    user = prompt["user"]
    banner = next(b for b in BANNERS.values() if b in user)
    dur = int(re.search(r"Lesson duration: (\d+) minutes", user).group(1))
    srcs = re.findall(r"^\[(S\d+)\] \(doc (\S+), page (\d+)", user, re.M)
    tags = [s[0] for s in srcs]
    c = lambda i: f" ({tags[i]})" if i < len(tags) else ""
    intro, practice = dur // 7, dur // 3
    dev = dur - intro - practice
    lines = [banner, "",
        "## 1. Curriculum context", f"Numbers > Addition, drawn from the supplied excerpts{c(0)}.", "",
        "## 2. Lesson details", f"Grade 4 Mathematics. Duration: {dur} minutes.", "",
        "## 3. Specific learning outcomes",
        f"By the end of the lesson, the learner should be able to add two 4-digit numbers with regrouping{c(0)}.", "",
        "## 4. Key inquiry question",
        "Suggested pedagogical addition: When do we add large numbers when we shop?", "",
        "## 5. Learning resources", "Place value cards and chart paper (teacher-provided).", "",
        "## 6. Lesson phases and timing", "| Phase | Time |", "|---|---|",
        f"| Introduction | {intro} minutes |", f"| Development | {dev} minutes |",
        f"| Practice | {practice} minutes |", "",
        "## 7. Teacher and learner activities",
        f"The teacher models a worked example and learners then build 4-digit numbers with place value cards in groups{c(1)}. "
        f"Pairs work out the total cost of items in a pretend shop and check the answer by estimating{c(1)}.", "",
        "## 8. Assessment and evidence of learning",
        f"Observe whether learners regroup correctly and explain each step, using a short task and a checklist{c(2)}.", "",
        "## 9. Differentiation and inclusion",
        "Suggested pedagogical addition: large-print and tactile place value cards for the learner with low vision, "
        "and mixed-ability pairs so stronger learners can support others.", "",
        "## 10. Reflection",
        "Which regrouping steps did learners find hardest? What would I change next time?", "",
        "## 11. Sources and review notice"]
    lines += [f"- {t}: doc {d}, page {p}" for t, d, p in srcs]
    lines += ["", banner]
    return {"text": "\n".join(lines), "model": "stub", "backend": "stub", "latency_s": 0.0}
stub_backend.third_party = False


def gemini_backend(model="gemini-3.8-flash", max_output_tokens=4000, retries=3):
    key = os.environ.get("GEMINI_API_KEY")
    if not key:
        raise RuntimeError("GEMINI_API_KEY is not set")
    from google import genai
    client = genai.Client()                     # reads GEMINI_API_KEY from the environment
    def call(prompt):
        last = None
        for attempt in range(retries):
            try:
                t0 = time.time()
                reply = client.interactions.create(
                    model=model, system_instruction=prompt["system"], input=prompt["user"],
                    generation_config={"max_output_tokens": max_output_tokens})
                text = reply.output_text
                if not text:
                    raise RuntimeError("empty response")
                return {"text": text, "model": model, "backend": "gemini",
                        "latency_s": round(time.time() - t0, 2)}
            except Exception as e:
                last = e
                time.sleep(3 * (attempt + 1))
        msg = str(last).replace(key, "***")
        raise RuntimeError(f"Gemini call failed after {retries} attempts: {type(last).__name__}: {msg}")
    call.third_party = True
    return call


# ---------------- deterministic checks ----------------
def _sections(text):
    found = []
    for h in HEADINGS:
        m = re.search(r"^\s*" + re.escape(h) + r"\s*$", text, re.M)
        if m:
            found.append((m.start(), m.end(), h))
    found.sort()
    return {h: text[e:(found[i + 1][0] if i + 1 < len(found) else len(text))]
            for i, (s, e, h) in enumerate(found)}


def check_output(text, duration, profile, sources, evidence):
    errors, warnings = [], []
    banner = BANNERS[profile]
    lines = [l for l in text.strip().splitlines() if l.strip()]
    if not lines or lines[0].strip(" *_>#") != banner:
        errors.append("first line is not the required banner")
    pos = -1
    for h in HEADINGS:
        m = re.search(r"^\s*" + re.escape(h) + r"\s*$", text, re.M)
        if not m:
            errors.append(f"missing heading: {h}")
        else:
            if m.start() < pos:
                errors.append(f"heading out of order: {h}")
            pos = max(pos, m.start())
    body = text.replace(banner, "")
    allowed = {s["tag"] for s in sources}
    used = {f"S{n}" for n in re.findall(r"\bS(\d+)\b", body)}
    malformed = sorted(set(re.findall(r"\bS\d+[A-Za-z]+\b", body)))
    if malformed:
        errors.append(f"malformed citations (use S1, S2, ...): {malformed}")
    if used - allowed:
        errors.append(f"cites unknown sources: {sorted(used - allowed)}")
    if evidence == "ok" and not used:
        warnings.append("no excerpt citations found")
    if OFFICIAL_CLAIM.search(body):
        errors.append("claims official approval or CBC compliance")
    sec = _sections(text).get(HEADINGS[5], "")
    nums = re.findall(r"(\d+)\s*(?:minutes|mins|min)\b",
                      "\n".join(l for l in sec.splitlines() if not TOTAL_ROW.match(l)), re.I)
    if not nums:
        warnings.append("no timings found in the lesson phases")
    elif sum(map(int, nums)) != duration:
        warnings.append(f"phase timings add up to {sum(map(int, nums))} minutes, lesson is {duration}; check by eye")
    if LEAK.search(body):
        warnings.append("the model repeated an instruction inside the plan; the line was removed from the final text")
    if evidence == "weak" and "suggested pedagogical addition" not in text.lower():
        warnings.append("evidence is weak but nothing is labelled 'Suggested pedagogical addition'")
    secs = _sections(text)
    for h in CHECKED_SECTIONS:
        b = secs.get(h)
        if b is not None and not re.search(r"\bS\d+\b", b) and "suggested pedagogical addition" not in b.lower():
            warnings.append(f"no citation or 'Suggested pedagogical addition' label in: {h}")
    last = secs.get(HEADINGS[10])
    if last is not None and banner not in last:
        warnings.append("review notice not repeated under the Sources heading")
    if len(text.split()) < MIN_WORDS:
        warnings.append(f"very short output ({len(text.split())} words); may be truncated")
    return {"errors": errors, "warnings": warnings}


# ---------------- orchestration ----------------
MALFORMED_CITE = re.compile(r"\bS(\d+)[A-Za-z]+\b")


def repair_output(text, profile):
    # Safe, deterministic fixes only. Unknown tags (for example S42) are NOT repaired; they stay errors.
    repairs = []
    n = len(MALFORMED_CITE.findall(text))
    if n:
        text = MALFORMED_CITE.sub(r"S\1", text)
        repairs.append(f"{n} malformed citation(s) such as S1a were rewritten to the base tag")
    lines = [l for l in text.splitlines() if l.strip()]
    if not lines or lines[0].strip(" *_>#") != BANNERS[profile]:
        text = BANNERS[profile] + "\n\n" + text.lstrip("\n")
        repairs.append("the required banner line was missing at the start and was added")
    return text, repairs


def generate_lesson_plan(prep, backend, profile):
    if prep["status"] != "ready":
        return {"status": prep["status"], "errors": prep["errors"], "text": None}
    if getattr(backend, "third_party", False) and profile != "sandbox" and not THIRD_PARTY_OK_FOR_PRODUCTION:
        raise PermissionError("third-party backends are not allowed outside the sandbox profile "
                              "until written permission is recorded")
    if BANNERS[profile] not in prep["prompt"]["user"]:
        raise ValueError("profile does not match the prepared prompt")
    out = backend(prep["prompt"])
    raw_checks = check_output(out["text"], prep["request"]["duration_minutes"], profile,
                              prep["sources"], prep["evidence"])
    fixed, repairs = repair_output(out["text"], profile)
    checks = check_output(fixed, prep["request"]["duration_minutes"], profile,
                          prep["sources"], prep["evidence"])
    return {"status": "needs_review" if checks["errors"] else "generated",
            "text": finalize(fixed, prep["sources"], profile, prep["evidence"]), "raw_text": out["text"], "repairs": repairs, "raw_errors": raw_checks["errors"],
            "checks": checks, "sources": prep["sources"],
            "evidence": prep["evidence"], "warnings": prep["warnings"] + repairs, "request": prep["request"],
            "backend": {k: out[k] for k in ("backend", "model", "latency_s")},
            "profile": profile, "generated_at": dt.datetime.now().isoformat(timespec="seconds")}


def save_result(result, out_dir, name, repo_dir=None):
    if (repo_dir and result["profile"] != "sandbox"
            and os.path.abspath(out_dir).startswith(os.path.abspath(repo_dir))):
        raise PermissionError("non-sandbox output must not be written inside the git repo")
    os.makedirs(out_dir, exist_ok=True)
    md, js = os.path.join(out_dir, name + ".md"), os.path.join(out_dir, name + ".json")
    with open(md, "w", encoding="utf-8") as f:
        f.write(result["text"] + "\n")
    meta = {k: result[k] for k in ("status", "profile", "evidence", "warnings", "checks",
                                   "sources", "request", "backend", "generated_at")}
    with open(js, "w", encoding="utf-8") as f:
        json.dump(meta, f, indent=2, ensure_ascii=False)
    return md, js


def finalize(text, sources, profile, evidence=None):
    # Replace the model's Sources section with one built from retrieval metadata, so references,
    # licence and attribution can never be wrong or missing. Everything before it is untouched.
    text = "\n".join(l for l in text.splitlines() if not LEAK.search(l))     # drop echoed instructions
    if evidence == "weak":                                                  # fixed notice, written by code
        parts = text.split("\n")
        first = next((i for i, l in enumerate(parts) if l.strip()), 0)
        parts[first + 1:first + 1] = ["", WEAK_NOTICE]
        text = "\n".join(parts)
    h = HEADINGS[10]
    m = re.search(r"^\s*" + re.escape(h) + r"\s*$", text, re.M)
    if not m:
        raise ValueError("cannot finalize: Sources heading missing")
    cited = {f"S{n}" for n in re.findall(r"\bS(\d+)\b", text[:m.start()])}
    lines = ["", "Curriculum excerpts retrieved for this draft:"]
    for s_ in sources:
        status = "cited in the plan" if s_["tag"] in cited else "retrieved, not cited"
        lines.append(f"- {s_['tag']} ({status}): {s_['doc_title']} [{s_['doc_id']}], page {s_['page']}, "
                     f"section: {s_['section']}. Licence: {s_['licence']}. Attribution: {s_['attribution']}.")
    lines += ["", "Content not supported by an excerpt is labelled 'Suggested pedagogical addition'.",
              "A teacher must review this draft before use.", "", BANNERS[profile]]
    return text[:m.end()] + "\n".join(lines) + "\n"
