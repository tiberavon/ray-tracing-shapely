"""
Python-specific module: tests of the sweep: its store, its flows, resumption and recovery (C-FLOW-03)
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
"""

from __future__ import annotations

import os
import subprocess
import sys
import time

import pytest

pytest.importorskip("transitions")

from ray_tracing_shapely.flows import Job, LocalProcessExecutor  # noqa: E402
from ray_tracing_shapely.flows.executors import Handle, InProcessExecutor, executor_for  # noqa: E402
from ray_tracing_shapely.flows.persistence import read_heartbeats  # noqa: E402
from ray_tracing_shapely.flows.sweep import (  # noqa: E402
    SweepSpec,
    SweepStore,
    _flow_class,
    chunk_limit_s,
    config_id,
    recover_all,
    recover_sweep,
    run_sweep,
    spec_ref,
    sweep_estimate,
)

JOBS = "ray_tracing_shapely.developer_tests._flow_jobs"


class Counting(SweepSpec):
    """Each configuration: ``chunks`` jobs counting to ``n``; ``stuck`` makes one chunk sleep past its limit."""

    name = "counting"

    def jobs(self, config, folder, executor_kind):
        if config.get("stuck"):
            return [Job(f"{JOBS}:deaf", {"s": 60.0}, budget_s=0.1, limit_s=1.0, label="stuck")]
        return [Job(f"{JOBS}:count", {"n": config["n"]}, budget_s=1.0, label=f"chunk {k}")
                for k in range(config["chunks"])]

    def merge(self, config, results):
        total = sum(r["counted"] for r in results)
        return {"metrics": {"total": total, "even": total % 2 == 0},
                "curves": {"counts": [[k, r["counted"]] for k, r in enumerate(results)]},
                "data": {"results": results}}

    def chunks(self, config):
        return 1 if config.get("stuck") else config["chunks"]

    def work_s(self, config, executor_kind):
        return 0.5 * self.chunks(config)


def test_c_flow_03_the_store_and_the_config_ids(tmp_path):
    assert config_id({"a": 1, "b": 2.5}) == config_id({"b": 2.5, "a": 1})
    assert config_id({"a": 1}) != config_id({"a": 2})
    assert chunk_limit_s(None) == 300.0 and chunk_limit_s(100.0) == 1000.0
    with SweepStore(tmp_path / "s.sqlite") as store:
        cid = store.put({"travel": 1.5, "kind": "dome"},
                        {"metrics": {"fwhm_deg": 20.0, "ring": True, "nan": float("nan")},
                         "curves": {"E": [[0.0, 1.0], [0.5, 0.9]]}, "data": {"flux": [[1.0]]}}, run_id="r1")
        assert store.has(cid) and store.ids() == [cid]
        assert store.config(cid) == {"travel": 1.5, "kind": "dome"}
        assert store.metrics(cid) == {"fwhm_deg": 20.0, "ring": 1, "nan": None}
        assert store.curve(cid, "E") == ([0.0, 0.5], [1.0, 0.9])
        assert store.data(cid) == {"flux": [[1.0]]}
        assert store.table(["travel"], ["fwhm_deg"]) == [{"config_id": cid, "travel": 1.5, "fwhm_deg": 20.0}]
        store.put({"travel": 1.5, "kind": "dome"}, {"metrics": {"fwhm_deg": 21.0}})   # put again: replaced
        assert store.ids() == [cid] and store.metrics(cid) == {"fwhm_deg": 21.0}
        store.put_target("FIG. 6A", [0.0, 10.0], [1.0, 0.5])
        assert store.target("FIG. 6A") == ([0.0, 10.0], [1.0, 0.5])
        assert store.query("SELECT value FROM params WHERE name = 'kind'") == [{"value": "dome"}]


def test_c_flow_03_two_configurations_on_local_workers_then_resumed(tmp_path):
    spec, ex = Counting(), LocalProcessExecutor(tmp_path / "jobs")
    configs = [{"n": 3, "chunks": 2}, {"n": 5, "chunks": 1}]
    with SweepStore(tmp_path / "s.sqlite") as store:
        est = run_sweep(spec, configs, ex, store, tmp_path / "runs")
        assert not est["started"] and est["todo"] == 2 and est["estimate"]["jobs"] == 3
        assert store.ids() == []                                   # the estimate sends nothing
        out = run_sweep(spec, configs, ex, store, tmp_path / "runs", go=True, timeout_s=120.0, poll_s=0.2)
        assert out["started"] and out["failed"] == [] and len(out["stored"]) == 2
        rows = {r["n"]: r for r in store.table(["n"], ["total", "even"])}
        assert rows[3]["total"] == 6 and rows[3]["even"] == 1 and rows[5]["total"] == 5
        assert store.curve(config_id(configs[0]), "counts") == ([0.0, 1.0], [3.0, 3.0])
        again = run_sweep(spec, [*configs, {"n": 2, "chunks": 1}], ex, store, tmp_path / "runs")
        assert again["todo"] == 1 and again["skipped"] == 2       # resumed: only what is not stored


def test_c_flow_03_a_chunk_past_its_limit_fails_its_run_and_the_rest_are_stored(tmp_path):
    spec, ex = Counting(), LocalProcessExecutor(tmp_path / "jobs", grace_s=1.0)
    configs = [{"n": 2, "chunks": 1}, {"stuck": True}]
    with SweepStore(tmp_path / "s.sqlite") as store:
        out = run_sweep(spec, configs, ex, store, tmp_path / "runs", go=True, timeout_s=120.0, poll_s=0.2)
        assert len(out["stored"]) == 1 and len(out["failed"]) == 1
        assert out["failed"][0]["config_id"] == config_id({"stuck": True})
        assert store.ids() == [config_id(configs[0])]


def test_c_flow_03_recovery_stores_finished_runs_that_were_not_stored(tmp_path):
    spec, ex = Counting(), LocalProcessExecutor(tmp_path / "jobs")
    configs = [{"n": 4, "chunks": 2}]
    with SweepStore(tmp_path / "a.sqlite") as store:
        run_sweep(spec, configs, ex, store, tmp_path / "runs", go=True, timeout_s=120.0, poll_s=0.2)
    with SweepStore(tmp_path / "b.sqlite") as fresh:              # as if the waiting process had died before storing
        got = recover_sweep(spec, fresh, tmp_path / "runs")
        assert got["finished"] == [config_id(configs[0])] and got["missing"] == []
        assert fresh.metrics(config_id(configs[0]))["total"] == 8
        assert recover_sweep(spec, fresh, tmp_path / "runs")["finished"] == []     # nothing twice


class Inflated(Counting):
    """`Counting` with every chunk budgeted 1000 s: the budget a slowest-kind rate gives a fast scene."""

    name = "inflated"

    def jobs(self, config, folder, executor_kind):
        return [Job(f"{JOBS}:count", {"n": config["n"]}, budget_s=1000.0, label=f"chunk {k}")
                for k in range(config["chunks"])]


@pytest.mark.validation
def test_c_flow_04_a_sweep_says_when_its_budgets_were_inflated(tmp_path):
    ex = LocalProcessExecutor(tmp_path / "jobs")
    with SweepStore(tmp_path / "s.sqlite") as store:
        out = run_sweep(Inflated(), [{"n": 2, "chunks": 2}], ex, store, tmp_path / "runs", go=True,
                        timeout_s=120.0, poll_s=0.2)
        assert len(out["stored"]) == 1
        assert 0.0 < out["budget_ratio"] < 0.1 and "inflated" in out["warnings"][0]


def test_c_flow_04_a_chunk_job_declares_its_measured_memory():
    from ray_tracing_shapely.flows import MEASURED_MEMORY_MB, estimate_memory_mb

    assert estimate_memory_mb("revolved_chunk_job", 250_000) == pytest.approx(630.0)
    assert estimate_memory_mb("revolved_chunk_job") == MEASURED_MEMORY_MB["revolved_chunk_job"][0]
    with pytest.raises(ValueError, match="no memory measured"):
        estimate_memory_mb("nope")


# --- keeping finished chunks (C-FLOW-04) ------------------------------------------------------

class Gappy(Counting):
    """`Counting` whose chunks in ``broken`` never end (they sleep past ``limit_s``): a run that loses some chunks."""

    def __init__(self, broken=(), limit_s=1.0):
        self.broken, self.limit_s = set(broken), limit_s

    def jobs(self, config, folder, executor_kind):
        return [Job(f"{JOBS}:deaf", {"s": 60.0}, budget_s=0.1, limit_s=self.limit_s, label=f"chunk {k}") if k in self.broken
                else Job(f"{JOBS}:count", {"n": config["n"] + k}, budget_s=1.0, label=f"chunk {k}")
                for k in range(config["chunks"])]


def test_c_flow_04_the_store_keeps_chunks_until_their_configuration_is_stored(tmp_path):
    cfg = {"n": 1, "chunks": 3}
    cid = config_id(cfg)
    with SweepStore(tmp_path / "s.sqlite") as store:
        store.put_chunk(cid, 2, {"counted": 7})
        store.put_chunk(cid, 0, {"counted": 5})
        store.put_chunk(cid, 0, {"counted": 6})                    # put again: replaced
        assert store.chunks(cid) == {0: {"counted": 6}, 2: {"counted": 7}} and store.chunks("other") == {}
        store.put(cfg, {"metrics": {"total": 1}}, keep_chunks=True)
        assert len(store.chunks(cid)) == 2
        store.put(cfg, {"metrics": {"total": 1}})                  # stored: its chunks are dropped
        assert store.chunks(cid) == {}


def test_c_flow_04_a_rerun_sends_only_the_chunks_a_failed_run_did_not_finish(tmp_path):
    cfg = {"n": 3, "chunks": 4}
    cid = config_id(cfg)
    # every chunk a worker of its own, and time to end before the broken one is stopped, on a small machine too
    ex = LocalProcessExecutor(tmp_path / "jobs", grace_s=1.0, max_workers=4)
    with SweepStore(tmp_path / "s.sqlite") as store:
        first = run_sweep(Gappy(broken={1}, limit_s=10.0), [cfg], ex, store, tmp_path / "runs", go=True, timeout_s=120.0, poll_s=0.2)
        assert first["stored"] == [] and len(first["failed"]) == 1 and first["jobs_sent"] == 4
        assert {k: r["counted"] for k, r in store.chunks(cid).items()} == {0: 3, 2: 5, 3: 6}
        again = run_sweep(Gappy(), [cfg], ex, store, tmp_path / "runs", go=True, timeout_s=120.0, poll_s=0.2)
        assert again["stored"] == [cid] and again["jobs_sent"] == 1 and again["chunks_kept"] == 3
        assert store.curve(cid, "counts") == ([0.0, 1.0, 2.0, 3.0], [3.0, 4.0, 5.0, 6.0])     # in chunk order
        assert store.metrics(cid)["total"] == 18 and store.chunks(cid) == {}


def test_c_flow_04_a_chunk_done_when_another_is_seen_to_fail_is_kept(tmp_path):
    """The broken chunk is the first of the group, so it is seen before the ones that ended."""
    ex = LocalProcessExecutor(tmp_path / "jobs", grace_s=1.0, max_workers=3)
    flow = _flow_class()(Gappy(broken={0}, limit_s=10.0), {"n": 3, "chunks": 3}, ex, tmp_path / "runs")
    flow.begin()
    handles = [Handle.from_dict(h) for h in flow.job["group"]]
    end = time.time() + 60.0
    while not all(ex.status(h).ended for h in handles) and time.time() < end:    # the flow itself is not polled
        time.sleep(0.2)
    flow.poll()
    assert flow.is_finished and flow.state != "done"
    assert {k: r["counted"] for k, r in flow.finished_chunks().items()} == {1: 4, 2: 5}


def test_c_flow_04_a_configuration_whose_chunks_are_all_kept_is_merged_without_a_job(tmp_path):
    cfg = {"n": 2, "chunks": 2}
    with SweepStore(tmp_path / "s.sqlite") as store:
        for k in range(2):
            store.put_chunk(config_id(cfg), k, {"counted": 10 + k})
        out = run_sweep(Counting(), [cfg], LocalProcessExecutor(tmp_path / "jobs"), store, tmp_path / "runs",
                        go=True, timeout_s=30.0, poll_s=0.2)
        assert out["stored"] == [config_id(cfg)] and out["jobs_sent"] == 0 and out["chunks_kept"] == 2
        assert store.metrics(config_id(cfg))["total"] == 21


def test_c_flow_04_recovery_keeps_the_chunks_of_a_run_left_unfinished(tmp_path):
    cfg = {"n": 2, "chunks": 3}
    cid = config_id(cfg)
    ex = LocalProcessExecutor(tmp_path / "jobs")
    flow = _flow_class()(Gappy(broken={1}), cfg, ex, tmp_path / "runs")
    flow.jobs[1].limit_s = 60.0                                    # it stays running: the waiter is what dies
    flow.begin()
    handles = flow.job["group"]
    deadline = time.time() + 60.0
    while time.time() < deadline and [ex.status(Handle.from_dict(handles[k])).state for k in (0, 2)] != ["done"] * 2:
        time.sleep(0.2)
    flow.poll()                                                    # the heartbeat says simulating, then nobody polls
    try:
        with SweepStore(tmp_path / "s.sqlite") as store:
            got = recover_sweep(Gappy(), store, tmp_path / "runs")
            assert got["recovered"] == [] and got["partial"] == [
                {"run_id": flow.run_id, "config_id": cid, "kept": [0, 2], "missing": [1], "running": [1],
                 "cancelled": []}]
            assert {k: r["counted"] for k, r in store.chunks(cid).items()} == {0: 2, 2: 4}
            out = run_sweep(Gappy(), [cfg], ex, store, tmp_path / "runs2", go=True, timeout_s=120.0, poll_s=0.2)
            assert out["jobs_sent"] == 1 and store.metrics(cid)["total"] == 9
    finally:
        flow.cancel("test over")


# --- where work survives, and the restart (C-FLOW-04) ----------------------------------------

def test_c_flow_04_every_executor_says_whether_its_jobs_outlive_the_session(tmp_path):
    from ray_tracing_shapely.flows.budgets import over_budget_question
    from ray_tracing_shapely.flows.modal_executor import ModalExecutor

    assert InProcessExecutor.survives_session is False and LocalProcessExecutor.survives_session is False
    assert ModalExecutor.survives_session is True
    big = [{"n": 1, "chunks": 20_000}]                              # 10,000 core-seconds
    local = sweep_estimate(Counting(), big, "local_process")
    assert local["survives_session"] is False and "die with the session" in local["warnings"][0]
    assert sweep_estimate(Counting(), big, "modal")["warnings"] == []
    assert sweep_estimate(Counting(), [{"n": 1, "chunks": 2}], "local_process")["warnings"] == []   # short: no warning
    with SweepStore(tmp_path / "s.sqlite") as store:
        gate = run_sweep(Counting(), big, LocalProcessExecutor(tmp_path / "jobs"), store, tmp_path / "runs")
        assert not gate["started"] and gate["warnings"] == local["warnings"]
    assert "die with the session" in over_budget_question("simulate_2d_ray", 5e7, executor="local_process")
    assert "die with the session" not in over_budget_question("simulate_2d_ray", 5e7, executor="modal")


class OneShortTwoLong(Counting):
    """Chunk 0 ends at once; chunks 1 and 2 count for a minute (cancellable)."""

    def jobs(self, config, folder, executor_kind):
        return [Job(f"{JOBS}:count", {"n": 1 if k == 0 else 60, "step_s": 0.0 if k == 0 else 1.0}, budget_s=60.0,
                    label=f"chunk {k}") for k in range(3)]

    def chunks(self, config):
        return 3


WAITER = """
import sys
from pathlib import Path
from ray_tracing_shapely.flows import LocalProcessExecutor
from ray_tracing_shapely.flows.sweep import SweepStore, run_sweep
from ray_tracing_shapely.developer_tests.test_flows_sweep import OneShortTwoLong
tmp = Path(sys.argv[1])
with SweepStore(tmp / "s.sqlite") as store:
    run_sweep(OneShortTwoLong(), [{"n": 0, "chunks": 3}], LocalProcessExecutor(tmp / "jobs", max_workers=1), store,
              tmp / "runs", go=True, timeout_s=600.0, poll_s=0.2)
"""


def test_c_flow_04_recover_all_after_the_waiter_died(tmp_path):
    cfg = {"n": 0, "chunks": 3}
    cid = config_id(cfg)
    waiter = subprocess.Popen([sys.executable, "-c", WAITER, str(tmp_path)])
    try:
        # until chunk 0 is kept and chunk 1 runs: chunk 1 starts only once chunk 0's worker has exited,
        # which on a loaded machine can be after chunk 0 is kept; killed before that, chunk 1 is queued
        # and recover_all rightly cancels it
        deadline = time.time() + 90.0
        while time.time() < deadline:
            if (tmp_path / "s.sqlite").exists():
                with SweepStore(tmp_path / "s.sqlite") as store:
                    kept = bool(store.chunks(cid))
                group = [h for hb in read_heartbeats(tmp_path / "runs").values()
                         for h in ((hb.get("detail") or {}).get("job") or {}).get("group") or []]
                if kept and len(group) == 3:
                    handle = Handle.from_dict(group[1])
                    if executor_for(handle).status(handle).state == "running":
                        break
            time.sleep(0.3)
        else:
            pytest.fail("chunk 0 was never kept with chunk 1 running")
    finally:
        waiter.kill()                                             # the session's end, for the waiter
        waiter.wait()
    got = recover_all([tmp_path / "runs"])
    assert got["runs"] == 1 and got["unresolved"] == []
    (sweep,) = got["sweeps"]
    assert sweep["spec"].endswith(":OneShortTwoLong") and sweep["to_rerun"] == [cid]
    (part,) = sweep["partial"]
    assert part["kept"] == [0] and part["running"] == [1] and part["cancelled"] == [2]   # nobody would collect 2
    assert any("still running" in n for n in got["next"]) and any("rerun" in n for n in got["next"])
    for hb in read_heartbeats(tmp_path / "runs").values():          # the test's end: stop chunk 1
        for h in hb["detail"]["job"]["group"]:
            handle = Handle.from_dict(h)
            executor_for(handle).cancel(handle)


def test_c_flow_04_recover_all_names_a_spec_it_cannot_import(tmp_path):
    class Local(Counting):
        pass

    cfg = {"n": 2, "chunks": 1}
    with SweepStore(tmp_path / "s.sqlite") as store:
        run_sweep(Local(), [cfg], LocalProcessExecutor(tmp_path / "jobs"), store, tmp_path / "runs", go=True,
                  timeout_s=60.0, poll_s=0.2)
    got = recover_all([tmp_path / "runs"])
    assert got["sweeps"] == [] and "pass it in specs" in got["unresolved"][0]["reason"]
    got = recover_all([tmp_path / "runs"], specs=[Local()])
    assert got["unresolved"] == [] and got["sweeps"][0]["to_rerun"] == []
    assert got["next"] == ["nothing to do: every sweep found is stored"]
