"""Run the 200-case intelligence eval and print a scorecard.

  python -m tests.eval_intelligence.run_eval [--out DIR] [--only 1,3] [--ids 3.05,7.01]
Writes DIR/eval.json (every case and what happened) and DIR/scorecard.md. Needs no model, GPU or network: the routing code
is the app's own, the local model's replies are scripted (cases.py), and every file made is reopened and inspected.
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))


def run(only=None, ids=None, out_dir: Path | None = None, installed: Path | None = None, holdout: bool = False) -> dict:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    previous_disable = logging.root.manager.disable
    logging.disable(logging.WARNING)
    try:
        return _run(only, ids, out_dir, installed, holdout)
    finally:
        logging.disable(previous_disable)  # the unit tests that run after this one read log records


def _run(only, ids, out_dir, installed, holdout) -> dict:
    from tests.eval_intelligence import harness
    from tests.eval_intelligence.cases import CASES, CATEGORIES
    if holdout:
        from tests.eval_intelligence.holdout import HOLDOUT as CASES  # prompts the router was never tuned against
    CASES_BY_ID = {c["id"]: c for c in CASES}
    work = Path(tempfile.mkdtemp(prefix="eval_intel_"))
    fixtures = harness.make_fixtures(work / "fixtures")
    results = []
    started = time.perf_counter()
    for case in CASES:
        if only and case["cat"] not in only:
            continue
        if ids and case["id"] not in ids:
            continue
        t = time.perf_counter()
        case_dir = work / case["id"].replace(".", "_")
        (case_dir / "generated" / "documents").mkdir(parents=True, exist_ok=True)
        try:
            result = harness.run_case(case, case_dir, fixtures)
        except Exception as exc:  # a crash in the app's code is a failure of that case, not of the run
            result = {"id": case["id"], "cat": case["cat"], "prompt": case["prompt"], "label": "error",
                      "detail": f"{type(exc).__name__}: {exc}"[:300]}
        judged = harness.judge(case, result)
        judged["ms"] = round((time.perf_counter() - t) * 1000, 1)
        results.append(judged)
    if installed:
        # Installed-app parity: an installed case passes only when the installed build did the same right thing.
        seen = {r["id"]: r for r in json.loads(Path(installed).read_text(encoding="utf-8"))}
        for r in results:
            if CASES_BY_ID[r["id"]].get("installed"):
                got = seen.get(r["id"])
                r["installed"] = got
                if not got:
                    r["ok"] = False; r["problems"].append("not run on the installed build")
                elif not got["ok"]:
                    r["ok"] = False
                    r["problems"].append(f"installed build: routed to {got['label']} {'; '.join(got.get('problems', []))}".strip())
    by_cat = {}
    for r in results:
        c = by_cat.setdefault(r["cat"], {"name": CATEGORIES[r["cat"]], "passed": 0, "total": 0})
        c["total"] += 1
        c["passed"] += r["ok"]
    report = {"passed": sum(r["ok"] for r in results), "total": len(results), "seconds": round(time.perf_counter() - started, 1),
              "categories": by_cat, "results": results, "work": str(work)}
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)
        (out_dir / "eval.json").write_text(json.dumps(report, ensure_ascii=False, indent=1), encoding="utf-8")
        (out_dir / "scorecard.md").write_text(scorecard(report), encoding="utf-8")
    return report


def scorecard(report) -> str:
    lines = [f"# Intelligence eval: {report['passed']}/{report['total']} "
             f"({100 * report['passed'] / max(1, report['total']):.1f}%) in {report['seconds']} s", "",
             "| # | Category | Passed | Rate |", "|---|---|---|---|"]
    for cat, c in sorted(report["categories"].items()):
        lines.append(f"| {cat} | {c['name']} | {c['passed']}/{c['total']} | {100 * c['passed'] / c['total']:.0f}% |")
    lines += ["", "## Failures", ""]
    for r in report["results"]:
        if not r["ok"]:
            lines.append(f"- **{r['id']}** `{r['prompt'][:90]}` — " + "; ".join(r["problems"])[:400])
    return "\n".join(lines) + "\n"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="")
    ap.add_argument("--only", default="")
    ap.add_argument("--ids", default="")
    ap.add_argument("--installed", default="", help="results of installed_parity.mjs")
    ap.add_argument("--export-installed", default="", help="write the installed cases for installed_parity.mjs")
    ap.add_argument("--check", default="", help="inspect one file (used by installed_parity.mjs)")
    ap.add_argument("--checks", default="[]")
    ap.add_argument("--holdout", action="store_true", help="run the held-out prompts (holdout.py) instead of the 200 cases")
    a = ap.parse_args()
    if a.export_installed:
        from tests.eval_intelligence.cases import CASES
        # Checks that read what the scripted model wrote cannot apply to a real model's file.
        keep = ("no_md", "formulas", "total_formula", "chart", "glyphs", "name_has", "slides", "sheets_min")
        cases = [{"id": c["id"], "prompt": c["prompt"], "expect": c["expect"],
                  "checks": [k for k in c.get("checks", []) if k.split(":")[0] in keep]} for c in CASES if c.get("installed")]
        Path(a.export_installed).write_text(json.dumps(cases, ensure_ascii=False, indent=1), encoding="utf-8")
        print(len(cases), "installed cases")
        raise SystemExit(0)
    if a.check:
        from tests.eval_intelligence import harness
        problems = []
        for check in json.loads(a.checks):
            problem = harness.check_artifact(a.check, check, {"model": ""})
            if problem:
                problems.append(f"{check}: {problem}")
        print(json.dumps(problems, ensure_ascii=False))
        raise SystemExit(0)
    only = {int(x) for x in a.only.split(",") if x.strip()}
    ids = {x.strip() for x in a.ids.split(",") if x.strip()}
    rep = run(only or None, ids or None, Path(a.out) if a.out else None, Path(a.installed) if a.installed else None, a.holdout)
    print(scorecard(rep))
