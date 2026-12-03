# Licence gate: sandbox allows only SBX- documents; production needs register approval plus evidence.
import pandas as pd
import licence_gate as lg

NAME = "licence gate"


def run(ctx):
    fake = pd.DataFrame([
        {"Document ID": "DOC900", "Review Status": "Approved", "AI/RAG Indexing Allowed?": "Yes",
         "Permission Evidence / Licence URL": "email from publisher, 2026-12-01"},
        {"Document ID": "DOC901", "Review Status": "Pending", "AI/RAG Indexing Allowed?": "Unclear",
         "Permission Evidence / Licence URL": ""},
        {"Document ID": "DOC902", "Review Status": "Approved", "AI/RAG Indexing Allowed?": "Yes",
         "Permission Evidence / Licence URL": ""},
    ])

    def passes(fn):
        try:
            fn()
            return True
        except Exception:
            return False

    return [
        ("sandbox allows SBX doc", passes(lambda: lg.assert_indexable("SBX-001", "sandbox"))),
        ("sandbox refuses real doc", not passes(lambda: lg.assert_indexable("DOC900", "sandbox"))),
        ("production allows approved doc with evidence", passes(lambda: lg.assert_indexable("DOC900", "production", fake))),
        ("production refuses pending doc", not passes(lambda: lg.assert_indexable("DOC901", "production", fake))),
        ("production refuses approved doc without evidence", not passes(lambda: lg.assert_indexable("DOC902", "production", fake))),
        ("production refuses SBX doc", not passes(lambda: lg.assert_indexable("SBX-001", "production", fake))),
        ("production refuses everything with an empty register", not passes(lambda: lg.assert_indexable("DOC900", "production", pd.DataFrame()))),
    ]
