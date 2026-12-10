"""
Python-specific module: a sweep of configurations, each a flow of chunk jobs, kept in one store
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
PYTHON-SPECIFIC MODULE: sweep (C-FLOW-03)
===============================================================================
Many configurations of one simulation, each traced in chunks on any executor
(this process, local workers, Modal), merged, and kept in one SQLite file
that a notebook and an agent read.

What a sweep simulates is a `SweepSpec`: the jobs of one configuration, how
their results merge into metrics and curves, and how long a configuration
should take. A configuration is a plain JSON dict; its id is a hash of it
(`config_id`), so a configuration put twice is one row.

    SweepSpec         what one configuration's jobs are and how they merge
    SweepConfigFlow   one configuration: start -> simulating -> done; its chunks
                      sent as one group (`ObservableFlow.submit_group`), merged
                      on done, written to the run's result.json and data.json
    run_sweep         the configurations not yet stored: an estimate first (and
                      nothing more unless ``go``), then every chunk sent at once,
                      one flow per configuration, waited on through their records
                      (`wait_all`), each finished one stored
    recover_sweep     a sweep whose waiting process died: runs that finished but
                      were not stored, then runs stuck in ``simulating`` whose
                      chunks all finished, read back from their executor
    SweepStore        the SQLite file: configs, params, metrics, curves, data, targets

Each chunk carries a hard limit (`chunk_limit_s`, ten times its budget and at
least five minutes): a container that falls silent fails its run in minutes
instead of holding the sweep to its timeout. The sweep stores the rest, and a
second run sends only what is missing.

Everything here but `SweepConfigFlow` and the functions that start flows needs
only the standard library, so reading a store loads nothing else.
===============================================================================
"""

from __future__ import annotations

import hashlib
import importlib
import json
import math
import os
import sqlite3
import time
from pathlib import Path
from typing import Any, Callable, Dict, List, Mapping, Optional, Sequence, Tuple

from . import persistence
from .budgets import JOB_START_S, MODAL_PER_JOB_S
from .executors import Handle, Job, executor_for, hold_admission, pid_alive, session_warning, survives_session

#: A chunk's hard limit: this many times its budget, and at least CHUNK_LIMIT_MIN_S.
CHUNK_LIMIT_FACTOR, CHUNK_LIMIT_MIN_S = 10.0, 300.0
#: Modal: what each job adds to the bill beyond its own work (a cold start, then the idle window), and
#: the containers assumed at once, for the estimate.
MODAL_OVERHEAD_S_PER_JOB = 25.0
CONTAINERS_ASSUMED = 100

STATES = ["start", "simulating", "done"]
TRANSITIONS = [
    {"trigger": "begin", "source": "start", "dest": "simulating"},
    {"trigger": "simulated", "source": "simulating", "dest": "done"},
]


def config_id(config: Mapping[str, Any]) -> str:
    """A configuration's id: the first 16 hex digits of the SHA-1 of its canonical JSON."""
    return hashlib.sha1(json.dumps(config, sort_keys=True, separators=(",", ":")).encode()).hexdigest()[:16]


#: A sweep whose jobs ran in less than this share of their budgets is warned about (`run_sweep`).
BUDGET_RATIO_LOW = 0.1


def chunk_limit_s(budget_s: Optional[float]) -> float:
    return max(CHUNK_LIMIT_FACTOR * float(budget_s or 0.0), CHUNK_LIMIT_MIN_S)


class SweepSpec:
    """What a sweep simulates. Subclass it and give ``name``, `jobs` and `merge`.

    Attributes:
        name: The flows' name; their runs go in ``base_dir`` under it.
    """

    name = "sweep"

    def jobs(self, config: Dict[str, Any], folder: Path, executor_kind: str) -> List[Job]:
        """The configuration's jobs (its chunks), with any files they read written into ``folder``.
        Each job's ``budget_s`` should be set; its ``limit_s``, if left None, is `chunk_limit_s` of it."""
        raise NotImplementedError

    def merge(self, config: Dict[str, Any], results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """The chunks' results as ``{"metrics": {name: number}, "curves": {name: [[x, y], ...]},
        "data": any JSON}``: the metrics and curves go into the store's tables, the data whole."""
        raise NotImplementedError

    def chunks(self, config: Dict[str, Any]) -> int:
        """How many jobs the configuration has (for the estimate)."""
        return 1

    def work_s(self, config: Dict[str, Any], executor_kind: str) -> float:
        """The core-seconds of work the configuration takes where ``executor_kind`` runs (for the estimate)."""
        return 0.0


# --- the store ------------------------------------------------------------------------------

SCHEMA = """
CREATE TABLE IF NOT EXISTS configs (
    config_id TEXT PRIMARY KEY, params_json TEXT, run_id TEXT, run_dir TEXT, executor TEXT, chunks INTEGER,
    cost_usd_est REAL, wall_s REAL, commits TEXT, stored_at REAL);
CREATE TABLE IF NOT EXISTS params (config_id TEXT, name TEXT, value, PRIMARY KEY (config_id, name));
CREATE TABLE IF NOT EXISTS metrics (config_id TEXT, name TEXT, value, PRIMARY KEY (config_id, name));
CREATE TABLE IF NOT EXISTS curves (config_id TEXT, curve TEXT, x REAL, y REAL);
CREATE INDEX IF NOT EXISTS curves_by_config ON curves (config_id, curve);
CREATE TABLE IF NOT EXISTS data (config_id TEXT PRIMARY KEY, json TEXT);
CREATE TABLE IF NOT EXISTS targets (name TEXT, x REAL, y REAL);
CREATE TABLE IF NOT EXISTS chunks (config_id TEXT, k INTEGER, json TEXT, stored_at REAL, PRIMARY KEY (config_id, k));
"""


def _scalar(v: Any) -> Any:
    """A value as SQLite keeps it: numbers and text as they are, NaN as NULL, anything else as JSON."""
    if isinstance(v, bool):
        return int(v)
    if isinstance(v, float) and math.isnan(v):
        return None
    if v is None or isinstance(v, (int, float, str)):
        return v
    return json.dumps(v, sort_keys=True)


class SweepStore:
    """The sweep's SQLite file.

    Tables: ``configs`` (one row a configuration: where and how it ran), ``params`` and
    ``metrics`` (name, value rows: any parameter or metric, queried by name), ``curves``
    (named x, y curves), ``data`` (the merged result, whole, as JSON), ``targets`` (named
    reference curves, such as digitised figures), ``chunks`` (the results of the chunks that finished,
    one row a chunk, kept until their configuration is stored: a rerun sends only the others, C-FLOW-04).
    """

    def __init__(self, path: Path) -> None:
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.conn = sqlite3.connect(self.path)
        self.conn.executescript(SCHEMA)

    def close(self) -> None:
        self.conn.close()

    def __enter__(self) -> "SweepStore":
        return self

    def __exit__(self, *_a: Any) -> None:
        self.close()

    def has(self, cid: str) -> bool:
        return self.conn.execute("SELECT 1 FROM configs WHERE config_id = ?", (cid,)).fetchone() is not None

    def put(self, config: Mapping[str, Any], merged: Mapping[str, Any], *, run_id: str = "", run_dir: str = "",
            executor: str = "", chunks: int = 0, cost_usd_est: Optional[float] = None,
            wall_s: Optional[float] = None, commits: Sequence[str] = (), keep_chunks: bool = False) -> str:
        """A finished configuration (``merged`` as `SweepSpec.merge` returns it); its id. Replaces any earlier row.
        Its kept chunks are dropped, unless ``keep_chunks``."""
        cid = config_id(config)
        with self.conn:
            tables = ["configs", "params", "metrics", "curves", "data"] + ([] if keep_chunks else ["chunks"])
            for table in tables:
                self.conn.execute(f"DELETE FROM {table} WHERE config_id = ?", (cid,))
            self.conn.execute("INSERT INTO configs VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)",
                              (cid, json.dumps(config, sort_keys=True), run_id, run_dir, executor, chunks,
                               cost_usd_est, wall_s, ",".join(sorted({str(c) for c in commits})), time.time()))
            self.conn.executemany("INSERT INTO params VALUES (?, ?, ?)",
                                  [(cid, k, _scalar(v)) for k, v in config.items()])
            self.conn.executemany("INSERT INTO metrics VALUES (?, ?, ?)",
                                  [(cid, k, _scalar(v)) for k, v in (merged.get("metrics") or {}).items()])
            self.conn.executemany("INSERT INTO curves VALUES (?, ?, ?, ?)",
                                  [(cid, name, float(x), float(y)) for name, pts in (merged.get("curves") or {}).items()
                                   for x, y in pts])
            if merged.get("data") is not None:
                self.conn.execute("INSERT INTO data VALUES (?, ?)", (cid, json.dumps(merged["data"])))
        return cid

    def put_chunk(self, cid: str, k: int, result: Any) -> None:
        """Keep chunk ``k`` of configuration ``cid`` (its job's result, as JSON); replaces an earlier one."""
        with self.conn:
            self.conn.execute("INSERT OR REPLACE INTO chunks VALUES (?, ?, ?, ?)",
                              (cid, int(k), json.dumps(result), time.time()))

    def chunks(self, cid: str) -> Dict[int, Any]:
        """The kept chunks of configuration ``cid``: chunk index to result."""
        rows = self.conn.execute("SELECT k, json FROM chunks WHERE config_id = ? ORDER BY k", (cid,)).fetchall()
        return {int(k): json.loads(j) for k, j in rows}

    def drop_chunks(self, cid: str) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM chunks WHERE config_id = ?", (cid,))

    def config(self, cid: str) -> Dict[str, Any]:
        row = self.conn.execute("SELECT params_json FROM configs WHERE config_id = ?", (cid,)).fetchone()
        if row is None:
            raise KeyError(cid)
        return json.loads(row[0])

    def ids(self) -> List[str]:
        return [r[0] for r in self.conn.execute("SELECT config_id FROM configs ORDER BY stored_at")]

    def metrics(self, cid: str) -> Dict[str, Any]:
        return dict(self.conn.execute("SELECT name, value FROM metrics WHERE config_id = ?", (cid,)).fetchall())

    def curve(self, cid: str, name: str) -> Tuple[List[float], List[float]]:
        rows = self.conn.execute("SELECT x, y FROM curves WHERE config_id = ? AND curve = ? ORDER BY rowid",
                                 (cid, name)).fetchall()
        return [r[0] for r in rows], [r[1] for r in rows]

    def data(self, cid: str) -> Any:
        row = self.conn.execute("SELECT json FROM data WHERE config_id = ?", (cid,)).fetchone()
        return None if row is None else json.loads(row[0])

    def table(self, params: Sequence[str] = (), metrics: Sequence[str] = (),
              where: Optional[Callable[[Dict[str, Any]], bool]] = None) -> List[Dict[str, Any]]:
        """One row a configuration: its id, the named parameters and metrics (None where it has none),
        those for which ``where(row)`` is true, in the order they were stored."""
        out = []
        for cid in self.ids():
            p = self.config(cid)
            m = self.metrics(cid)
            row = {"config_id": cid, **{k: p.get(k) for k in params}, **{k: m.get(k) for k in metrics}}
            if where is None or where(row):
                out.append(row)
        return out

    def put_target(self, name: str, xs: Sequence[float], ys: Sequence[float]) -> None:
        with self.conn:
            self.conn.execute("DELETE FROM targets WHERE name = ?", (name,))
            self.conn.executemany("INSERT INTO targets VALUES (?, ?, ?)",
                                  [(name, float(x), float(y)) for x, y in zip(xs, ys, strict=True)])

    def target(self, name: str) -> Tuple[List[float], List[float]]:
        rows = self.conn.execute("SELECT x, y FROM targets WHERE name = ? ORDER BY rowid", (name,)).fetchall()
        return [r[0] for r in rows], [r[1] for r in rows]

    def query(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        cur = self.conn.execute(sql, params)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r, strict=True)) for r in cur.fetchall()]


# --- one configuration as a flow ------------------------------------------------------------

def _flow_class() -> type:
    from .flow_base import ObservableFlow

    class SweepConfigFlow(ObservableFlow):
        """One configuration of a sweep: its chunks as one group of jobs, merged on done.

        ``kept`` (chunk index to result: chunks an earlier run finished) are not sent again; the jobs
        sent are the others, ``job_index`` maps each to its chunk, and the merge takes all of them in
        chunk order.
        """

        PURPOSE = "One configuration of a sweep: its chunks as jobs on an executor, merged into metrics and curves."

        def __init__(self, spec: SweepSpec, config: Dict[str, Any], executor: Any, base_dir: Path, *,
                     render_svg: bool = False, kept: Optional[Mapping[int, Any]] = None) -> None:
            self.spec, self.config, self.executor = spec, dict(config), executor
            self.kept = {int(k): v for k, v in (kept or {}).items()}
            self.config_id = config_id(self.config)
            super().__init__(spec.name, STATES, TRANSITIONS, "start", Path(base_dir), render_svg=render_svg)
            self.folder = persistence.run_dir(self.base_dir, self.run_id)
            kind = getattr(executor, "kind", "in_process")
            self.all_jobs = spec.jobs(self.config, self.folder, kind)
            self.job_index = [k for k in range(len(self.all_jobs)) if k not in self.kept]
            self.jobs = [self.all_jobs[k] for k in self.job_index]
            for j in self.jobs:
                if j.limit_s is None:
                    j.limit_s = chunk_limit_s(j.budget_s)
            self.update_detail(config=self.config, config_id=self.config_id, chunks=len(self.all_jobs),
                               chunk_index=self.job_index, kept=sorted(self.kept), executor=kind)

        def finished_chunks(self) -> Dict[int, Any]:
            """The chunks this run has seen done so far, by chunk index (the kept ones not included)."""
            return {self.job_index[i]: r for i, r in getattr(self, "_group_results", {}).items()}

        def on_enter_simulating(self, *_a: Any, **_k: Any) -> None:
            self.submit_group(self.executor, self.jobs, on_done="simulated", label="chunks")

        def on_enter_done(self, sent: List[Dict[str, Any]], *_a: Any, **_k: Any) -> None:
            by_k = dict(self.kept)
            by_k.update(zip(self.job_index, sent))
            results = [by_k[k] for k in range(len(self.all_jobs))]
            merged = self.spec.merge(self.config, results)
            data_path = self.folder / "data.json"
            data_path.write_text(json.dumps(merged.get("data")), encoding="utf-8")
            commits = sorted({str(r["commit"]) for r in results if isinstance(r, dict) and r.get("commit")})
            self.emit_event(message=f"{len(results)} chunks merged ({len(self.kept)} kept from an earlier run)")
            self.finish({"config": self.config, "config_id": self.config_id, "metrics": merged.get("metrics") or {},
                         "curves": merged.get("curves") or {}, "data_path": str(data_path), "chunks": len(results),
                         "commits": commits})

    return SweepConfigFlow


def __getattr__(name: str) -> Any:
    if name == "SweepConfigFlow":            # built on first use: it needs the flows extra
        return _flow_class()
    raise AttributeError(name)


def spec_ref(spec: SweepSpec) -> str:
    """``module:qualname`` of the spec's class: what a run records, so `recover_all` can rebuild it."""
    return f"{type(spec).__module__}:{type(spec).__qualname__}"


def _import_spec(ref: str) -> Tuple[Optional[SweepSpec], str]:
    """The spec a run recorded, built with no arguments; or None and why not."""
    module, _, qualname = ref.partition(":")
    if not module or not qualname or module == "__main__" or "<locals>" in qualname:
        return None, f"{ref!r} cannot be imported (defined in a script, a notebook or a function): pass it in specs"
    try:
        obj: Any = importlib.import_module(module)
        for part in qualname.split("."):
            obj = getattr(obj, part)
        return obj(), ""
    except Exception as e:  # noqa: BLE001 -- the reason is the answer
        return None, f"{ref!r} could not be built: {type(e).__name__}: {e}; pass it in specs"


def _read_result(base_dir: Path, run_id: str) -> Optional[Dict[str, Any]]:
    return (persistence.read_result(base_dir, run_id) or {}).get("result")


def _merged_from_result(r: Mapping[str, Any]) -> Dict[str, Any]:
    path = Path(r["data_path"])
    data = json.loads(path.read_text(encoding="utf-8")) if path.exists() else None
    return {"metrics": r.get("metrics"), "curves": r.get("curves"), "data": data}


class Presubmitted:
    """An executor whose jobs were already sent (`submit_many`): ``submit`` hands back their handles,
    and there is no ``submit_many``, so `submit_group` does not send them again."""

    def __init__(self, executor: Any) -> None:
        self._executor = executor
        self.kind = executor.kind
        self.default_start_limit_s = getattr(executor, "default_start_limit_s", None)

    def submit(self, job: Job) -> Handle:
        return self._executor.submit(job)

    def __getattr__(self, name: str) -> Any:
        if name == "submit_many":
            raise AttributeError(name)
        return getattr(self._executor, name)


def sweep_estimate(spec: SweepSpec, configs: Sequence[Dict[str, Any]], executor_kind: str) -> Dict[str, Any]:
    """What the configurations should cost and take where ``executor_kind`` runs: jobs, core-seconds,
    the wall time, and on Modal the dollars (its published rates, 1 core and 2 GiB a job); whether the
    jobs outlive the session that starts them (``survives_session``), and ``warnings``: a wall time past
    `SESSION_WARN_S` on workers that do not (C-FLOW-04)."""
    jobs = sum(spec.chunks(c) for c in configs)
    core_s = float(sum(spec.work_s(c, executor_kind) for c in configs))
    out: Dict[str, Any] = {"configurations": len(configs), "jobs": jobs, "core_s": core_s}
    if executor_kind == "modal":
        from .modal_executor import CPU_USD_PER_CORE_S, MEMORY_USD_PER_GIB_S

        usd = CPU_USD_PER_CORE_S + 2.0 * MEMORY_USD_PER_GIB_S
        out["usd_est"] = (core_s + MODAL_OVERHEAD_S_PER_JOB * jobs) * usd
        out["wall_s_est"] = core_s / min(CONTAINERS_ASSUMED, max(1, jobs)) + JOB_START_S["modal"] + MODAL_PER_JOB_S * jobs
    else:
        out["wall_s_est"] = core_s / max(1, (os.cpu_count() or 1) - 1) + JOB_START_S.get(executor_kind, 0.0)
    out["survives_session"] = survives_session(executor_kind)
    warning = session_warning(executor_kind, out["wall_s_est"])
    out["warnings"] = [warning] if warning else []
    return out


def _max_overlap(intervals: Sequence[Tuple[float, float]]) -> int:
    edges = sorted([(a, 1) for a, _ in intervals] + [(b, -1) for _, b in intervals])
    best = now = 0
    for _, step in edges:
        now += step
        best = max(best, now)
    return best


def _group_telemetry(group: Sequence[Mapping[str, Any]]) -> Tuple[List[Tuple[float, float]], float]:
    intervals, cost = [], 0.0
    for h in group:
        handle = Handle.from_dict(dict(h))
        st = executor_for(handle).status(handle)
        if st.started_at and st.finished_at:
            intervals.append((st.started_at, st.finished_at))
        cost += float((st.telemetry or {}).get("cost_usd_est") or 0.0)
    return intervals, cost


#: How long `run_sweep` follows its flows between two looks at what to start, store and stop.
SWEEP_SLICE_S = 5.0
#: The sweep's own stall limit, by default (C-FLOW-04): this many times its largest chunk budget, and at
#: least `SWEEP_STALL_MIN_S`, with nothing advancing (no chunk done, no progress reported, nothing stored).
SWEEP_STALL_FACTOR = 3.0
SWEEP_STALL_MIN_S = 120.0


def _progress_tokens(flows: Sequence[Any]) -> Tuple[Any, ...]:
    """What has advanced in the running flows: each job's state and its last progress report."""
    out = []
    for f in flows:
        job = f.job or {}
        out.append((f.run_id, (job.get("progress") or {}).get("done")))
        for h in job.get("group") or ([job["handle"]] if job.get("handle") else []):
            try:
                handle = Handle.from_dict(h)
                st = executor_for(handle).status(handle)
            except Exception:  # noqa: BLE001 -- an unreachable job advances nothing
                continue
            p = st.progress or {}
            out.append((handle.job_id, st.state, p.get("done"), p.get("at")))
    return tuple(out)


def run_sweep(spec: SweepSpec, configs: Sequence[Dict[str, Any]], executor: Any, store: SweepStore, base_dir: Path,
              *, go: bool = False, timeout_s: float = 3600.0, poll_s: float = 2.0,
              on_change: Optional[Callable[[Any, Dict[str, Any]], None]] = None,
              stall_s: Optional[float] = None, max_in_flight: Optional[int] = None) -> Dict[str, Any]:
    """Run the configurations not yet in ``store``; with ``go`` False, only say what it would take.

    Configurations start while the jobs in flight fit ``max_in_flight`` (None: the executor's own
    ``max_in_flight``, e.g. `ModalExecutor`'s, under its plan's container limit; an executor without one,
    such as `LocalProcessExecutor`, which admits its jobs itself, gets every configuration at once). Each
    configuration is **stored as soon as it ends**, so a waiter that dies loses nothing that finished, and
    each chunk is **kept as soon as it is seen done** (`SweepStore.chunks`): a rerun of a configuration
    that did not end sends only the chunks it lacks, and merges them with the kept ones in chunk order. If
    nothing advances for ``stall_s`` (no chunk done, no progress reported, nothing stored; None:
    `SWEEP_STALL_FACTOR` times the largest chunk budget, at least `SWEEP_STALL_MIN_S`), the sweep cancels
    the configurations still running and stops (C-FLOW-04).

    Returns:
        ``todo``, ``skipped``, ``estimate``, ``started``, ``warnings`` (the estimate's: work that outlives
        no session, past `SESSION_WARN_S`, on an executor whose jobs die with it); once run: ``submit_s``, ``wall_s``,
        ``jobs_sent``, ``chunks_kept`` (chunks taken from the store instead of sent),
        ``stored`` (config ids), ``failed`` (run ids, configs and states: ``stalled`` for those the
        watchdog stopped), ``not_started`` (config ids never sent, after a stall or the timeout),
        ``stalled`` (whether the watchdog stopped the sweep), ``behind`` (run ids flagged behind their
        budget), ``max_in_flight``, ``max_concurrent`` (jobs running at once), ``job_run_s`` (the jobs'
        own run times, summed), ``cost_usd_est``, ``budget_ratio`` (the stored configurations' job run
        times over their jobs' budgets: the hard limits and the over-budget flags are built on those
        budgets, so a ratio far under 1 means they fire late) and ``warnings`` (a ratio under
        `BUDGET_RATIO_LOW` or over 1).
    """
    from .flow_base import wait_all

    todo = [dict(c) for c in configs if not store.has(config_id(c))]
    kind = getattr(executor, "kind", "in_process")
    out: Dict[str, Any] = {"todo": len(todo), "skipped": len(configs) - len(todo),
                           "estimate": sweep_estimate(spec, todo, kind), "started": False}
    out["warnings"] = list(out["estimate"]["warnings"])
    if not go or not todo:
        return out
    t0 = time.time()
    deadline = t0 + timeout_s
    flow_cls = _flow_class()
    limit = max_in_flight if max_in_flight is not None else getattr(executor, "max_in_flight", None)
    queue: List[Dict[str, Any]] = list(todo)
    active: List[Any] = []
    in_flight, max_budget = 0, 0.0
    groups: Dict[str, List[Dict[str, Any]]] = {}
    intervals: List[Tuple[float, float]] = []
    stored: List[str] = []
    failed: List[Dict[str, Any]] = []
    behind: List[str] = []
    cost, run_s, budget_s = 0.0, 0.0, 0.0
    submit_s: Optional[float] = None
    stalled = False
    last_tokens: Tuple[Any, ...] = ()
    last_advance = time.time()
    jobs_sent, chunks_kept = 0, 0
    saved: Dict[str, set] = {}

    def keep(f: Any) -> None:
        """Put in the store the chunks of ``f`` seen done since the last call."""
        done = saved.setdefault(f.run_id, set())
        for k, r in f.finished_chunks().items():
            if k not in done:
                store.put_chunk(f.config_id, k, r)
                done.add(k)

    def collect(f: Any, state: Optional[str]) -> None:
        nonlocal cost, run_s, budget_s
        iv, f_cost = _group_telemetry(groups.get(f.run_id, []))
        intervals.extend(iv)
        r = _read_result(f.base_dir, f.run_id)
        if r is None:
            failed.append({"run_id": f.run_id, "config_id": f.config_id, "state": state})
            return
        stored.append(store.put(f.config, _merged_from_result(r), run_id=f.run_id, run_dir=str(f.folder),
                                executor=kind, chunks=r.get("chunks", 0), cost_usd_est=f_cost or None,
                                wall_s=sum(b - a for a, b in iv) or None, commits=r.get("commits") or ()))
        cost += f_cost
        if iv and all(j.budget_s for j in f.jobs):
            run_s += sum(b - a for a, b in iv)
            budget_s += sum(float(j.budget_s) for j in f.jobs)

    while queue or active:
        batch: List[Any] = []
        while queue:
            kept = store.chunks(config_id(queue[0]))
            n_chunks = spec.chunks(queue[0])
            if kept and all(k in kept for k in range(n_chunks)):   # every chunk kept: merge, send nothing
                cfg = queue.pop(0)
                results = [kept[k] for k in range(n_chunks)]
                stored.append(store.put(cfg, spec.merge(cfg, results), executor=kind, chunks=n_chunks,
                                        commits=[str(r["commit"]) for r in results if isinstance(r, dict) and r.get("commit")]))
                chunks_kept += n_chunks
                last_advance = time.time()
                continue
            need = n_chunks - len([k for k in kept if k < n_chunks])
            if limit is not None and (active or batch) and in_flight + need > limit:
                break
            f = flow_cls(spec, queue.pop(0), executor, base_dir, kept=kept)
            f.update_detail(store=str(Path(store.path).resolve()), spec=spec_ref(spec))   # for recover_all
            chunks_kept += len(f.kept)
            jobs_sent += len(f.jobs)
            batch.append(f)
            in_flight += len(f.jobs)
            max_budget = max([max_budget, *[float(j.budget_s or 0.0) for j in f.jobs]])
        if batch:
            view = executor
            if hasattr(executor, "submit_many"):
                executor.submit_many([j for f in batch for j in f.jobs])
                view = Presubmitted(executor)
            for f in batch:
                f.executor = view
                f.begin()
                groups[f.run_id] = list((f.job or {}).get("group") or [])
            active.extend(batch)
            last_advance = time.time()                    # new work sent is a step forward
            if submit_s is None:
                submit_s = time.time() - t0
        if time.time() >= deadline:
            break
        if not active:                                     # only configurations merged from kept chunks
            continue
        waited = wait_all(active, min(SWEEP_SLICE_S, max(0.0, deadline - time.time())), poll_s=poll_s,
                          on_change=on_change)
        still = []
        for f in active:
            keep(f)
            w = waited.get(f.run_id, {})
            if "behind" in (w.get("attention") or []) and f.run_id not in behind:
                behind.append(f.run_id)
            if w.get("waiting", True) and not f.is_finished:
                still.append(f)
                continue
            collect(f, w.get("state", f.state))
            in_flight -= len(f.jobs)
            last_advance = time.time()
        active = still
        tokens = _progress_tokens(active)
        if tokens != last_tokens:
            last_tokens, last_advance = tokens, time.time()
        limit_s = stall_s if stall_s is not None else max(SWEEP_STALL_MIN_S, SWEEP_STALL_FACTOR * max_budget)
        if active and time.time() - last_advance > limit_s:
            reason = f"sweep stalled: nothing advanced for {time.time() - last_advance:.0f} s (limit {limit_s:.0f} s)"
            for f in active:
                keep(f)
                f.cancel(reason)
                collect(f, "stalled")
            active, stalled = [], True
            break
    for f in active:                                       # the timeout: still waiting, not stored
        keep(f)
        collect(f, f.state)
    out.update(started=True, submit_s=submit_s or 0.0, wall_s=time.time() - t0, stored=stored, failed=failed,
               jobs_sent=jobs_sent, chunks_kept=chunks_kept,
               not_started=[config_id(c) for c in queue], stalled=stalled, behind=behind, max_in_flight=limit,
               max_concurrent=_max_overlap(intervals), job_run_s=sum(b - a for a, b in intervals), cost_usd_est=cost)
    ratio = run_s / budget_s if budget_s > 0 else None
    warnings = list(out["warnings"])
    if ratio is not None and ratio < BUDGET_RATIO_LOW:
        warnings.append(f"the jobs ran in {ratio:.2f} of their budgets: the budgets are inflated, so the hard "
                        f"limits and the over-budget flags fire late; give each configuration its own rate")
    elif ratio is not None and ratio > 1.0:
        warnings.append(f"the jobs ran {ratio:.1f}x their budgets: the rate is too low, or the machine was shared")
    if stalled:
        warnings.append(f"the sweep stalled and was stopped; {len(queue)} configurations were never sent: "
                        "rerun it to send them (the stored ones are skipped)")
    out.update(budget_ratio=ratio, warnings=warnings)
    return out


def recover_sweep(spec: SweepSpec, store: SweepStore, base_dir: Path, *, own_runs_only: bool = False) -> Dict[str, Any]:
    """Store what a sweep finished but did not store: runs ``done`` with a result, then runs stuck in
    ``simulating`` (their waiting process gone) whose chunks all ended done, read back from their
    executor and merged by ``spec`` with any chunks kept before. A run whose chunks are not all done
    keeps the ones that are (`SweepStore.chunks`), so the next `run_sweep` sends only the rest. If its
    waiting process is gone, its jobs still ``queued`` are cancelled: nobody would collect them, and an
    executor that admits jobs (C-FLOW-04) would otherwise start them beside the rerun's. Jobs still
    ``running`` are left to end; they are named, so a caller can wait and recover again before rerunning.
    With ``own_runs_only``, a run recorded for another store (`run_sweep` records its store) is left
    alone, as `recover_all` needs where several sweeps share a folder of runs; without it, any store
    may adopt the runs (a store rebuilt from the run folders).

    Returns:
        ``finished`` and ``recovered`` (config ids stored), ``partial`` (run id, config id, the chunk
        indices kept, missing and still running, and the queued ones cancelled), ``missing`` (run ids
        and chunk states: ``partial``'s runs too).
    """
    with hold_admission():          # reading the jobs must not start the queued ones it is about to cancel
        return _recover_sweep(spec, store, base_dir, own_runs_only)


def _recover_sweep(spec: SweepSpec, store: SweepStore, base_dir: Path, own_runs_only: bool) -> Dict[str, Any]:
    finished, recovered, partial, missing = [], [], [], []
    here = str(Path(store.path).resolve())
    for run_id, hb in persistence.read_heartbeats(base_dir).items():
        detail = hb.get("detail") or {}
        cfg = detail.get("config")
        if cfg is None or store.has(config_id(cfg)) or (own_runs_only and detail.get("store", here) != here):
            continue
        cid = config_id(cfg)
        r = _read_result(base_dir, run_id)
        if hb.get("state") == "done" and r is not None:
            finished.append(store.put(cfg, _merged_from_result(r), run_id=run_id,
                                      run_dir=str(Path(base_dir) / run_id), executor=detail.get("executor", ""),
                                      chunks=r.get("chunks", 0), commits=r.get("commits") or ()))
            continue
        group = (detail.get("job") or {}).get("group") or []
        if hb.get("state") != "simulating" or not group:
            continue
        index = detail.get("chunk_index") or list(range(len(group)))
        n_chunks = int(detail.get("chunks") or len(group))
        states, running, cancelled = [], [], []
        waiter_gone = not pid_alive(hb.get("pid"))
        for i, h in enumerate(group):
            handle = Handle.from_dict(h)
            ex = executor_for(handle)
            st = ex.status(handle)
            states.append(st.state)
            if st.state == "done":
                store.put_chunk(cid, index[i], ex.result(handle))
            elif st.state == "running":
                running.append(index[i])
            elif st.state == "queued":
                if waiter_gone:
                    ex.cancel(handle)
                    cancelled.append(index[i])
                else:
                    running.append(index[i])
        kept = store.chunks(cid)
        lacking = [k for k in range(n_chunks) if k not in kept]
        if lacking:
            missing.append({"run_id": run_id, "states": states})
            partial.append({"run_id": run_id, "config_id": cid, "kept": sorted(k for k in kept if k < n_chunks),
                            "missing": lacking, "running": sorted(running), "cancelled": sorted(cancelled)})
            continue
        results = [kept[k] for k in range(n_chunks)]
        recovered.append(store.put(cfg, spec.merge(cfg, results), run_id=run_id,
                                   run_dir=str(Path(base_dir) / run_id), executor=detail.get("executor", ""),
                                   chunks=n_chunks,
                                   commits=[str(r["commit"]) for r in results if isinstance(r, dict) and r.get("commit")]))
    return {"finished": finished, "recovered": recovered, "partial": partial, "missing": missing}


def recover_all(base_dirs: Sequence[Path], *, specs: Sequence[SweepSpec] = ()) -> Dict[str, Any]:
    """The restart, in one call (C-FLOW-04): every run on record under ``base_dirs``, checked against its
    process and its job (`runs.list_runs`), and `recover_sweep` for each sweep found there.

    A sweep is found by what `run_sweep` records in each run: its store and its spec's class
    (`spec_ref`). The spec is taken from ``specs`` (matched by class) or else imported and built with no
    arguments; one defined in a script or a notebook must be passed. Runs from before the store was
    recorded are not found: call `recover_sweep` for them.

    Returns:
        ``runs`` (how many on record), ``flagged`` (run id, flow, state and flags of each run whose
        record and reality disagree), ``sweeps`` (one a store and run folder: its store, spec and
        folder, `recover_sweep`'s ``finished``, ``recovered``, ``partial`` and ``missing``, and
        ``to_rerun``: the config ids under that folder still not stored), ``unresolved`` (sweeps whose
        spec or store could not be had, and why), and ``next``: what to do now.
    """
    from .runs import list_runs  # noqa: PLC0415 -- runs is light, but keeps this module's imports minimal

    with hold_admission():          # the whole restart reads and cancels; it starts nothing
        return _recover_all([Path(d) for d in base_dirs], specs, list_runs)


def _recover_all(dirs: List[Path], specs: Sequence[SweepSpec], list_runs: Callable[..., Any]) -> Dict[str, Any]:
    rows = list_runs(dirs)
    flagged = [{k: r.get(k) for k in ("run_id", "flow", "base_dir", "state", "flags")} for r in rows if r["flags"]]
    given = {spec_ref(s): s for s in specs}
    found: Dict[Tuple[str, str, str], set] = {}
    for base in dirs:
        for hb in persistence.read_heartbeats(base).values():
            d = hb.get("detail") or {}
            if d.get("store") and d.get("config") is not None:
                found.setdefault((d["store"], d.get("spec", ""), str(base)), set()).add(config_id(d["config"]))
    sweeps, unresolved = [], []
    for (store_path, ref, base), cids in sorted(found.items()):
        where = {"store": store_path, "spec": ref, "base_dir": base}
        spec, why = (given[ref], "") if ref in given else _import_spec(ref)
        if spec is None:
            unresolved.append({**where, "reason": why})
            continue
        if not Path(store_path).exists():
            unresolved.append({**where, "reason": "the store is gone"})
            continue
        with SweepStore(Path(store_path)) as store:
            got = recover_sweep(spec, store, Path(base), own_runs_only=True)
            sweeps.append({**where, **got, "to_rerun": sorted(c for c in cids if not store.has(c))})
    running = any(p["running"] for s in sweeps for p in s["partial"])
    rerun = sum(len(s["to_rerun"]) for s in sweeps)
    steps = []
    if running:
        steps.append("some chunks are still running: wait for them (flow_list), then recover_all again")
    if unresolved:
        steps.append("some sweeps' specs could not be had: call recover_all with specs, or recover_sweep")
    if rerun:
        steps.append(f"{rerun} configurations are not stored: rerun their sweep (run_sweep skips the stored "
                     "ones and sends only the chunks not kept)")
    return {"runs": len(rows), "flagged": flagged, "sweeps": sweeps, "unresolved": unresolved,
            "next": steps or ["nothing to do: every sweep found is stored"]}


__all__ = ["BUDGET_RATIO_LOW", "CHUNK_LIMIT_FACTOR", "SWEEP_SLICE_S", "SWEEP_STALL_FACTOR", "SWEEP_STALL_MIN_S", "CHUNK_LIMIT_MIN_S", "Presubmitted", "SweepSpec", "SweepStore",
           "chunk_limit_s", "config_id", "recover_all", "recover_sweep", "spec_ref", "run_sweep", "sweep_estimate"]
