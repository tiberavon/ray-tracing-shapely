---
id: C-FLOW-03
title: A sweep runs each configuration not yet stored as a flow of chunk jobs on any executor, after an estimate it stops at unless told to go; each chunk has a hard limit, so a silent one fails its run and the rest are stored; a configuration is a JSON dict identified by its hash; a sweep resumes from its store and recovers runs its waiting process never stored
parties:
  provides: 'flows (flows.sweep: SweepSpec, SweepStore, run_sweep, recover_sweep, SweepConfigFlow, config_id, chunk_limit_s; flows.sweep_tools)'
  relies:   a far-field sweep (C-BRIDGE-23's RevolvedSweepSpec); a notebook or an agent reading the store
binds: flows (flows/sweep.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_03_the_store_and_the_config_ids; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_03_two_configurations_on_local_workers_then_resumed; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_03_a_chunk_past_its_limit_fails_its_run_and_the_rest_are_stored; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_03_recovery_stores_finished_runs_that_were_not_stored; src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_bridge_23_a_sweep_on_local_workers_stores_what_is_traced_here; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sweep_tools.py::test_the_tools_read_the_store_and_never_write; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_sweep_tools.py::test_compare_and_closest_find_the_matching_configuration
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_03_two_configurations_on_local_workers_then_resumed
tracked_by: null
conflicts_with: null
refines: C-FLOW-01
rationale: null
since: 0.4
---

# C-FLOW-03 — A sweep of configurations, each a flow of chunk jobs

**Assumptions.** A `SweepSpec` that gives a configuration's jobs and merges
their results into metrics, curves and data. A configuration is a JSON dict.

**Guarantees.**
- **Identity.** A configuration's id is a hash of its canonical JSON: the same
  dict in any key order is one configuration, and putting it again replaces
  its rows.
- **Estimate first.** `run_sweep` without `go` sends nothing: it says how
  many configurations and jobs are to run, the core-seconds, the wall time,
  and on Modal the dollars at its published rates.
- **One flow a configuration.** Its chunks are one group step
  (`submit_group`, C-FLOW-01); on done they are merged by the spec and the
  result written to the run's record (`result.json`, `data.json`). On an
  executor that sends in batches, the chunks of the configurations started
  together are sent at once and the flows pick up their own; how many are
  started at a time is `C-FLOW-04`'s window (`max_in_flight`).
- **A hard limit a chunk.** A job left without one gets ten times its budget,
  at least five minutes: a chunk that falls silent ends its run
  `timed_out` or `failed` and the sweep stores the others.
- **Resumable.** A configuration already in the store is skipped, so a second
  run sends only what is missing.
- **Recoverable.** `recover_sweep` stores the runs that finished but were not
  stored, and merges the runs stuck in `simulating` whose chunks all ended
  done, read back from their executor; a run with a chunk not done keeps
  the chunks that are (`C-FLOW-04`) and is reported `partial`, not stored.
- **The store.** One SQLite file: configs (where and how each ran, its cost,
  the commits its chunks ran), params and metrics as name–value rows, named
  curves, the merged data whole, named targets, and the chunks finished of
  configurations not yet stored.
- **Read by agents, read-only.** `flows.sweep_tools` opens stores read-only
  (an SQL write is refused by the connection itself) with named target
  curves beside them, and gives an agent six tools: describe, a SELECT, a
  table filtered by parameters, a metric along one parameter with its
  flattest steps, one configuration against a target (shape rms, half-widths
  at 50 % and 10 %), and the configurations closest to a target.

**Not covered.** Cancelling a sweep: each run is cancelled as any flow is.

**See also.** `C-FLOW-04` (crash-robust execution: admission, progress, budgets per job, keeping finished work).
