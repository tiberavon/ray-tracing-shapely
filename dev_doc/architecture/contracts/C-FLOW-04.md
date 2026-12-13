---
id: C-FLOW-04
title: An executor runs only the jobs that fit where it runs and holds the rest queued; a job that stops advancing fails before its hard limit, every job's budget is its own; a sweep stores each configuration as it ends, keeps each finished chunk, stops when nothing advances, and a rerun sends only what is missing; every executor says whether its jobs outlive the session that starts them
parties:
  provides: flows (executors, budgets, sweep, recover_all, runs.list_runs, agentic.flow_recover); the bridge's chunk job (sweep_jobs.revolved_chunk_job, RevolvedSweepSpec)
  relies:   'whoever runs long work: a notebook, an agent through the flow tools, a sweep'
binds: flows (flows/executors.py, flows/sweep.py, flows/budgets.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_flow_04_a_chunk_reports_its_progress_and_traces_the_same_rays; src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_flow_04_a_cancel_stops_a_chunk_between_batches; src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_flow_04_each_configuration_is_budgeted_at_its_own_rate; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_a_sweep_says_when_its_budgets_were_inflated; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_a_chunk_job_declares_its_measured_memory; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_admission.py::test_c_flow_04_no_more_than_max_workers_run_at_once; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_admission.py::test_c_flow_04_declared_memory_is_kept_within_the_limit_and_a_big_job_runs_alone; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_admission.py::test_c_flow_04_two_executors_on_one_root_share_one_limit; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_admission.py::test_c_flow_04_a_job_cancelled_while_it_waits_never_starts; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_admission.py::test_c_flow_04_waiting_for_a_slot_is_not_failing_to_start; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_admission.py::test_c_flow_04_while_admission_is_held_reading_and_cancelling_start_nothing; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_stalls.py::test_c_flow_04_a_job_that_stops_advancing_fails_long_before_its_limit; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_stalls.py::test_c_flow_04_a_sweep_keeps_at_most_max_in_flight_jobs_sent; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_stalls.py::test_c_flow_04_a_stalled_sweep_is_stopped_and_says_what_it_kept; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_stalls.py::test_c_flow_04_a_sweep_stores_each_configuration_as_it_ends; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flow_stalls.py::test_c_flow_04_modal_keeps_a_sweep_under_the_plans_container_limit; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_the_store_keeps_chunks_until_their_configuration_is_stored; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_a_rerun_sends_only_the_chunks_a_failed_run_did_not_finish; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_a_chunk_done_when_another_is_seen_to_fail_is_kept; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_a_configuration_whose_chunks_are_all_kept_is_merged_without_a_job; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_recovery_keeps_the_chunks_of_a_run_left_unfinished; src-python/ray_tracing_shapely_optiland/tests/test_sweep_jobs.py::test_c_flow_04_a_rerun_with_kept_chunks_merges_to_the_uninterrupted_run; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_every_executor_says_whether_its_jobs_outlive_the_session; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_recover_all_after_the_waiter_died; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_flows_sweep.py::test_c_flow_04_recover_all_names_a_spec_it_cannot_import
witness: null
tracked_by: null
conflicts_with: null
refines: C-FLOW-01
rationale: null
since: 0.4
---

# C-FLOW-04 — Crash-robust execution: admission, progress, nothing finished lost

**The concept.** Long work fails in ways a run's record alone does not prevent: a machine given more jobs than
it can hold swaps, and its workers stay alive without advancing; a session that dies takes its local workers
with it; a waiter that dies leaves finished work unstored. Four ideas answer these, and this contract states
them as guarantees:

1. **Admission.** The caller may send every job at once; the executor decides how many run, from the cores and
   the memory the jobs declare (`budgets.MEASURED_MEMORY_MB`), and holds the rest queued.
2. **Progress, not life.** A job reports what it has done (`JobContext.progress`); a job whose progress stands
   still fails before its hard limit. Every job's budget is its own configuration's, so the alarms built on
   budgets fire on time.
3. **Nothing finished is lost.** A sweep stores each configuration as it ends, keeps each finished chunk, stops
   itself when nothing advances, and a rerun sends only the missing chunks.
4. **Where work survives is stated.** Each executor says whether its jobs outlive the session that starts them;
   a long run on one that does not is warned about before it starts.

**Assumptions.** A job's procedure reports progress through its context; a sweep's spec gives each
configuration its own rate.

**Guarantees that hold today.**
- **A job that stops advancing fails.** A job with a `stall_limit_s` whose last progress report is older than
  that limit is flagged `stalled` by `list_runs`, and the flow following it cancels it and ends `failed`, naming
  the stall, long before its hard limit. A revolved chunk's stall limit is ten launched batches' budget, at least
  60 s. A job whose share done is under a quarter of the share of its budget spent is flagged `behind`, once;
  it goes on.
- **A sweep stores each configuration as it ends,** so a waiter that dies loses nothing that finished.
- **A sweep keeps each chunk as it is seen done** (the store's `chunks` table), also when its configuration
  then fails, stalls or is left by its waiter; `recover_sweep` keeps those of a run left in `simulating` and
  reports it `partial`. A rerun sends only the chunks not kept and merges kept and new in chunk order, which
  equals an uninterrupted run bin for bin (a chunk depends only on its seed and index); a configuration
  whose chunks are all kept is merged without a job. Storing a configuration drops its chunk rows.
- **A sweep keeps at most `max_in_flight` jobs sent** (the executor's own: `ModalExecutor`'s 200, under the
  workspace's 250-container limit; none for `LocalProcessExecutor`, which admits its jobs itself).
  Configurations not yet sent tick no clock; after a stop they are named (`not_started`), and a rerun sends them.
- **A sweep that stops advancing is stopped.** With nothing advancing (no chunk done, no progress reported,
  nothing stored) for `stall_s` (default three times its largest chunk budget, at least 120 s), the sweep
  cancels what still runs, reports it `stalled`, and says so in its warnings.
- **Admission in `LocalProcessExecutor`.** At most `max_workers` jobs run at once (default: the cores), and the
  memory the running jobs declare (`Job.memory_mb`) stays within `memory_mb` (default: 0.8 of the memory
  available when the executor is made); at least one job always runs. The rest wait `queued`, oldest first, none
  overtaking another. The limits given explicitly are recorded in the root, so every executor on it, in any
  process, shares them. A job cancelled while it waits never starts. A slot is freed when its worker has exited,
  not when it records its end (an ending worker still holds its memory); a killed worker not yet reaped (a
  zombie) is not alive.
- **Looking starts nothing.** `list_runs` and `recover_all` read and cancel under `hold_admission`: a queued
  job is not admitted by being looked at, so the jobs of a waiter that is gone are not started by the restart.
- **Waiting for a slot is not lateness.** A held job's status carries `waiting_for_slot`; no start limit, budget
  or `hung` flag counts while it waits, and they count from its admission (`admitted_at`) after.
- **A revolved chunk reports its progress** in rays traced, once a launched batch (16,384 rays), from 0 to its
  rays; reporting changes no ray (the engine's random numbers are keyed by ray id). A cancel stops the chunk
  between batches.
- **Budgets per configuration.** `RevolvedSweepSpec.rate(kind, config)` gives each configuration its rate, and
  each chunk's budget is built on it.
- **An inflated budget is reported.** `run_sweep` returns `budget_ratio`, the stored configurations' job run
  times over their budgets, and a warning under 0.1 (`BUDGET_RATIO_LOW`) or over 1.
- **A chunk job's memory is measured** (`MEASURED_MEMORY_MB`, `estimate_memory_mb`): about 625 MB a worker,
  nearly all of it the imports, whatever its rays.

- **Where work survives is stated.** Every executor says `survives_session`: `InProcessExecutor` and
  `LocalProcessExecutor` False, `ModalExecutor` True (`executors.SURVIVES_SESSION` by kind). A sweep's estimate
  (`sweep_estimate`, and `run_sweep` before it goes) carries `survives_session`, and a warning when its wall time
  is past `SESSION_WARN_S` (10 min) on workers that do not; a flow's question before a long step
  (`submit_step`, `over_budget_question` given the executor) says the same.
- **The restart is one call.** `recover_all(base_dirs, specs=...)` (the tool `flow_recover`): the runs on
  record with their flags, and every sweep found among them (each run records its store and its spec's class,
  `spec_ref`) recovered by `recover_sweep`: finished configurations stored, finished chunks kept, jobs still
  queued for a waiter that is gone cancelled (nobody would collect them), jobs still running named, and the
  configurations left to rerun. A spec defined in a script or a notebook is named as unresolved until it is
  passed in.

**Checked at scale** (not by the tests): the replay script beside the post-mortem (`related_info/postmortems/`, `*_replay.py`) replays the incident's
sweep, 128 chunks of 250,000 rays sent at once to `LocalProcessExecutor`, uninterrupted and killed halfway.

**If the assumption is violated.** A procedure that never reports progress is judged by its budget and hard
limit only (`C-FLOW-01`); a spec with one rate for every configuration gets budgets as honest as that rate, and
`budget_ratio` says how far off they were.
