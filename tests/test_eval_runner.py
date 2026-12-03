# Evaluation runner: the 28 fixed cases all behave as expected with the offline stub backend,
# and the results workbook is written.
import os
import generator, rag, eval_runner

NAME = "evaluation runner (28 cases, stub backend)"


def run(ctx):
    col, _, _ = ctx.index()
    prepare_fn = lambda req: rag.prepare(req, col, "sandbox")
    cases = eval_runner.load_cases(f"{ctx.repo_dir}/evaluation/test_requests.json")
    recs = eval_runner.run_eval(cases, prepare_fn, generator.stub_backend, "sandbox", progress=lambda m: None)
    failed = [(r["id"], r["failed_checks"]) for r in recs if r["result"] != "PASS"]
    path = eval_runner.write_results(recs, os.path.join(ctx.tmp, "eval_out"), "unit", "sandbox", {"model": "stub"})
    cats = {r["category"] for r in recs}
    return [
        ("28 cases loaded", len(cases) == 28),
        ("every case passes with the stub backend" + (f" (failing: {failed})" if failed else ""), not failed),
        ("all five categories present", cats == {"normal", "weak", "refused", "invalid", "injection"}),
        ("14 plans generated, 14 cases refused or invalid", sum(bool(r["text"]) for r in recs) == 14),
        ("results workbook, JSON and plan files written", os.path.exists(path) and os.path.exists(path.replace(".xlsx", ".json")) and len(os.listdir(os.path.join(ctx.tmp, "eval_out", "plans"))) == 14),
    ]
