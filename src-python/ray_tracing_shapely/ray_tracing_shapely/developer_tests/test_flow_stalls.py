"""
Python-specific module: tests of stalls, the sweep's window, its watchdog and storing as it goes (C-FLOW-04)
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
- C-FLOW-04: a job that reported progress and then stood still past its
  stall limit is flagged ``stalled`` by the run list and failed by the flow
  following it, long before its hard limit; a sweep keeps at most
  ``max_in_flight`` jobs sent; a sweep whose configurations stop advancing
  is stopped by its watchdog, the finished ones stored and the rest named;
  a sweep stores each configuration as it ends, so killing its waiter
  part-way loses nothing that finished.
===============================================================================
"""

from __future__ import annotations

import subprocess
import sys
import time

import pytest

pytest.importorskip("transitions")

from ray_tracing_shapely.flows import Job, LocalProcessExecutor, list_runs, persistence  # noqa: E402
from ray_tracing_shapely.flows.sweep import SweepSpec, SweepStore, config_id, run_sweep  # noqa: E402

from ray_tracing_shapely.developer_tests.test_flow_executors import TraceFlow  # noqa: E402

JOBS = "ray_tracing_shapely.developer_tests._flow_jobs"


def test_c_flow_04_a_job_that_stops_advancing_fails_long_before_its_limit(tmp_path):
    job = Job(f"{JOBS}:report_then_sleep", {"s": 60.0}, budget_s=30.0, limit_s=120.0, stall_limit_s=1.0)
    flow = TraceFlow(tmp_path, LocalProcessExecutor(tmp_path / "jobs"), job)
    t0 = time.time()
    flow.begin()
    while time.time() - t0 < 30 and not (flow.job or {}).get("progress", {}).get("at"):
        flow.poll()                                        # until its one report is in
        time.sleep(0.05)
    time.sleep(1.5)                                        # quiet past its stall limit, nobody polling
    flags = next(r["flags"] for r in list_runs([tmp_path]) if r["run_id"] == flow.run_id)
    assert "stalled" in flags
    out = flow.wait(30.0, poll_s=0.1)
    assert out["state"] == "failed" and time.time() - t0 < 30.0           # not the 120 s limit
    assert any("stalled" in e["message"] for e in persistence.read_events(tmp_path, flow.run_id))


class Pairs(SweepSpec):
    """Each configuration: two short counting jobs."""

    name = "pairs"

    def jobs(self, config, folder, executor_kind):
        return [Job(f"{JOBS}:count", {"n": 3, "step_s": 0.1}, budget_s=5.0) for _ in range(2)]

    def merge(self, config, results):
        return {"metrics": {"counted": sum(r["counted"] for r in results)}}

    def chunks(self, config):
        return 2


def test_c_flow_04_a_sweep_keeps_at_most_max_in_flight_jobs_sent(tmp_path):
    configs = [{"k": k} for k in range(5)]
    with SweepStore(tmp_path / "s.sqlite") as store:
        out = run_sweep(Pairs(), configs, LocalProcessExecutor(tmp_path / "jobs"), store, tmp_path / "runs",
                        go=True, timeout_s=120.0, poll_s=0.1, max_in_flight=2)
        assert out["failed"] == [] and len(out["stored"]) == 5 and out["not_started"] == []
        assert out["max_in_flight"] == 2 and out["max_concurrent"] <= 2


class Stuck(SweepSpec):
    """``{"stuck": False}``: a short job; ``{"stuck": True}``: a job that reports once and goes quiet."""

    name = "stuck"

    def jobs(self, config, folder, executor_kind):
        if config["stuck"]:
            return [Job(f"{JOBS}:report_then_sleep", {"s": 120.0}, budget_s=0.5, limit_s=300.0)]
        return [Job(f"{JOBS}:count", {"n": 2, "step_s": 0.05}, budget_s=5.0)]

    def merge(self, config, results):
        return {"metrics": {"ok": 1}}


def test_c_flow_04_a_stalled_sweep_is_stopped_and_says_what_it_kept(tmp_path):
    configs = [{"stuck": False}, {"stuck": True}, {"stuck": False, "after": 1}]
    with SweepStore(tmp_path / "s.sqlite") as store:
        t0 = time.time()
        out = run_sweep(Stuck(), configs, LocalProcessExecutor(tmp_path / "jobs"), store, tmp_path / "runs",
                        go=True, timeout_s=200.0, poll_s=0.1, stall_s=3.0, max_in_flight=2)
        assert out["stalled"] and time.time() - t0 < 60.0
        assert config_id(configs[0]) in out["stored"] and config_id(configs[2]) in out["stored"]
        assert [f["state"] for f in out["failed"]] == ["stalled"]
        assert any("stalled" in w for w in out["warnings"])


SCRIPT = """
import sys
from pathlib import Path
from ray_tracing_shapely.flows import LocalProcessExecutor
from ray_tracing_shapely.flows.sweep import SweepStore, run_sweep
from ray_tracing_shapely.developer_tests._flow_jobs import SlowFast
root = Path(sys.argv[1])
with SweepStore(root / "s.sqlite") as store:
    run_sweep(SlowFast(), [{"s": 0.3}, {"s": 60.0}], LocalProcessExecutor(root / "jobs"), store, root / "runs",
              go=True, timeout_s=300.0, poll_s=0.1)
"""


def test_c_flow_04_a_sweep_stores_each_configuration_as_it_ends(tmp_path):
    waiter = subprocess.Popen([sys.executable, "-c", SCRIPT, str(tmp_path)])
    try:
        deadline = time.time() + 60.0
        stored = []
        while time.time() < deadline and not stored:
            time.sleep(0.2)
            if (tmp_path / "s.sqlite").exists():
                with SweepStore(tmp_path / "s.sqlite") as store:
                    stored = store.ids()
        assert waiter.poll() is None                       # the long configuration still running
    finally:
        waiter.kill()
        waiter.wait()
    with SweepStore(tmp_path / "s.sqlite") as store:       # the waiter is gone: what finished is kept
        assert store.ids() == [config_id({"s": 0.3})]
    for d in (tmp_path / "jobs").iterdir():                 # leave no worker behind
        if (d / "launch.json").exists() and d.name[0].isdigit():
            (d / "cancel").write_text("test over")


def test_c_flow_04_modal_keeps_a_sweep_under_the_plans_container_limit():
    from ray_tracing_shapely.flows.modal_executor import DEFAULT_MAX_IN_FLIGHT, ModalExecutor

    assert DEFAULT_MAX_IN_FLIGHT < 250                     # the workspace's container limit
    assert ModalExecutor("app", modal_module=object()).max_in_flight == DEFAULT_MAX_IN_FLIGHT
    assert ModalExecutor("app", modal_module=object(), max_in_flight=None).max_in_flight is None
    assert getattr(LocalProcessExecutor, "max_in_flight", None) is None   # it admits its jobs itself
