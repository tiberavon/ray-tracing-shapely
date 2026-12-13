"""
Python-specific module: tests for validation.notebooks, the notebook runner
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

Which cells run (the template's rules, nbdev's), and a run on a real kernel:
from the notebook's folder, a skipped cell not run, a failed assert reported
with its cell's label and its message.
"""
import json

import pytest

from ray_tracing_shapely.validation.notebooks import cells_to_run, notebooks_in, run_notebook, run_notebooks

NB = "." + "ipynb"          # a notebook's suffix, spelled so no test file name reads as a notebook link


def _nb(*cells, front=None):
    out = []
    if front is not None:
        out.append({"id": "front", "cell_type": "markdown", "metadata": {}, "source": f"---\n{front}\n---\n# A title"})
    for k, c in enumerate(cells):
        kind, src = c if isinstance(c, tuple) else ("code", c)
        cell = {"id": f"c{k}", "cell_type": kind, "metadata": {}, "source": src}
        if kind == "code":
            cell.update(outputs=[], execution_count=None)
        out.append(cell)
    return {"cells": out, "metadata": {"kernelspec": {"name": "python3", "display_name": "Python 3",
                                                      "language": "python"}},
            "nbformat": 4, "nbformat_minor": 5}


def _write(path, nb):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(nb), encoding="utf-8")
    return path


def test_the_cells_to_run_follow_the_directive_rules():
    nb = _nb("x = 1",                                               # 0: runs
             "#| eval: false\n# cell 7.1: the server\nraise SystemExit",   # 1: skipped
             "#|eval:false\nraise SystemExit",                      # 2: skipped, no spaces
             "\n%%time\n#| eval: false\nraise SystemExit",          # 3: skipped, after a blank line and a magic
             "# cell 2.1: the label first\n#| eval: false\ny = 2",  # 4: runs: a directive after the label is not read
             ("markdown", "#| eval: false"),                        # 5: not code
             "#| eval: true\nz = 3",                                # 6: runs
             "#| hide\nw = 4")                                      # 7: runs: another directive
    assert cells_to_run(nb) == [0, 4, 6, 7]
    assert cells_to_run(_nb("x = 1", front="skip_exec: true")) == []
    assert cells_to_run(_nb("x = 1", front="title: kept")) == [1]


def test_the_notebooks_found_in_a_folder_skip_the_private_names(tmp_path):
    for name in ("a" + NB, "sub/b" + NB, "_gen_a" + NB, "_a_runs/c" + NB, ".ipynb_checkpoints/a-checkpoint" + NB):
        _write(tmp_path / name, _nb("x = 1"))
    found = [p.relative_to(tmp_path).as_posix() for p in notebooks_in([tmp_path])]
    assert found == ["a" + NB, "sub/b" + NB]


@pytest.fixture
def kernel():
    pytest.importorskip("nbclient")
    pytest.importorskip("ipykernel")


def test_a_notebook_runs_from_its_own_folder_skipping_the_cells_marked(tmp_path, kernel):
    path = _write(tmp_path / "docs" / ("ok" + NB), _nb(
        "# cell 0.2: the save folder\nfrom pathlib import Path\nassert (Path.cwd() / 'ok" + NB + "').exists()",
        "#| eval: false\n# cell 7.1: optional\nraise RuntimeError('an optional cell ran')",
        "# cell 5.1: the checks\nassert 2 + 2 == 4"))
    before = path.read_text(encoding="utf-8")
    r = run_notebook(path, timeout_s=60)
    assert r.passed and r.failure is None, r.summary()
    assert (r.cells_run, r.cells_skipped) == (2, 1)
    assert path.read_text(encoding="utf-8") == before                              # the file is not changed


def test_a_failed_assert_stops_the_run_at_its_cell_with_the_value(tmp_path, kernel):
    path = _write(tmp_path / ("bad" + NB), _nb(
        "U = 0.1046",
        "# cell 5.1: the claims, asserted\nassert abs(U / 0.1 - 1) < 1e-4, f'conserved to {U / 0.1 - 1:+.1e}'",
        "raise RuntimeError('a cell after the failure ran')"))
    r = run_notebook(path, timeout_s=60)
    assert not r.passed and r.cells_run == 1
    f = r.failure
    assert (f.index, f.label, f.ename) == (1, "cell 5.1: the claims, asserted", "AssertionError")
    assert f.evalue == "conserved to +4.6e-02"
    assert "cell 5.1: the claims, asserted" in r.summary() and "+4.6e-02" in r.summary()


def test_a_skip_exec_notebook_is_skipped_whole(tmp_path, kernel):
    _write(tmp_path / ("skip" + NB), _nb("raise RuntimeError('ran')", front="skip_exec: true"))
    (r,) = run_notebooks([tmp_path])
    assert r.passed and r.skipped_whole and r.cells_run == 0
