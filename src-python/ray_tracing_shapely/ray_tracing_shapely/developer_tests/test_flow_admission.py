"""
Python-specific module: tests of admission in the local executor (C-FLOW-04)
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
- C-FLOW-04: a local executor runs at most ``max_workers`` jobs at once and
  keeps the memory its running jobs declare within ``memory_mb``; the rest
  wait queued, oldest first, and all end done; a job too big for the limit
  runs alone; two executors on one root share one limit; a job cancelled
  while it waits never starts; waiting for a slot is not "cannot start":
  a start limit runs from admission.
===============================================================================
"""

from __future__ import annotations

import time

import pytest

pytest.importorskip("transitions")

from ray_tracing_shapely.flows import Job, LocalProcessExecutor  # noqa: E402
from ray_tracing_shapely.flows.sweep import SweepSpec, SweepStore, run_sweep  # noqa: E402

JOBS = "ray_tracing_shapely.developer_tests._flow_jobs"


def _count(n=4, step_s=0.1, **kw):
    return Job(f"{JOBS}:count", {"n": n, "step_s": step_s}, **kw)


def _wait_all(ex, handles, timeout=90.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        sts = [ex.status(h) for h in handles]
        if all(s.ended for s in sts):
            return sts
        time.sleep(0.1)
    raise AssertionError(f"not ended in {timeout} s: {[s.state for s in sts]}")


def _max_overlap(sts):
    events = sorted([(s.started_at, 1) for s in sts] + [(s.finished_at, -1) for s in sts])
    run = peak = 0
    for _, d in events:
        run += d
        peak = max(peak, run)
    return peak


def test_c_flow_04_no_more_than_max_workers_run_at_once(tmp_path):
    ex = LocalProcessExecutor(tmp_path / "jobs", max_workers=2)
    handles = [ex.submit(_count(label=f"j{k}")) for k in range(8)]
    waiting = ex.status(handles[-1])
    assert waiting.state == "queued" and waiting.telemetry.get("waiting_for_slot")
    sts = _wait_all(ex, handles)
    assert all(s.state == "done" for s in sts)
    assert _max_overlap(sts) <= 2
    assert sts[0].started_at <= sts[-1].started_at                       # oldest first


def test_c_flow_04_declared_memory_is_kept_within_the_limit_and_a_big_job_runs_alone(tmp_path):
    ex = LocalProcessExecutor(tmp_path / "jobs", max_workers=4, memory_mb=1000.0)
    handles = [ex.submit(_count(memory_mb=600.0)) for _ in range(3)]    # two of them would need 1200 MB
    handles.append(ex.submit(_count(memory_mb=5000.0)))                 # more than the limit: alone, not never
    sts = _wait_all(ex, handles)
    assert all(s.state == "done" for s in sts)
    assert _max_overlap(sts) == 1


def test_c_flow_04_two_executors_on_one_root_share_one_limit(tmp_path):
    a = LocalProcessExecutor(tmp_path / "jobs", max_workers=2)
    b = LocalProcessExecutor(tmp_path / "jobs")                           # reads the root's recorded limit
    assert b.max_workers == 2
    handles = [ex.submit(_count()) for ex in (a, b, a, b, a, b)]
    sts = _wait_all(b, handles)
    assert all(s.state == "done" for s in sts) and _max_overlap(sts) <= 2


def test_c_flow_04_a_job_cancelled_while_it_waits_never_starts(tmp_path):
    ex = LocalProcessExecutor(tmp_path / "jobs", max_workers=1)
    first, second, third = (ex.submit(_count(n=5)) for _ in range(3))
    st = ex.cancel(second)
    assert st.state == "cancelled" and st.started_at is None
    sts = _wait_all(ex, [first, second, third])
    assert [s.state for s in sts] == ["done", "cancelled", "done"]
    assert not (tmp_path / "jobs" / second.job_id / "launch.json").exists()



def test_c_flow_04_while_admission_is_held_reading_and_cancelling_start_nothing(tmp_path):
    from ray_tracing_shapely.flows.executors import hold_admission

    ex = LocalProcessExecutor(tmp_path / "jobs", max_workers=1)
    first, second, third = (ex.submit(_count(n=20, step_s=0.1)) for _ in range(3))
    with hold_admission():
        ex.cancel(first)                                       # its slot frees, and nothing takes it
        deadline = time.time() + 5.0
        while time.time() < deadline and ex.status(second).state == "queued":
            time.sleep(0.1)
        assert ex.status(second).state == "queued" and ex.status(third).state == "queued"
        ex.cancel(third)
    sts = _wait_all(ex, [first, second, third])                 # released: the queue moves again
    assert [s.state for s in sts] == ["cancelled", "done", "cancelled"]
    assert not (tmp_path / "jobs" / third.job_id / "launch.json").exists()


class Queued(SweepSpec):
    """Each configuration: one short job with a start limit far shorter than the queue ahead of it."""

    name = "queued"

    def jobs(self, config, folder, executor_kind):
        # The limit covers a worker's start from its admission; 3 s, since a loaded CI runner
        # (four pytest workers on four vCPUs) took over 1 s. The queue stays twice as long.
        return [Job(f"{JOBS}:count", {"n": 8, "step_s": 0.15}, budget_s=5.0, start_limit_s=3.0, label="short")]

    def merge(self, config, results):
        return {"metrics": {"counted": results[0]["counted"]}}


def test_c_flow_04_waiting_for_a_slot_is_not_failing_to_start(tmp_path):
    ex = LocalProcessExecutor(tmp_path / "jobs", max_workers=1)
    configs = [{"k": k} for k in range(6)]                              # the last waits over 6 s for its slot
    with SweepStore(tmp_path / "s.sqlite") as store:
        out = run_sweep(Queued(), configs, ex, store, tmp_path / "runs", go=True, timeout_s=120.0, poll_s=0.2)
        assert out["failed"] == [] and len(out["stored"]) == 6
        assert out["max_concurrent"] == 1


def test_c_flow_04_limits_are_checked(tmp_path):
    with pytest.raises(ValueError, match="at least 1"):
        LocalProcessExecutor(tmp_path / "jobs", max_workers=0)
    assert LocalProcessExecutor(tmp_path / "other").max_workers >= 1
