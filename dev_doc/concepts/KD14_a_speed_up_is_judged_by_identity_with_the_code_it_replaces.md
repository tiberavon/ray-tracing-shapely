---
key: KD14
title: Why a speed-up is judged by identity with the code it replaces
one_line: A faster path filters conservatively in front of the unchanged exact code, which still makes every decision, and the change is checked by comparing the old and the new code's full output on a real workload with no tolerance; a change that alters results is not a speed-up, and is decided as a change to the results.
status: active
informs: [core_scene_objects, analysis_run_registry, analysis_field, nonimaging_design]
since: 0.4
---

Making code faster is allowed to change how long it takes and nothing else.
So a speed-up is not judged by the test suite passing. It is judged by
running the old code and the new code on the same real workload and
comparing **everything** they produce, with `==`, not within a tolerance.

**A speed-up that changes the result is not a speed-up; it is a different
program.**

## Why the test suite is not enough

Tests check chosen properties at chosen tolerances. A change that moves one
ray in ten thousand, or picks the second-nearest edge once in a long trace,
passes all of them. The code being replaced has none of that weakness: it is
an outside judge (`KD5`) that the change cannot influence, and it answers
every input, to the last bit. No better reference exists for "the same
program, faster".

The check is made the strict way:
- the old code is kept beside the new, at the commit before the change;
- both run on the same saved inputs (the same chunks of rays, the same
  scenes);
- every output table or array is dumped, put in a canonical order (with
  run-specific ids replaced by positions), and compared exactly;
- this is repeated after each fix, not once at the end, so a difference
  points to the change that caused it.

## The shape it leaves in the code

The exactness comes from a pattern, and the pattern looks odd to a reader
who does not know the reason:

- **The fast part only filters.** A cheap test (a bounding box, a numpy
  pass over every candidate at once) throws away what cannot possibly
  matter, with a **margin** so that it never throws away what could.
- **The exact code still decides.** Everything the filter keeps goes to the
  original test, unchanged, which makes the decision as it always did.

So a spline's root finder tests every piece's control points against the
line in one numpy pass, skips only the pieces wholly on one side by more
than a margin, and hands the rest to its old exact test. A curve's nearest
point is pre-picked in numpy and compared again in plain Python. The run
database tests a padded box before every exact crossing test. Each looks
like two tests doing one job. Removing the first loses the speed; removing
the second, or the margin, loses the identity. Neither is a simplification.

## When the results do differ

Some faster routes compute the same quantity by a different path: a
normal taken from where the tracer recorded it instead of recomputed, a sum
taken in another order by a vectorised loop. The answers then differ in the
last bits. That is not wrong, but it is no longer the same program, so it
is not decided as a speed-up:

- the person who owns the results decides whether to take it;
- if they do, the check becomes a **stated tolerance**, with the largest
  difference measured (for example, angles agreeing to about 10⁻¹² degrees);
- where it is cheap to keep, the old route stays available behind an option,
  so the exact old answer can still be had.

## The same judge for a second implementation

The rule covers more than small fixes. A batched, compiled or GPU path that
would stand beside the existing tracer is judged the same way: against the
code it would replace, on real scenes, ray by ray. Where it cannot be
identical (a different order of floating-point operations will differ in
the last bits), the tolerance is stated and measured, and the decision is
the owner's, not the implementer's.

## The testable half

Not yet a contract. Each speed-up records how it was checked: the old and
new outputs compared, and the largest difference. A property test that a
pre-filter never drops a candidate the exact test would keep, over many
random rays, is the natural contract when one is written.

## What this does not claim

That speed is never worth a changed result. Sometimes it is, and then it is
a decision about results, made by whoever owns them, with the difference
measured and written down.

That identity holds across machines. The comparison is made on one machine;
floating-point results can differ between platforms and library builds,
and "identical" means identical where it was checked.

## Read also

- **KD5** — [correctness_is_checked_against_an_external_number](KD5_correctness_is_checked_against_an_external_number.md) — the old code as the outside judge
- **KD3** — [assertions_go_where_a_failure_would_be_silent](KD3_assertions_go_where_a_failure_would_be_silent.md) — a speed-up that moves one ray in ten thousand fails silently
- **KD2** — [divergences_from_the_plan_are_written_down_with_their_reason](KD2_divergences_from_the_plan_are_written_down_with_their_reason.md) — a result changed on purpose is written down with its reason
- **KB5** — [shapely_provides_the_2d_geometry_predicates](KB5_shapely_provides_the_2d_geometry_predicates.md) — a measurement of the tracer's step judged by agreement with the current code
