# Index: embedding, Chroma, retrieval, and the licence gate at build and query time.
import indexer
from _ctx import raises

NAME = "index and retrieval"


def run(ctx):
    col, manifest, chunks = ctx.index()
    model = indexer.get_model()
    qs = [("how do I regroup when adding 4-digit numbers", "SBX-001"),
          ("convert an improper fraction to a mixed fraction", "SBX-002"),
          ("find area by multiplying rows and columns", "SBX-003"),
          ("lines of symmetry of a rectangle", "SBX-004"),
          ("record data in a table using tally marks", "SBX-005")]
    top1 = top3 = 0
    for q, want in qs:
        hits, _ = indexer.retrieve(col, q, 3, "sandbox")
        ids = [h["doc_id"] for h in hits]
        top1 += ids[0] == want
        top3 += want in ids

    vec = indexer.embed_passages([chunks[0]["text"]])[0]
    r = col.query(query_embeddings=[vec], n_results=1)
    self_score, self_id = 1 - r["distances"][0][0], r["ids"][0][0]

    rogue_text = "rogue chunk about regrouping when adding 4-digit numbers"
    col.add(ids=["ROGUE-1"], documents=[rogue_text], embeddings=[indexer.embed_passages([rogue_text])[0]],
            metadatas=[{"doc_id": "DOC001", "corpus_profile": "sandbox"}])
    hits_r, dropped_r = indexer.retrieve(col, rogue_text, 3, "sandbox")
    col.delete(ids=["ROGUE-1"])

    bad = dict(chunks[0], doc_id="DOC001")
    reloaded = indexer.load_index(ctx.persist)
    return [
        ("25 chunks indexed", manifest["n_chunks"] == 25),
        ("metric check: chunk matches itself (score > 0.99)", self_id == chunks[0]["chunk_id"] and self_score > 0.99),
        ("top-1 correct on at least 4 of 5 queries", top1 >= 4),
        ("right topic within top-3 on all 5 queries", top3 == 5),
        ("chunks fit the model's input length", manifest["max_chunk_tokens"] < model.max_seq_length),
        ("rogue DOC001 chunk dropped at retrieval", "ROGUE-1" in dropped_r and all(h["doc_id"] != "DOC001" for h in hits_r)),
        ("sandbox index refused for production profile", raises(PermissionError, lambda: indexer.retrieve(col, "anything", 3, "production"))),
        ("build refuses a non-SBX document", raises(PermissionError, lambda: indexer.build_index([bad], "sandbox", ctx.persist + "_tmp"))),
        ("index reloads from disk", reloaded.count() == 25),
    ]
