# Chunker: structure-based chunks, fixed schema, gate on every file, round trip.
import glob, os
import chunker

NAME = "chunker"


def run(ctx):
    paths = sorted(glob.glob(f"{ctx.repo_dir}/data/sandbox_corpus/SBX-*.txt"))
    chunks, blocked = chunker.build_chunks(paths, "sandbox")
    long_text = "\n\n".join(f"Paragraph {i}: " + " ".join(f"w{i}_{j}" for j in range(6)) for i in range(40))
    pieces = chunker.split_long(long_text, 200, 40)

    tmp = os.path.join(ctx.tmp, "gate_files"); os.makedirs(tmp, exist_ok=True)
    hdr = ("---\ndoc_id: {d}\ndoc_title: x\ngrade: Grade 4\nlearning_area: Mathematics\nstrand: Numbers\n"
           "sub_strand: Addition\nsource_version: v\nlicence: l\nattribution: a\n---\n[[PAGE 1]]\n## Outcomes\ntext\n")
    open(f"{tmp}/DOC001.txt", "w").write(hdr.format(d="DOC001"))      # real-looking ID, not approved
    open(f"{tmp}/SBX-999.txt", "w").write(hdr.format(d="SBX-998"))    # filename != doc_id
    c2, b2 = chunker.build_chunks([f"{tmp}/DOC001.txt", f"{tmp}/SBX-999.txt"], "sandbox")

    out = os.path.join(ctx.tmp, "chunks_roundtrip.jsonl")
    chunker.write_jsonl(chunks, out)
    back = chunker.read_jsonl(out)
    committed = chunker.read_jsonl(f"{ctx.repo_dir}/data/sandbox_chunks.jsonl")

    return [
        ("25 chunks from 5 docs, none blocked", len(chunks) == 25 and len({c['doc_id'] for c in chunks}) == 5 and not blocked),
        ("schema complete on every chunk", chunker.validate_chunks(chunks) == []),
        ("repeated footer removed everywhere", not any("Sandbox Mock Corpus" in c["text"] for c in chunks)),
        ("page numbers kept (1 and 2)", {c["page"] for c in chunks} == {1, 2}),
        ("context line at start of each chunk", all(c["text"].startswith("[Grade 4 Mathematics |") for c in chunks)),
        ("long section splits, stays under limit", len(pieces) > 1 and all(chunker.count_tokens(p) <= 200 for p in pieces)),
        ("overlap carried between pieces", pieces[0].split("\n\n")[-1] in pieces[1]),
        ("gate blocks DOC001 in sandbox", ("DOC001" in [d for d, _ in b2]) and not c2),
        ("filename/doc_id mismatch blocked", "SBX-998" in [d for d, _ in b2]),
        ("jsonl round trip identical", back == chunks),
        ("committed data/sandbox_chunks.jsonl matches the corpus", committed == chunks),
    ]
