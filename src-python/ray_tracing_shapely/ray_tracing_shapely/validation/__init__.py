"""
Python-specific package: validation -- the documentation notebooks run as checks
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

A documentation notebook asserts what it shows, in a closing section named
Checked. Running it is then a validation test. ``validation.notebooks`` runs
such notebooks and reports, for each, whether it passed and, if not, the cell
that failed and why. Needs the ``validation`` extra (nbclient, nbformat,
ipykernel, matplotlib).
"""
__all__ = ["CellFailure", "NotebookResult", "cells_to_run", "run_notebook", "run_notebooks"]


def __getattr__(name):
    # imported on first use, so `python -m ray_tracing_shapely.validation.notebooks` runs the module once
    if name in __all__:
        from . import notebooks
        return getattr(notebooks, name)
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
