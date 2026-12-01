# Chunker: parse a document and split it into metadata-tagged chunks. Gate runs first.
import json, re
from pathlib import Path
from licence_gate import assert_indexable

SCHEMA = ["chunk_id", "doc_id", "doc_title", "grade", "learning_area", "strand", "sub_strand",
          "section", "page", "source_version", "licence", "attribution", "corpus_profile",
          "n_tokens", "text"]
REQUIRED_HEADER = ["doc_id", "doc_title", "grade", "learning_area", "strand", "sub_strand",
                   "source_version", "licence", "attribution"]
PAGE_RE = re.compile(r"^\[\[PAGE (\d+)\]\]\s*$")
DEFAULT_NOISE = [r"^Walimu Sandbox Mock Corpus"]

try:
    import tiktoken
    _enc = tiktoken.get_encoding("cl100k_base")
    def count_tokens(t):
        return len(_enc.encode(t))
except Exception:                      # no tokenizer available: rough estimate
    def count_tokens(t):
        return int(len(t.split()) * 1.3) + 1


def parse_document(path):
    lines = Path(path).read_text(encoding="utf-8").splitlines()
    if not lines or lines[0].strip() != "---":
        raise ValueError(f"{path}: missing metadata header")
    meta, i = {}, 1
    while i < len(lines) and lines[i].strip() != "---":
        if ": " in lines[i]:
            k, v = lines[i].split(": ", 1)
            meta[k.strip()] = v.strip()
        i += 1
    if i >= len(lines):
        raise ValueError(f"{path}: metadata header never closed")
    missing = [k for k in REQUIRED_HEADER if not meta.get(k)]
    if missing:
        raise ValueError(f"{path}: header missing {missing}")
    pages, cur, buf = [], None, []
    for line in lines[i + 1:]:
        m = PAGE_RE.match(line)
        if m:
            if cur is not None:
                pages.append((cur, buf))
            cur, buf = int(m.group(1)), []
        elif cur is not None:
            buf.append(line)
    if cur is not None:
        pages.append((cur, buf))
    if not pages:
        raise ValueError(f"{path}: no [[PAGE n]] markers")
    return meta, pages


def strip_repeated_lines(pages, noise_patterns=()):
    # Remove known noise patterns, plus any short non-heading line repeated on every page.
    removed = set()
    if len(pages) >= 2:
        sets = [set(l.strip() for l in b
                    if l.strip() and len(l.strip()) <= 120 and not l.startswith("#"))
                for _, b in pages]
        removed = set.intersection(*sets)
    pats = [re.compile(p) for p in noise_patterns]
    out = []
    for n, b in pages:
        kept = [l for l in b if l.strip() not in removed and not any(p.search(l) for p in pats)]
        out.append((n, kept))
    return out, removed


def split_sections(lines):
    sections, title, buf = [], "Overview", []
    for l in lines:
        if l.startswith("## "):
            if "\n".join(buf).strip():
                sections.append((title, "\n".join(buf).strip()))
            title, buf = l[3:].strip(), []
        else:
            buf.append(l)
    if "\n".join(buf).strip():
        sections.append((title, "\n".join(buf).strip()))
    return sections


def _window_words(text, max_tokens, overlap):
    words = text.split()
    ratio = max(count_tokens(text) / max(len(words), 1), 0.1)
    win = max(1, int(max_tokens / ratio * 0.9))
    step = max(1, win - int(overlap / ratio))
    out, s = [], 0
    while True:
        out.append(" ".join(words[s:s + win]))
        if s + win >= len(words):
            break
        s += step
    return out


def split_long(text, max_tokens=700, overlap=100):
    if count_tokens(text) <= max_tokens:
        return [text]
    units = []
    for p in [p for p in re.split(r"\n\s*\n", text) if p.strip()]:
        units.extend([p] if count_tokens(p) <= max_tokens else _window_words(p, max_tokens, overlap))
    chunks, cur = [], []
    for u in units:
        if cur and count_tokens("\n\n".join(cur + [u])) > max_tokens:
            chunks.append("\n\n".join(cur))
            carry = []
            for prev in reversed(cur):
                if count_tokens("\n\n".join([prev] + carry)) <= overlap:
                    carry.insert(0, prev)
                else:
                    break
            cur = carry if count_tokens("\n\n".join(carry + [u])) <= max_tokens else []
        cur.append(u)
    if cur:
        chunks.append("\n\n".join(cur))
    return chunks


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", s.lower()).strip("-")


def build_chunks(paths, profile, register_df=None, max_tokens=700, overlap=100,
                 noise_patterns=DEFAULT_NOISE):
    # Returns (chunks, blocked). Blocked documents are never chunked.
    chunks, blocked = [], []
    for path in paths:
        meta, pages = parse_document(path)
        did = meta["doc_id"]
        if Path(path).stem != did:
            blocked.append((did, f"filename {Path(path).name} does not match doc_id"))
            continue
        try:
            assert_indexable(did, profile, register_df)
        except (PermissionError, ValueError) as e:
            blocked.append((did, str(e)))
            continue
        pages, _ = strip_repeated_lines(pages, noise_patterns)
        for page, lines in pages:
            for sec, body in split_sections(lines):
                prefix = (f"[{meta['grade']} {meta['learning_area']} | "
                          f"{meta['strand']} > {meta['sub_strand']} | {sec}]")
                for k, piece in enumerate(split_long(body, max_tokens, overlap)):
                    text = prefix + "\n" + piece
                    chunks.append({
                        "chunk_id": f"{did}-p{page}-{_slug(sec)}-{k}",
                        "doc_id": did, "doc_title": meta["doc_title"],
                        "grade": meta["grade"], "learning_area": meta["learning_area"],
                        "strand": meta["strand"], "sub_strand": meta["sub_strand"],
                        "section": sec, "page": page,
                        "source_version": meta["source_version"], "licence": meta["licence"],
                        "attribution": meta["attribution"], "corpus_profile": profile,
                        "n_tokens": count_tokens(text), "text": text})
    ids = [c["chunk_id"] for c in chunks]
    if len(ids) != len(set(ids)):
        raise ValueError("duplicate chunk_id produced")
    return chunks, blocked


def validate_chunks(chunks):
    problems = []
    for c in chunks:
        for k in SCHEMA:
            if k not in c or c[k] in ("", None):
                problems.append((c.get("chunk_id", "?"), f"missing or empty {k}"))
    return problems


def write_jsonl(chunks, path):
    with open(path, "w", encoding="utf-8") as f:
        for c in chunks:
            f.write(json.dumps(c, ensure_ascii=False) + "\n")


def read_jsonl(path):
    with open(path, encoding="utf-8") as f:
        return [json.loads(l) for l in f if l.strip()]
