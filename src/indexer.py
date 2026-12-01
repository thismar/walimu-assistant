# Indexer: embed chunks, store them in Chroma, and retrieve with the licence gate at every step.
import hashlib, json, datetime as dt
from licence_gate import assert_indexable

EMBED_MODEL = "BAAI/bge-small-en-v1.5"
QUERY_PREFIX = "Represent this sentence for searching relevant passages: "
COLLECTION = "walimu_chunks"
META_KEYS = ["doc_id", "doc_title", "grade", "learning_area", "strand", "sub_strand", "section",
             "page", "source_version", "licence", "attribution", "corpus_profile", "n_tokens"]
_cache = {}


def get_model(name=EMBED_MODEL):
    if name not in _cache:
        from sentence_transformers import SentenceTransformer
        _cache[name] = SentenceTransformer(name)
    return _cache[name]


def embed_passages(texts, model_name=EMBED_MODEL, batch_size=32):
    return get_model(model_name).encode(texts, batch_size=batch_size, normalize_embeddings=True,
                                        show_progress_bar=False).tolist()


def embed_query(query, model_name=EMBED_MODEL):
    return get_model(model_name).encode([QUERY_PREFIX + query], normalize_embeddings=True,
                                        show_progress_bar=False)[0].tolist()


def _sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(65536), b""):
            h.update(block)
    return h.hexdigest()


def build_index(chunks, profile, persist_dir, register_df=None, model_name=EMBED_MODEL,
                chunks_file=None, manifest_path=None):
    import chromadb
    for c in chunks:                                   # gate check 1: index build
        assert_indexable(c["doc_id"], profile, register_df)
        if c["corpus_profile"] != profile:
            raise PermissionError(f"{c['chunk_id']}: chunk profile {c['corpus_profile']} != {profile}")
    client = chromadb.PersistentClient(path=persist_dir)
    try:
        client.delete_collection(COLLECTION)           # rebuild from scratch every time
    except Exception:
        pass
    col = client.create_collection(
        COLLECTION, metadata={"hnsw:space": "cosine", "corpus_profile": profile, "embed_model": model_name})
    for i in range(0, len(chunks), 64):
        batch = chunks[i:i + 64]
        col.add(ids=[c["chunk_id"] for c in batch],
                documents=[c["text"] for c in batch],
                embeddings=embed_passages([c["text"] for c in batch], model_name),
                metadatas=[{k: c[k] for k in META_KEYS} for c in batch])
    manifest = {"built_at": dt.datetime.now().isoformat(timespec="seconds"),
                "corpus_profile": profile, "embed_model": model_name, "n_chunks": col.count(),
                "doc_ids": sorted({c["doc_id"] for c in chunks}),
                "max_chunk_tokens": max(c["n_tokens"] for c in chunks),
                "chunks_file_sha256": _sha256(chunks_file) if chunks_file else None}
    if manifest_path:
        with open(manifest_path, "w") as f:
            json.dump(manifest, f, indent=2)
    return col, manifest


def load_index(persist_dir):
    import chromadb
    return chromadb.PersistentClient(path=persist_dir).get_collection(COLLECTION)


def retrieve(col, query, k, profile, register_df=None, where=None, model_name=EMBED_MODEL):
    # Returns (hits, dropped_chunk_ids). Hits whose document fails the gate are removed.
    if (col.metadata or {}).get("corpus_profile") != profile:      # gate check 2: wrong index
        raise PermissionError(f"index was built for profile {(col.metadata or {}).get('corpus_profile')!r}, "
                              f"not {profile!r}")
    n = min(max(k * 2, k + 3), col.count())                         # over-fetch, then filter
    res = col.query(query_embeddings=[embed_query(query, model_name)], n_results=n, where=where)
    hits, dropped = [], []
    for cid, dist, meta, doc in zip(res["ids"][0], res["distances"][0],
                                    res["metadatas"][0], res["documents"][0]):
        try:                                                        # gate check 3: every hit
            assert_indexable(meta["doc_id"], profile, register_df)
        except (PermissionError, ValueError):
            dropped.append(cid)
            continue
        hits.append({"chunk_id": cid, "score": round(1 - dist, 4), "text": doc, **meta})
    return hits[:k], dropped
