---
key: KD15
title: Why an outside proposal is checked against the code before anything is built, and why the check wins
one_line: A design proposal written without the code (a study, a reading of a book, a plan from another agent) is checked claim by claim against the code and its sources before work starts; what it gets right, what already exists under another name, and what is wrong are written down, and the plan built on it wins where the two differ.
status: active
informs: [nonimaging_design, manufacturability, eye_safety, analysis_field, optiland_scene_bridge]
since: 0.4
---

Much of the work here starts from a proposal written outside the code: a
design study, a reading of a book chapter, a report on a product, a plan
drafted by another agent. Such a proposal is usually right about what is
worth doing. It is often wrong about what already exists, sometimes about
the physics, and occasionally about its own sources, because it was written
without the code in front of it.

So nothing is built from a proposal directly. First it is **checked**:

- **Against the code.** Every claim about what exists, what is missing and
  where new code would go is looked up. Each part of the proposal gets a
  feasibility and its main new work.
- **Against its sources.** Where the proposal leans on a book, a standard
  or a paper, the number or construction is checked against the source
  itself, and where possible reproduced by running code.
- **Sorted.** What the proposal gets right, checked; what already exists
  under another name; what it gets wrong or leaves open. Each finding is
  numbered and marked as read or verified (`KD1`).

The plan that results is a separate document. The proposal is kept as it
was written, and the plan cites it by section. **Where the two differ, the
plan wins**, and it says why.

## Why check before building

**What exists is invisible from outside.** A proposal written without the
code proposes tools that are already there, under other names: a
stray-light path classifier, a profile scan with an asphere fit, a
first-order sensitivity. Building them again would make two of each, which
then drift apart. Finding them costs a search; missing them costs a module.

**The physics is cheaper to check on paper.** A step that cannot work (a
matched pair of lens plates has no steering range; a revolved shell mixes
light along the radius but not round the axis) is found in a paragraph when
the proposal is checked, and in a week when the code built on it does not
behave.

**Sources get misread, and the misreading travels.** A proposal that takes
a limit from a note instead of the table beside it, a hundred times too
strict, would carry the mistake into every result built on it. Checking the
source stops that, and sometimes finds that the library had made the same
mistake already.

## The check goes both ways

A proposal is not checked to be dismissed. Its choice of problem and its
framing usually stand, and its reading of the code is often confirmed. When
the check finds the library wrong, as it sometimes does, the defect gets a
register entry and is fixed (`KD13`), and the proposal is credited for
finding it.

## Why the proposal is kept unchanged

Rewriting the proposal to agree with the plan would erase what was asked,
and with it the reason for each divergence. Kept as written, the two
documents show what was proposed, what the check found and what was built,
and a reader can see each difference and its reason (`KD2`).

## What this does not claim

That the check makes the plan right. It removes the errors that can be found
by reading the code and the sources; what can only be found by building and
measuring is still found that way (`KD5`).

That a proposal from inside is exempt. A plan written by someone who knows
the code goes through the same lookups. It just finds less.

## Read also

- **KD5** — [correctness_is_checked_against_an_external_number](KD5_correctness_is_checked_against_an_external_number.md) — the same check, applied to results instead of plans
- **KD12** — [the_tool_list_is_audited_before_it_is_extended](KD12_the_tool_list_is_audited_before_it_is_extended.md) — inventory before extending, for the agent's tools
- **KD2** — [divergences_from_the_plan_are_written_down_with_their_reason](KD2_divergences_from_the_plan_are_written_down_with_their_reason.md) — every difference between proposal and plan has its reason
- **KD1** — [every_claim_is_marked_read_verified_or_unchecked](KD1_every_claim_is_marked_read_verified_or_unchecked.md) — how each finding is marked
- **KD13** — [a_known_defect_has_a_register_entry_and_an_upstream_one_is_written_as_its_fix](KD13_a_known_defect_has_a_register_entry_and_an_upstream_one_is_written_as_its_fix.md) — when the check finds the library wrong
