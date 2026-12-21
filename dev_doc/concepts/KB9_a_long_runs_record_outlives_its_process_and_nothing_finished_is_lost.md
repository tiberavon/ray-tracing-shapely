---
key: KB9
title: Why a long run's record outlives its process, and nothing it finished is lost
one_line: A long run is known from the record it writes, never from the process list, so a run whose process died can still be read, its finished work stored and the rest rerun; a process that is alive is not taken as one that is advancing, and each executor says whether its work outlives the session that starts it.
status: active
informs: [flows, analysis_run_registry, agentic_layer, optiland_scene_bridge, C-FLOW-01, C-FLOW-03, C-FLOW-04]
since: 0.3
---

A simulation that takes minutes or hours is not run as a call that someone
waits on. It is started as a **run** that writes down what it does as it
goes: a line in the run log when it starts and when it ends, a heartbeat
with its state, the **handle** of each long job it sent to an executor, and
each job's own status and log. Everything that needs to know about the run
(the person, an agent, the dashboard, the next session after a crash) reads
that record, and nothing else.

Two consequences follow, and they are the concept:

- **The record outlives the process.** When the process that ran the work
  dies, its record is still there and still says what was going on. A run
  whose record and reality disagree (it says *running*, but no process is
  alive; its job ended but nobody collected it) is flagged when the runs
  are listed, not discovered by guessing.
- **Nothing finished is lost.** Work is stored in the pieces it finishes in:
  a sweep stores each configuration as soon as it ends, and keeps each
  finished chunk even when the configuration it belongs to does not end. A
  rerun skips what is stored and sends only what is missing, and it merges
  kept and new chunks into the same answer an uninterrupted run would have
  given, because a chunk depends only on its seed and its index.

What is stored is only ever whole. A configuration is written once all its
chunks are merged, so after a crash the store may be incomplete, but it is
never wrong.

## Why the record, and not the process

A process list answers "is something with this name alive", which is not the
question. A loop that waits for a run by searching the process list for its
command line finds itself and never ends. A run that has finished is gone
from the list, and so is one that crashed: the list cannot tell them apart.
A run that is alive but has done nothing for an hour looks the same as one
that is working. The record answers the actual questions (did it end, how,
what did it store, what is left) and is still there after a restart.

The same reasoning separates the flow from the work. The flow, its
questions, checks and record, stays where it can be watched. A long step is
handed, as a job of plain data, to an **executor** (in the same process,
worker processes on this machine, or a hosted service), and the flow follows
the handle the executor returns.

## A sign of life is not a sign of progress

A worker that is swapping, or stuck, still writes its heartbeat. Taking that
heartbeat as progress lets a job that has stopped advancing run until its
hard limit. So a job reports what it has done (rays traced, configurations
stored), and one whose progress stands still past its stall limit is failed,
long before the hard limit. A sweep whose jobs all stop advancing stops
itself and says what it kept. The alarms are only as good as the budgets
they compare against, so every job's budget is its own configuration's,
never the slowest one's applied to all.

How many jobs run at once is the executor's decision, not the caller's:
only the executor knows how many cores and how much memory are where it
runs. The caller may send everything; the executor admits what fits and
holds the rest queued. Looking at the runs, or recovering them after a
crash, starts nothing.

## Where the work survives is stated, not assumed

Workers on the machine of an interactive session die with that session. A
hosted service's do not. So every executor says whether its jobs outlive
the session that starts them, and a long run on one whose jobs do not is
warned about before it starts. Either way, what finished is kept.

After a restart, recovery is one call: list the runs and their flags, store
what finished, keep the finished chunks of what did not, cancel jobs still
queued for a waiter that is gone, and say what is left to rerun. Only then
is anything rerun.

## The testable half

`C-FLOW-01` (a run ends in a named end, its long steps are followed by a
handle in its record, and the run list flags records that disagree with what
runs), `C-FLOW-03` (a sweep resumes from its store and recovers runs its
waiting process never stored) and `C-FLOW-04` (admission, progress, keeping
finished chunks, and whether work outlives the session) state the guarantees
and name the tests that check them.

## What this does not claim

That a local run survives the end of the session that started it. It does
not: the record survives, and what finished is kept, but the work in progress
stops. A process started fully detached from the session was seen to outlive
it once, and nothing in the library starts workers that way. Long runs are
meant to go to an executor whose jobs survive.

That a crash loses nothing. Work in progress at the moment of the crash is
lost and is redone; the claim is only that work already finished is not.

## Read also

- **KB8** — [a_run_bundle_records_its_schema_version_and_parameter_split](KB8_a_run_bundle_records_its_schema_version_and_parameter_split.md) — what a stored run says about itself
- **KD8** — [parameter_sweeps_run_as_disposable_headless_notebooks](KD8_parameter_sweeps_run_as_disposable_headless_notebooks.md) — the kinds of sweep, and why a scene's parameter is swept as a flow
- **KD10** — [classification_runs_as_a_state_machine_with_one_fixed_diagram](KD10_classification_runs_as_a_state_machine_with_one_fixed_diagram.md) — the fixed diagram a flow is, whose every move is recorded
- **KD3** — [assertions_go_where_a_failure_would_be_silent](KD3_assertions_go_where_a_failure_would_be_silent.md) — a job that has stopped advancing is a silent failure, so it is failed loudly
