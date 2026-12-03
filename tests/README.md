# Tests

Run from the repo root (in Colab: `!python tests/run_all.py`):

    python tests/run_all.py              # everything, about 1-2 minutes (builds a sandbox index in a temp folder)
    python tests/run_all.py --no-index   # licence gate and chunker only, seconds
    python tests/run_all.py generator    # only modules whose name contains "generator"

Needs: chromadb, sentence-transformers, tiktoken, pandas, python-docx, reportlab, pdfplumber, openpyxl.
Tests use the sandbox corpus and the offline stub backend. They never load Gemma and never write into the repo.
Exit code is 1 if any check fails. Run them before committing any change to `src/`.
