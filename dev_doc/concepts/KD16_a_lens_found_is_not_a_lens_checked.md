---
key: KD16
title: Why a lens found is not a lens checked
one_line: A published prescription that agrees with its own numbers (its focal length recomputed, its glasses resolved) has shown only that it was read correctly; whether it is the lens the patent or the book prints is a separate check, against a second source or the original, and each design carries which of the two it has passed. The same holds for a light source read from a maker's file.
status: active
informs: [imaging_algebra, imaging_measures, imaging_agentic, nonimaging_design, agentic_layer, C-IMG-64, C-IMG-67, C-SOURCE-04, C-SOURCE-06, C-SOURCE-07, C-SOURCE-09]
since: 0.7
---

A lens collection built from open data holds transcriptions: someone typed a
patent's surface table into a file, and the file was converted here. Every
check that runs on the file alone can pass on a wrong transcription. The
focal length recomputed in Optiland agrees with the focal length the same
file states; the glasses resolve; the lens traces. None of that says the
radii are the patent's.

**So a design has two levels, and they are named differently.** It is
*converted* (and *checked*) when its own numbers agree with each other. It is
*confirmed* only when a second source agrees with it surface by surface, or
when someone has compared it with the original.

## What showed it

The lens collection (stream 51) was compared, surface by surface at a focal
length of 1, with Beam42's prescriptions of the same patents. Where Beam42
names a patent the collection also has, 19 of its listings matched none of
that patent's designs. Every one of those designs had passed its own focal
length check within 1 %. Reading the patents settled two:

- In US 3,738,736 the collection's two designs are the patent's third
  example, and Beam42's "example 1" is the patent's first. Both transcriptions
  are faithful. They are different lenses under one patent number.
- In US 4,176,913 the collection's design is the patent's second example at
  infinity focus. Beam42's has other glasses and other spacings: a modified
  lens published under the patent's name.

In both, the check on the file's own numbers passed, and it could not have
done otherwise.

## The shape it leaves in the code

- A collection entry is never called verified by the converter or the index
  (`C-IMG-64`: "checked, not verified").
- A confirmation is its own record: which source, which listing, the largest
  difference in curvature, thickness and index, whether the patent numbers
  agree, and the **lineage**: a second source that names the very file the
  design came from is a copy, and confirms nothing.
- Two transcriptions that agree with neither lineage stated are recorded as
  agreeing, not as independent: one may still be a copy of the other.

## The same for a light source

A maker's rayfile is a measurement someone else made and wrote in a format
someone else defined. Reading it proves that its bytes were decoded: the
rays sum to the flux in its header, the directions are unit vectors, the
apparent source sits where the rays say. None of that says the file holds
the LED its datasheet describes, at the current and temperature the
datasheet states.

So an LED kept in the LED library has the same two levels. It is *read*
when its files have been decoded and its own numbers checked against each
other and against what the maker states (the flux, the stated focus). It is
*confirmed* only when a person has compared it with the datasheet, and the
entry records who, when and what they compared.

- The reader refuses what no file has shown rather than guessing at it, and
  reports a header that disagrees with its rays instead of hiding it
  (`C-SOURCE-04`, `C-SOURCE-09`).
- A rayfile describes itself from its rays, not from its file name
  (`C-SOURCE-06`).
- An entry's trust is `read` until the tool that confirms it is called with a
  name (`C-SOURCE-07`).

## What this does not claim

That a confirmed design is the patent's, or that a confirmed LED is the one on the bench. Two transcriptions can share an
error copied from a common file. Only the comparison with the original is a
check of the original, and it is recorded as such.

That a design that disagrees is wrong. A disagreement is a question: another
example, another focus position, another source's modification, or a typing
error, which the original decides.

## Read also

- **KD5** — [correctness_is_checked_against_an_external_number](KD5_correctness_is_checked_against_an_external_number.md) — the patent as the external number
- **KD1** — [every_claim_is_marked_read_verified_or_unchecked](KD1_every_claim_is_marked_read_verified_or_unchecked.md) — the same distinction, applied to data
- **KD15** — [an_outside_proposal_is_checked_against_the_code_before_anything_is_built](KD15_an_outside_proposal_is_checked_against_the_code_before_anything_is_built.md) — the collection began as an outside proposal
