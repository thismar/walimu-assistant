# Licence gate: the only code allowed to say whether a document may be indexed.
import pandas as pd

REGISTER_SHEET = "Source Licence Register"
VALID_STATUS = {"Approved", "Pending", "Rejected"}
VALID_PERM = {"Yes", "No", "Unclear", "Not Applicable"}
PERM_COLS = ["Download Allowed?", "AI/RAG Indexing Allowed?",
             "Adaptation Allowed?", "Redistribution Allowed?"]
EVIDENCE_COL = "Permission Evidence / Licence URL"
SANDBOX_PREFIX = "SBX-"


def load_register(path):
    df = pd.read_excel(path, sheet_name=REGISTER_SHEET, dtype=str).fillna("")
    df.columns = [str(c).strip() for c in df.columns]
    return df.apply(lambda s: s.str.strip())


def validate_register(df):
    # Returns a list of (doc_id, problem). Run before trusting the register.
    issues = []
    unnamed = [c for c in df.columns if c.startswith("Unnamed")]
    for _, r in df.iterrows():
        did = r.get("Document ID", "?")
        if r.get("Review Status", "") not in VALID_STATUS:
            issues.append((did, f"invalid Review Status {r.get('Review Status', '')!r} (row may be shifted)"))
        if any(r[c] for c in unnamed):
            issues.append((did, "value in an unnamed column (row may be shifted)"))
        for c in PERM_COLS:
            if r.get(c, "") and r[c] not in VALID_PERM:
                issues.append((did, f"invalid value {r[c]!r} in {c}"))
        if r.get("Review Status") == "Approved":
            if not r.get(EVIDENCE_COL):
                issues.append((did, "Approved but no permission evidence recorded"))
            if r.get("AI/RAG Indexing Allowed?") != "Yes":
                issues.append((did, "Approved but AI/RAG Indexing Allowed is not Yes"))
    return issues


def is_indexable(row):
    return (row.get("Review Status") == "Approved"
            and row.get("AI/RAG Indexing Allowed?") == "Yes"
            and bool(row.get(EVIDENCE_COL)))


def indexable_doc_ids(df):
    return [r["Document ID"] for _, r in df.iterrows() if is_indexable(r)]


def assert_indexable(doc_id, profile, register_df=None):
    # Call at index build time AND at retrieval time.
    # sandbox: only SBX- mock documents. production: only register-approved documents.
    if profile == "sandbox":
        if not doc_id.startswith(SANDBOX_PREFIX):
            raise PermissionError(f"{doc_id}: only {SANDBOX_PREFIX} documents are allowed in the sandbox profile")
        return True
    if profile == "production":
        if doc_id.startswith(SANDBOX_PREFIX):
            raise PermissionError(f"{doc_id}: sandbox documents are not allowed in production")
        if register_df is None:
            raise ValueError("production profile requires the register")
        if doc_id not in indexable_doc_ids(register_df):
            raise PermissionError(f"{doc_id} is not approved for AI/RAG indexing in the register")
        return True
    raise ValueError(f"unknown profile {profile!r}")
