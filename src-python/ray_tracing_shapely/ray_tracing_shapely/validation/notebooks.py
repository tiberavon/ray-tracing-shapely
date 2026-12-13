"""
Python-specific module: run notebooks as checks, skipping the cells marked not to run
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
NOTEBOOKS AS CHECKS -- run each notebook, stop at its first error, say where
===============================================================================
A notebook passes when every cell it runs raises nothing: a check is an
``assert``, so a claim that fails stops the run at its cell. The rules are
those of the notebook template (CONTRIBUTING, "Jupyter notebooks"), which
agree with nbdev's ``nbdev_test``, so a notebook written for one runs the
same under the other:

- every code cell runs, in order, until the first exception;
- a cell whose leading lines carry ``#| eval: false`` is skipped (an optional
  section: an MCP server, a package install). Leading lines are directives,
  blank lines and ``%%`` cell magics; the first other line ends them, so a
  directive after a cell's label is not read;
- a notebook whose front matter sets ``skip_exec: true`` is skipped whole;
- each notebook runs from its own folder.

The kernel is driven by ``nbclient``, the Jupyter project's executor, imported
only when a notebook is run. A failure names the cell by its label
(``# cell 5.1: ...``) and gives the exception and its message.

    from ray_tracing_shapely.validation import run_notebooks
    results = run_notebooks(["notebooks/documentation"])

    python -m ray_tracing_shapely.validation.notebooks notebooks/documentation
"""
from __future__ import annotations

import argparse
import json
import re
import sys
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Iterable, Optional

#: a directive line: ``#| eval: false``, ``#|eval:false``
_DIRECTIVE = re.compile(r"^\s*#\|\s*([\w-]+)\s*:?\s*(.*?)\s*$")
_LABEL = re.compile(r"^\s*#\s*(cell\s+[\w.]+)")
_FALSE = {"false", "no", "0", "off"}
#: ANSI colour codes in a traceback
_ANSI = re.compile(r"\x1b\[[0-9;]*m")


@dataclass
class CellFailure:
    """Where a notebook stopped: the cell (its index and label), the exception and its message."""
    index: int
    label: str
    ename: str
    evalue: str


@dataclass
class NotebookResult:
    """One notebook's run."""
    path: str
    passed: bool
    seconds: float
    cells_run: int
    cells_skipped: int
    skipped_whole: bool = False
    failure: Optional[CellFailure] = None
    outputs: list = field(default_factory=list, repr=False)

    def summary(self) -> str:
        state = "skipped" if self.skipped_whole else ("PASS" if self.passed else "FAIL")
        line = f"[{state}] {self.path}  ({self.seconds:.1f} s, {self.cells_run} cells run, {self.cells_skipped} skipped)"
        if self.failure:
            f = self.failure
            line += f"\n    at {f.label or f'cell index {f.index}'}: {f.ename}: {f.evalue}"
        return line


def _directives(source: str) -> dict:
    """The ``#|`` directives in a cell's leading lines, nbdev's rule."""
    out = {}
    for line in source.splitlines():
        if not line.strip() or line.lstrip().startswith("%%"):
            continue
        m = _DIRECTIVE.match(line)
        if not m:
            break
        out[m.group(1).lower()] = m.group(2).strip().lower()
    return out


def _label(source: str) -> str:
    for line in source.splitlines():
        m = _LABEL.match(line)
        if m:
            return line.strip().lstrip("#").strip()
        if line.strip() and not line.lstrip().startswith(("#|", "%%")):
            break
    return ""


def _front_matter(nb) -> dict:
    """``skip_exec`` and the like, from a first markdown cell's YAML block (nbdev's front matter)."""
    cells = nb["cells"]
    if not cells or cells[0]["cell_type"] != "markdown":
        return {}
    text = "".join(cells[0]["source"])
    m = re.match(r"^---\s*\n(.*?)\n---", text, re.S)
    if not m:
        return {}
    return {k.strip().lower(): v.strip().lower() for k, _, v in
            (line.partition(":") for line in m.group(1).splitlines()) if k.strip()}


def cells_to_run(nb) -> list[int]:
    """The indices of the code cells a run executes: all but those marked ``#| eval: false``."""
    if _front_matter(nb).get("skip_exec") in ("true", "yes", "1"):
        return []
    return [i for i, c in enumerate(nb["cells"])
            if c["cell_type"] == "code" and _directives("".join(c["source"])).get("eval") not in _FALSE]


def run_notebook(path, timeout_s: float = 1800.0, kernel_name: str = "python3",
                 keep_outputs: bool = False) -> NotebookResult:
    """Run one notebook from its own folder, as a check. The file is not changed.

    ``timeout_s`` bounds each cell. With ``keep_outputs`` the executed notebook's cells are
    returned in ``outputs`` (for a report, or the docs' stored outputs)."""
    import nbformat
    from nbclient import NotebookClient
    from nbclient.exceptions import CellExecutionError

    path = Path(path).resolve()
    nb = nbformat.read(path, as_version=4)
    run = set(cells_to_run(nb))
    code = [i for i, c in enumerate(nb.cells) if c.cell_type == "code"]
    t0 = time.time()
    if not run and _front_matter(nb).get("skip_exec") in ("true", "yes", "1"):
        return NotebookResult(str(path), True, 0.0, 0, len(code), skipped_whole=True)

    # a skipped cell stays in place, emptied, so the indices and labels of the rest are kept
    sources = {}
    for i in code:
        if i not in run:
            sources[i] = nb.cells[i].source
            nb.cells[i].source = ""
    client = NotebookClient(nb, timeout=timeout_s, kernel_name=kernel_name, allow_errors=False,
                            record_timing=False,                 # no timestamps: the outputs may be published
                            resources={"metadata": {"path": str(path.parent)}})
    failure, done = None, 0
    try:
        with client.setup_kernel():
            for i in code:
                if i not in run:
                    continue
                try:
                    client.execute_cell(nb.cells[i], i)
                    done += 1
                except CellExecutionError as e:
                    err = next((o for o in nb.cells[i].get("outputs", []) if o.get("output_type") == "error"), {})
                    failure = CellFailure(i, _label(nb.cells[i].source), err.get("ename", type(e).__name__),
                                          _ANSI.sub("", err.get("evalue", str(e)))[:2000])
                    break
    except Exception as e:                                # the kernel died, or a cell timed out
        failure = failure or CellFailure(-1, "", type(e).__name__, _ANSI.sub("", str(e))[:2000])
    for i, s in sources.items():
        nb.cells[i].source = s
    return NotebookResult(str(path), failure is None, round(time.time() - t0, 2), done, len(code) - len(run),
                          failure=failure, outputs=list(nb.cells) if keep_outputs else [])


def notebooks_in(paths: Iterable) -> list[Path]:
    """The notebooks named, and those in the folders named, skipping names that start with ``_`` or ``.``."""
    out = []
    for p in map(Path, paths):
        if p.is_dir():
            out += sorted(f for f in p.rglob("*.ipynb")
                          if not any(part.startswith(("_", ".")) for part in f.relative_to(p).parts))
        else:
            out.append(p)
    return out


def run_notebooks(paths: Iterable, timeout_s: float = 1800.0, echo=None) -> list[NotebookResult]:
    """Run each notebook named or found in the folders named, one after another."""
    results = []
    for nb in notebooks_in(paths):
        r = run_notebook(nb, timeout_s=timeout_s)
        results.append(r)
        if echo:
            echo(r.summary())
    return results


def run_job(inputs: dict, ctx=None) -> dict:
    """Executor procedure (``ray_tracing_shapely.flows``): ``inputs = {"paths": [...], "timeout_s": ...}``."""
    files = notebooks_in(inputs["paths"])
    results = []
    for k, nb in enumerate(files):
        results.append(run_notebook(nb, timeout_s=inputs.get("timeout_s", 1800.0)))
        if ctx is not None:
            ctx.progress(k + 1, len(files), nb.name)
    return {"passed": all(r.passed for r in results),
            "results": [{**asdict(r), "outputs": []} for r in results]}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description="Run notebooks as checks: each stops at its first error.")
    ap.add_argument("paths", nargs="+", help="notebooks, or folders to search for them")
    ap.add_argument("--timeout", type=float, default=1800.0, help="seconds allowed to each cell")
    ap.add_argument("--json", type=Path, help="also write the results here")
    a = ap.parse_args(argv)
    results = run_notebooks(a.paths, timeout_s=a.timeout, echo=print)
    if not results:
        print("no notebooks found")
        return 1
    failed = [r for r in results if not r.passed]
    print(f"{len(results) - len(failed)} of {len(results)} notebooks pass")
    if a.json:
        a.json.write_text(json.dumps([{**asdict(r), "outputs": []} for r in results], indent=1))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
