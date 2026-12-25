"""
Python-specific module: rule_search -- the search over lenses of surface rules, as a sweep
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
The rule-lens search on any executor
===============================================================================
`rule_lenses.optimise_layout` takes from a fraction of a second (one element)
to tens of seconds (five) per layout, and there are 5,802 layouts of one to
five elements. `RuleSearchSweepSpec` sends them as chunks of a
`flows.sweep` run: a configuration is one chunk of layouts under one target,
so a finished chunk is stored and a second run sends only what is missing.

    chunk_configs(target, layouts, size)   the configurations of a search
    rule_search_job(inputs)                one chunk (an executor's procedure)
    RuleSearchSweepSpec                    the sweep's spec: jobs, merge, budgets
    designs_of(store)                      every stored design, best first
===============================================================================
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Sequence

from ...flows.executors import Job
from ...flows.sweep import SweepSpec, SweepStore, config_id
from .rule_lenses import RuleDesign, RuleTarget, optimise_layout, parse_layout, rank

PROCEDURE = "ray_tracing_shapely.optical_elements.imaging.rule_search:rule_search_job"
#: Core-seconds per start of one layout, by its number of elements (measured on a 2020s laptop core).
SECONDS_PER_START = {1: 0.3, 2: 1.4, 3: 1.6, 4: 2.5, 5: 4.0, 6: 6.0}


def chunk_configs(target: RuleTarget, layouts: Sequence[str], size: int = 16, *, starts: int = 8, draws: int = 300,
                  seed: int = 0) -> List[Dict[str, Any]]:
    """The configurations of a search: ``layouts`` in chunks of ``size``, each layout's seed its place in the list."""
    if size < 1:
        raise ValueError(f"size is at least 1, got {size}")
    out = []
    for k in range(0, len(layouts), size):
        out.append({"target": target.to_dict(), "layouts": list(layouts[k:k + size]), "starts": int(starts),
                    "draws": int(draws), "seed": int(seed) + k})
    return out


def rule_search_job(inputs: Dict[str, Any], ctx: Any = None) -> Dict[str, Any]:
    """One chunk: each of its layouts optimised under the target; ``{"designs": [RuleDesign.to_dict(), ...]}``."""
    target = RuleTarget.from_dict(inputs["target"])
    designs = []
    for k, text in enumerate(inputs["layouts"]):
        if ctx is not None and hasattr(ctx, "check_cancelled"):
            ctx.check_cancelled()
        d = optimise_layout(text, target, starts=int(inputs.get("starts", 8)), draws=int(inputs.get("draws", 300)),
                            seed=int(inputs.get("seed", 0)) + k)
        designs.append(d.to_dict())
    return {"designs": designs}


class RuleSearchSweepSpec(SweepSpec):
    """A `flows.sweep.SweepSpec` of rule-lens searches: one job a chunk of layouts (`chunk_configs`).

    Metrics per chunk: its layouts, how many hold every limit, the best merit (√Σ rms², µm) and the chunk's time;
    the data is every design.
    """

    name = "rule_lens_search"

    def work_s(self, config: Dict[str, Any], executor_kind: str) -> float:
        starts = int(config.get("starts", 8))
        return float(sum(SECONDS_PER_START[len(parse_layout(t)[0])] * starts for t in config["layouts"]))

    def jobs(self, config: Dict[str, Any], folder: Path, executor_kind: str) -> List[Job]:
        return [Job(PROCEDURE, dict(config), budget_s=self.work_s(config, executor_kind),
                    label=f"{len(config['layouts'])} layouts from {config['layouts'][0]}")]

    def merge(self, config: Dict[str, Any], results: List[Dict[str, Any]]) -> Dict[str, Any]:
        designs = results[0]["designs"]
        held = [d for d in designs if d["feasible"]]
        best = min((d["merit_um"] for d in held), default=float("nan"))
        return {"metrics": {"layouts": len(designs), "feasible": len(held), "best_merit_um": best,
                            "seconds": float(sum(d["seconds"] for d in designs))},
                "curves": {}, "data": {"designs": designs}}


def designs_of(store: SweepStore, configs: Sequence[Dict[str, Any]]) -> List[RuleDesign]:
    """Every design the store holds for these configurations, best first (`rule_lenses.rank`)."""
    out: List[RuleDesign] = []
    for c in configs:
        data = store.data(config_id(c))
        if data is None:
            continue
        if isinstance(data, str):
            data = json.loads(data)
        out += [RuleDesign.from_dict(d) for d in data["designs"]]
    return rank(out)


__all__ = ["PROCEDURE", "RuleSearchSweepSpec", "SECONDS_PER_START", "chunk_configs", "designs_of", "rule_search_job"]
