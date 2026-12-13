"""
Python-specific module: tests for validate, the release's validation runner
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

The runner on small stand-ins: a missing package named with the install line;
the report's verdict and tables; a test file marked validation through pytest;
a notebook whose Checked cell writes its claims, through a kernel.
"""
import json

import pytest

from ray_tracing_shapely import validate

NB = "." + "ipynb"          # a notebook's suffix, spelled so no name here reads as a notebook link


def test_without_the_extra_it_says_what_to_install(monkeypatch, tmp_path, capsys):
    monkeypatch.setattr(validate, "NEEDS", ("pytest", "a_package_that_is_not_there"))
    assert validate.main(["--out", str(tmp_path / "r")]) == 2
    said = capsys.readouterr().out
    assert "a_package_that_is_not_there" in said and validate.INSTALL in said
    assert not (tmp_path / "r").exists()


def _env():
    return {"ray_tracing_shapely": "9.9", "python": "3.x", "platform": "here", "date": "today"}


def test_the_report_passes_only_when_every_test_and_claim_does(tmp_path):
    tests = {"seconds": 1.0, "returncode": 0, "summary": "", "stderr": "",
             "tests": [{"test": "test_a::test_x", "outcome": "passed", "seconds": 0.5, "message": ""},
                       {"test": "test_a::test_y", "outcome": "skipped", "seconds": 0.0, "message": "no data"}]}
    claim = {"claim": "U is 2 n L sin θ", "passed": True, "value": "+2e-16", "reference": "eq. 18.50",
             "tolerance": "1e-13 | relative"}
    nbs = [{"notebook": "a" + NB, "passed": True, "seconds": 3.0, "claims": [claim], "failure": None}]
    path, passed = validate.write_report(tmp_path, _env(), tests, nbs)
    assert passed
    md = path.read_text(encoding="utf-8")
    assert "**PASSED**" in md and "1 passed, 0 failed, 0 errors, 1 skipped" in md
    assert "| U is 2 n L sin θ | +2e-16 | eq. 18.50 | 1e-13 \\| relative | pass |" in md     # a pipe escaped
    assert json.loads((tmp_path / "validation_report.json").read_text(encoding="utf-8"))["passed"] is True

    tests["tests"][0].update(outcome="failed", message="assert 0.2 < 0.1")
    assert not validate.write_report(tmp_path, _env(), tests, nbs)[1]
    tests["tests"][0]["outcome"] = "passed"
    nbs[0].update(passed=False, failure={"cell": "cell 5.1: the claims", "error": "AssertionError: U: +3e-2"})
    path, passed = validate.write_report(tmp_path, _env(), tests, nbs)
    assert not passed and "Stopped at `cell 5.1: the claims`: AssertionError: U: +3e-2" in path.read_text(encoding="utf-8")
    assert validate.write_report(tmp_path, _env(), None, None)[1]                # nothing run, nothing failed


def test_the_tests_marked_validation_run_through_pytest(monkeypatch, tmp_path):
    folder = tmp_path / "tests"
    folder.mkdir()
    (folder / "test_stand_in.py").write_text(
        "import pytest\n\n"
        "@pytest.mark.validation\ndef test_kept():\n    assert 1 + 1 == 2\n\n"
        "@pytest.mark.validation\ndef test_off():\n    assert 0.2 < 0.1, 'off by 0.1'\n\n"
        "def test_functional_not_run():\n    raise RuntimeError('ran')\n")
    monkeypatch.setattr(validate, "TESTS", folder)
    out = tmp_path / "report"
    out.mkdir()
    r = validate.run_tests(out)
    got = {t["test"]: (t["outcome"], t["message"]) for t in r["tests"]}
    assert set(got) == {"test_stand_in::test_kept", "test_stand_in::test_off"}
    assert got["test_stand_in::test_kept"][0] == "passed"
    assert got["test_stand_in::test_off"][0] == "failed" and "off by 0.1" in got["test_stand_in::test_off"][1]


def test_a_notebook_runs_from_a_copy_and_its_claims_are_read(monkeypatch, tmp_path):
    pytest.importorskip("nbclient")
    pytest.importorskip("ipykernel")
    shipped = tmp_path / "shipped"
    shipped.mkdir()
    code = ("# cell 5.1: the claims, asserted\nimport json\nfrom pathlib import Path\n"
            "runs = Path.cwd() / '_tiny_runs'\nruns.mkdir(exist_ok=True)\n"
            "claims = [{'claim': 'two and two', 'passed': 2 + 2 == 4, 'value': '4', 'reference': 'arithmetic',"
            " 'tolerance': 'exact'}]\n"
            "(runs / 'checked.json').write_text(json.dumps(claims))\nprint('checked')\n")
    nb = {"cells": [{"id": "c0", "cell_type": "code", "metadata": {}, "outputs": [], "execution_count": None,
                     "source": code}],
          "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3", "language": "python"}},
          "nbformat": 4, "nbformat_minor": 5}
    (shipped / ("tiny" + NB)).write_text(json.dumps(nb), encoding="utf-8")
    before = (shipped / ("tiny" + NB)).read_text(encoding="utf-8")
    monkeypatch.setattr(validate, "NOTEBOOKS", shipped)
    (r,) = validate.run_notebooks(tmp_path / "report")
    assert r["passed"] and r["failure"] is None
    assert r["claims"] == [{"claim": "two and two", "passed": True, "value": "4", "reference": "arithmetic",
                            "tolerance": "exact"}]
    assert (shipped / ("tiny" + NB)).read_text(encoding="utf-8") == before                       # the shipped file untouched
    ran = json.loads((tmp_path / "report" / "notebooks" / ("tiny" + NB)).read_text(encoding="utf-8"))
    assert "".join(ran["cells"][0]["outputs"][0]["text"]) == "checked\n"         # the copy keeps its outputs


def test_a_report_from_the_release_jobs_keeps_only_the_validation_tests(monkeypatch, tmp_path):
    folder = tmp_path / "tests"
    folder.mkdir()
    (folder / "test_stand_in.py").write_text(
        "import pytest\n\n"
        "@pytest.mark.validation\ndef test_kept():\n    pass\n\n"
        "@pytest.mark.validation\ndef test_in_no_report():\n    pass\n\n"
        "def test_functional():\n    pass\n")
    monkeypatch.setattr(validate, "TESTS", folder)
    junit = tmp_path / "shard0.xml"
    junit.write_text(
        '<testsuites><testsuite name="pytest">'
        '<testcase classname="tests.test_stand_in" name="test_kept" time="1.5"/>'
        '<testcase classname="tests.test_stand_in" name="test_functional" time="0.1"/>'
        '</testsuite></testsuites>')
    out = tmp_path / "report"
    out.mkdir()
    r = validate.tests_from_junit(out, [junit])
    assert [t["test"] for t in r["tests"]] == ["test_stand_in::test_kept"]
    assert "test_stand_in::test_in_no_report" in r["stderr"] and r["returncode"] == 1
    assert not validate.write_report(out, _env(), r, None)[1]                   # incomplete is not passed
