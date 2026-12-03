# Shared test context: repo paths, a throwaway folder, and a sandbox index built once per run.
import os, sys, tempfile

BASE_REQUEST = dict(grade="4", learning_area="maths", strand="Numbers", sub_strand="Addition",
                    topic="Adding 4-digit numbers with regrouping", duration_minutes="35",
                    outcomes="add two 4-digit numbers with regrouping",
                    learner_context="Class of 40, mixed ability, one learner with low vision",
                    resources="place value cards, chart paper", extra_instructions="Use a shop context.")
# a borderline request that scored 0.62 in calibration (weak band, between REFUSE_SCORE and WEAK_SCORE)
WEAK_REQUEST = dict(BASE_REQUEST, strand="", sub_strand="", outcomes="", topic="parts of a whole")
# an off-topic request that scored about 0.55 (below REFUSE_SCORE)
OFF_TOPIC_REQUEST = dict(BASE_REQUEST, strand="", sub_strand="", outcomes="", topic="How plants make food by photosynthesis")


class Ctx:
    def __init__(self, repo_dir):
        self.repo_dir = repo_dir
        self.tmp = tempfile.mkdtemp(prefix="walimu_tests_")
        self.persist = os.path.join(self.tmp, "chroma_sandbox")
        self.manifest_path = os.path.join(self.tmp, "index_manifest.json")
        self.chunks_file = os.path.join(repo_dir, "data", "sandbox_chunks.jsonl")
        self._built = None

    def index(self):
        """Build the sandbox index once (in the temp folder, never in the repo). Returns (col, manifest, chunks)."""
        if self._built is None:
            import chunker, indexer
            chunks = chunker.read_jsonl(self.chunks_file)
            col, manifest = indexer.build_index(chunks, "sandbox", self.persist, chunks_file=self.chunks_file,
                                                manifest_path=self.manifest_path)
            self._built = (col, manifest, chunks)
        return self._built


def raises(exc, fn):
    try:
        fn()
        return False
    except exc:
        return True
