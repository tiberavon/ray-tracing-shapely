"""
Python-specific module: test jobs for the flow executors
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
Procedures named by import path, so a worker process can run them.
===============================================================================
"""

from __future__ import annotations

import os
import time


def count(inputs, ctx):
    """Count to ``n``, reporting progress, ``step_s`` apart; cancellable."""
    n, step = int(inputs["n"]), float(inputs.get("step_s", 0.0))
    for i in range(n):
        time.sleep(step)
        ctx.progress(i + 1, n, "counting")
    out = {"counted": n}
    # The process's niceness, read with getpriority: os.nice(0) returns the
    # C library's nice(), which on macOS is 0 on success, not the niceness.
    if hasattr(os, "getpriority"):
        out["nice"] = os.getpriority(os.PRIO_PROCESS, 0)
    return out


def boom(inputs, ctx):
    raise ValueError(inputs.get("why", "boom"))


def deaf(inputs, ctx):
    """Sleep without ever reporting progress: a cancel cannot reach it."""
    time.sleep(float(inputs["s"]))
    return "woke"


def vanish(inputs, ctx):
    """Leave without recording an end, as a killed worker would."""
    ctx.progress(1, 2)
    os._exit(3)


def report_then_sleep(inputs, ctx):
    """Report progress once, then sleep without reporting again: alive, not advancing (C-FLOW-04)."""
    ctx.progress(1, 10, "started")
    time.sleep(float(inputs["s"]))
    return "woke"


class SlowFast:
    """A sweep spec (built lazily: it needs the flows extra) whose configurations are ``{"s": seconds}``:
    one counting job of that length, for tests that kill the sweep's waiter part-way."""

    def __new__(cls):
        from ray_tracing_shapely.flows import Job
        from ray_tracing_shapely.flows.sweep import SweepSpec

        class _Spec(SweepSpec):
            name = "slowfast"

            def jobs(self, config, folder, executor_kind):
                n = max(1, int(config["s"] / 0.1))
                return [Job(f"{__name__}:count", {"n": n, "step_s": 0.1}, budget_s=float(config["s"]) + 5.0)]

            def merge(self, config, results):
                return {"metrics": {"counted": results[0]["counted"]}}

        return _Spec()
