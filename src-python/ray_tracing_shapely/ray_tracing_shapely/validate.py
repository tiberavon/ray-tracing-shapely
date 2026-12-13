"""
Python-specific module: validate -- run the release's validation on this machine, and report it
Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

===============================================================================
VALIDATE -- the validation tests and the documentation notebooks, one report
===============================================================================
A release is validated by two kinds of check: the tests marked ``validation``
(a designed optic against its book or its promise, within a tolerance) and the
documentation notebooks, each asserting its claims in a closing Checked
section. Both ship with the package, so a user can repeat a release's
validation on their own machine:

    pip install "ray-tracing-shapely[validation]"
    python -m ray_tracing_shapely.validate                  # everything; a report in ./validation_report/
    python -m ray_tracing_shapely.validate --no-tests       # the notebooks only (about a minute)
    python -m ray_tracing_shapely.validate --out DIR -k etendue
    python -m ray_tracing_shapely.validate --junit shard*.xml --notebooks-from nb/validation_report.json
                    # a report of a run made elsewhere: the release's test jobs and its notebook job

The report (``validation_report.md`` and ``.json``) lists each test (passed or
failed, its time, the failure's message) and each notebook claim (its value,
reference and tolerance), with the package's version, the Python and the
platform. The exit status is 0 only when everything passed.

The tests run through pytest on the installed package; each notebook runs from
a copy in the report's folder, through ``ray_tracing_shapely.validation``, and the
copy keeps its outputs: the notebook as it ran, for the documentation. A
notebook's claims are read from ``_<notebook>_runs/checked.json``, which its
Checked cell writes.
"""
from __future__ import annotations

import argparse
import datetime as _dt
import importlib.util
import json
import platform
import shutil
import subprocess
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path

PACKAGE = Path(__file__).resolve().parent
TESTS = PACKAGE / "developer_tests"
NOTEBOOKS = PACKAGE / "validation" / "notebooks"
#: what the runner needs beyond the core package, by import name
NEEDS = ("pytest", "nbclient", "nbformat", "ipykernel", "matplotlib")
INSTALL = 'pip install "ray-tracing-shapely[validation]"'


def missing() -> list[str]:
    """The packages the runner needs that this environment lacks."""
    return [m for m in NEEDS if importlib.util.find_spec(m) is None]


def run_tests(out: Path, keyword: str = "") -> dict:
    """The tests marked ``validation``, through pytest, read back from its JUnit report."""
    xml = out / "validation_tests.xml"
    cmd = [sys.executable, "-m", "pytest", str(TESTS), "-m", "validation", "-q", "-p", "no:cacheprovider",
           f"--junitxml={xml}", "-o", "markers=validation: a release's validation check",
           "-W", "ignore::pytest.PytestReturnNotNoneWarning"]
    if keyword:
        cmd += ["-k", keyword]
    t0 = time.time()
    p = subprocess.run(cmd, cwd=out, capture_output=True, text=True, check=False)
    tests = _read_junit(xml) if xml.exists() else []
    summary = (p.stdout or "").strip().splitlines()[-1:] or [""]
    return {"seconds": round(time.time() - t0, 1), "returncode": p.returncode, "summary": summary[0],
            "tests": tests, "stderr": (p.stderr or "")[-2000:] if p.returncode not in (0, 1, 5) else ""}


def _read_junit(xml: Path) -> list[dict]:
    """Each test case of a JUnit report: ``module::name``, its outcome, time and message."""
    tests = []
    for case in ET.parse(xml).getroot().iter("testcase"):
        outcome, message = "passed", ""
        for kind in ("failure", "error", "skipped"):
            el = case.find(kind)
            if el is not None:
                outcome = {"failure": "failed", "error": "error", "skipped": "skipped"}[kind]
                message = (el.get("message") or "").strip()[:500]
                break
        tests.append({"test": f"{case.get('classname', '').rsplit('.', 1)[-1]}::{case.get('name')}",
                      "outcome": outcome, "seconds": round(float(case.get("time") or 0.0), 2), "message": message})
    return tests


def validation_ids(out: Path) -> set:
    """``module::name`` of every test marked ``validation``, as pytest collects them here."""
    p = subprocess.run([sys.executable, "-m", "pytest", str(TESTS), "-m", "validation", "--collect-only", "-q",
                        "-p", "no:cacheprovider", "-o", "markers=validation: a release's validation check"],
                       cwd=out, capture_output=True, text=True, check=False)
    ids = set()
    for line in (p.stdout or "").splitlines():
        if "::" in line:
            path, _, name = line.strip().partition("::")
            ids.add(f"{Path(path).stem}::{name}")
    return ids


def tests_from_junit(out: Path, files) -> dict:
    """The validation tests of a run made elsewhere (the release's test jobs), from their JUnit reports.

    Those jobs run every test; the ones kept are those pytest collects here as ``validation``."""
    t0 = time.time()
    keep = validation_ids(out)
    tests = sorted((t for f in files for t in _read_junit(Path(f)) if t["test"] in keep), key=lambda t: t["test"])
    found = {t["test"] for t in tests}
    lost = sorted(keep - found)
    bad = any(t["outcome"] in ("failed", "error") for t in tests)
    return {"seconds": round(sum(t["seconds"] for t in tests), 1), "returncode": 1 if bad or lost else 0,
            "summary": f"{len(tests)} validation tests read from {len(list(files))} JUnit reports",
            "tests": tests, "stderr": (f"{len(lost)} validation tests are in no report: " + ", ".join(lost[:20]))
            if lost else "", "collect_seconds": round(time.time() - t0, 1)}


def run_notebooks(out: Path, keyword: str = "", timeout_s: float = 1800.0) -> list[dict]:
    """Each documentation notebook, run from a copy in ``out/notebooks``, with the claims it checked."""
    from .validation.notebooks import run_notebook

    work = out / "notebooks"
    work.mkdir(parents=True, exist_ok=True)
    results = []
    for nb in sorted(NOTEBOOKS.glob("*.ipynb")):
        if keyword and keyword.lower() not in nb.stem.lower():
            continue
        copy = work / nb.name
        shutil.copyfile(nb, copy)
        r = run_notebook(copy, timeout_s=timeout_s, keep_outputs=True)
        _store_outputs(copy, r.outputs)           # the executed copy: what the docs show
        checked = work / f"_{nb.stem}_runs" / "checked.json"
        claims = json.loads(checked.read_text(encoding="utf-8")) if checked.exists() else []
        results.append({"notebook": nb.name, "passed": r.passed, "seconds": r.seconds, "claims": claims,
                        "failure": None if r.failure is None else
                        {"cell": r.failure.label or r.failure.index, "error": f"{r.failure.ename}: {r.failure.evalue}"}})
    return results


def _store_outputs(path: Path, cells: list) -> None:
    """Write the executed cells back into the copy, so the report folder holds the notebook as it ran."""
    import nbformat
    nb = nbformat.read(path, as_version=4)
    if len(cells) == len(nb.cells):
        nb.cells = cells
        nbformat.write(nb, path)


def _environment() -> dict:
    import ray_tracing_shapely
    return {"ray_tracing_shapely": getattr(ray_tracing_shapely, "__version__", "?"),
            "python": platform.python_version(), "platform": platform.platform(),
            "date": _dt.datetime.now(_dt.timezone.utc).strftime("%d %B %Y, %H:%M UTC")}   # in words: it is published


def _cell(text) -> str:
    return str(text).replace("|", "\\|").replace("\n", " ")


def write_report(out: Path, env: dict, tests, notebooks) -> tuple[Path, bool]:
    """``validation_report.md`` and ``validation_report.json`` in ``out``; whether everything passed."""
    ok_tests = tests is None or (tests["returncode"] in (0, 5) and not tests.get("stderr") and
                                 all(t["outcome"] in ("passed", "skipped") for t in tests["tests"]))
    ok_nbs = notebooks is None or all(n["passed"] for n in notebooks)
    passed = ok_tests and ok_nbs
    (out / "validation_report.json").write_text(json.dumps(
        {"environment": env, "passed": passed, "tests": tests, "notebooks": notebooks}, indent=1,
        ensure_ascii=False), encoding="utf-8")
    md = [f"# Validation report: ray-tracing-shapely {env['ray_tracing_shapely']}", "",
          f"**{'PASSED' if passed else 'FAILED'}** · Python {env['python']} · {env['platform']} · {env['date']}", ""]
    if tests is not None:
        n = {k: sum(t["outcome"] == k for t in tests["tests"]) for k in ("passed", "failed", "error", "skipped")}
        md += ["## Validation tests", "",
               f"{n['passed']} passed, {n['failed']} failed, {n['error']} errors, {n['skipped']} skipped, "
               f"in {tests['seconds']:.0f} s.", ""]
        if tests["stderr"]:
            md += ["Not complete:", "", "```", tests["stderr"].strip(), "```", ""]
        md += ["| Test | Outcome | Time (s) | Message |", "|---|---|---|---|"]
        md += [f"| `{_cell(t['test'])}` | {t['outcome']} | {t['seconds']:.2f} | {_cell(t['message'])} |"
               for t in tests["tests"]]
        md.append("")
    if notebooks is not None:
        md += ["## Documentation notebooks", ""]
        for nb in notebooks:
            md += [f"### `{nb['notebook']}`: {'passed' if nb['passed'] else 'FAILED'}, {nb['seconds']:.0f} s", ""]
            if nb["failure"]:
                md += [f"Stopped at `{_cell(nb['failure']['cell'])}`: {_cell(nb['failure']['error'])}", ""]
            if nb["claims"]:
                md += ["| Claim | Value | Reference | Tolerance | |", "|---|---|---|---|---|"]
                md += [f"| {_cell(c['claim'])} | {_cell(c['value'])} | {_cell(c['reference'])} | "
                       f"{_cell(c['tolerance'])} | {'pass' if c['passed'] else '**FAIL**'} |" for c in nb["claims"]]
                md.append("")
    path = out / "validation_report.md"
    path.write_text("\n".join(md) + "\n", encoding="utf-8")
    return path, passed


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="python -m ray_tracing_shapely.validate",
                                 description="Run the release's validation (the validation tests and the "
                                             "documentation notebooks) and write a report.")
    ap.add_argument("--out", type=Path, default=Path("validation_report"), help="the report's folder")
    ap.add_argument("--no-tests", dest="tests", action="store_false", help="skip the validation tests")
    ap.add_argument("--no-notebooks", dest="notebooks", action="store_false", help="skip the notebooks")
    ap.add_argument("-k", dest="keyword", default="",
                    help="only the tests matching this pytest -k expression, and the notebooks whose name holds it")
    ap.add_argument("--timeout", type=float, default=1800.0, help="seconds allowed to each notebook cell")
    ap.add_argument("--junit", nargs="+", type=Path, default=None,
                    help="read the tests from these JUnit reports (a run made elsewhere) instead of running them")
    ap.add_argument("--notebooks-from", type=Path, default=None,
                    help="take the notebooks' results from this validation_report.json instead of running them")
    a = ap.parse_args(argv)
    lacking = missing()
    if lacking:
        print(f"The validation runner needs {', '.join(lacking)}, which this environment lacks. Install them with:\n"
              f"    {INSTALL}")
        return 2
    out = a.out.resolve()
    out.mkdir(parents=True, exist_ok=True)
    env = _environment()
    print(f"ray-tracing-shapely {env['ray_tracing_shapely']}, Python {env['python']}: the report goes to {out}")
    tests = notebooks = None
    if a.junit:
        tests = tests_from_junit(out, a.junit)
        print(f"  {tests['summary']}")
    elif a.tests:
        print("the validation tests ...", flush=True)
        tests = run_tests(out, a.keyword)
        print(f"  {tests['summary']} ({tests['seconds']:.0f} s)")
    if a.notebooks_from:
        notebooks = json.loads(a.notebooks_from.read_text(encoding="utf-8"))["notebooks"]
    elif a.notebooks:
        print("the documentation notebooks ...", flush=True)
        notebooks = run_notebooks(out, a.keyword, a.timeout)
        for nb in notebooks:
            claims = nb["claims"]
            print(f"  {nb['notebook']}: {'passed' if nb['passed'] else 'FAILED'}, "
                  f"{sum(c['passed'] for c in claims)} of {len(claims)} claims, {nb['seconds']:.0f} s")
    path, passed = write_report(out, env, tests, notebooks)
    print(f"{'PASSED' if passed else 'FAILED'}: {path}")
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
