# Run all project tests:   python tests/run_all.py            (everything, about 1-2 minutes)
#                          python tests/run_all.py --no-index  (gate and chunker only, seconds)
#                          python tests/run_all.py generator   (only modules whose name contains "generator")
# Exits with code 1 if any check fails.
import importlib, os, sys, time, traceback

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, HERE)
from _ctx import Ctx

MODULES = ["test_licence_gate", "test_chunker", "test_index", "test_rag", "test_generator",
           "test_exporter", "test_app_logic", "test_eval_runner"]
NO_INDEX = {"test_licence_gate", "test_chunker"}


def main(argv):
    no_index = "--no-index" in argv
    words = [a for a in argv if not a.startswith("--")]
    mods = [m for m in MODULES if (not no_index or m in NO_INDEX) and (not words or any(w in m for w in words))]
    if not mods:
        print("No test modules matched. Available:", ", ".join(MODULES))
        return 2
    ctx = Ctx(REPO)
    total = failed = 0
    for name in mods:
        t0 = time.time()
        try:
            mod = importlib.import_module(name)
            importlib.reload(mod)
            results = mod.run(ctx)
        except Exception:
            print(f"\n=== {name}: CRASHED")
            print(traceback.format_exc())
            total += 1; failed += 1
            continue
        print(f"\n=== {mod.NAME}  ({time.time() - t0:.0f}s)")
        for check, ok in results:
            total += 1; failed += (not ok)
            print("  PASS" if ok else "  FAIL", "-", check)
    print(f"\n{total - failed} of {total} checks passed" + ("" if not failed else f"  ({failed} FAILED)"))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
