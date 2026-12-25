---
key: KC8
title: Why an imaging lens is read surface by surface, not only by its totals
one_line: A lens's aberrations are reported where each surface makes them, because a total near zero hides which surfaces make an error and which cancel it, and that is the knowledge a designer or an agent changes a lens with.
status: active
informs: [imaging_algebra, imaging_measures, imaging_agentic, P-LENS-PRESCRIPTION, P-LENS-SECTION, C-IMG-29, C-IMG-38]
since: 0.7
---

A finished lens can have almost no spherical aberration in total and still be
a fragile design: one surface makes a large amount, another cancels it, and a
small error in either undoes the balance. The total says the lens is good. It
does not say why, or what to change when it is not.

**Every lens-design source read for this project reads a lens per surface.**
Sasián's wave coefficients and structural coefficients are sums of
contributions. Kidger's design program prints a Seidel table, surface by
surface, under every listing, and his sequel adds the fifth order the same
way. Shannon grows the merit function from the per-surface sums. Shafer's
rules are rules about surfaces: one centred on the chief ray's crossing adds
no coma, astigmatism or distortion; one at the aplanatic points adds no
spherical aberration either. A designer's first question about a lens is
almost always "which surface?".

## What the codebase does because of it

- A Seidel table, a Buchdahl table, a stress table and a lens's tolerances
  are tables with **one row per surface**, and the totals are their sums,
  checked as such. A function that only returns a total is the exception
  and says so.
- A table names how it was made, because a surface's contribution depends on
  it: which chief ray (paraxial through the stop's centre, or aimed at the
  real one), which sign convention, which units.
- The lens's surfaces are its record (`P-LENS-PRESCRIPTION`). A surface keeps
  its number in every view of the lens, the sequential model, the 2D section
  and the 3D trace, so a finding in one view can be carried to another.

## Why this matters more for an agent

A person looking at a lens drawing sees the strongly bent surface and
suspects it. An agent sees numbers. If it is given only totals, it can say a
lens is poor but not where to work. Given contributions per surface, the
questions that lead to a change become queries: which surface makes most of
the coma; which pair cancels each other; where the marginal ray meets the
glass most steeply. That is the same argument as `KA6`, applied to a lens:
a table of contributions supports questions a single number cannot.

## What this does not claim

That totals do not matter. A lens is judged by its image, and the image is a
total. The claim is about understanding and changing a lens: that is done
from where the aberrations are made.

## Read also

- `KA6` — agents query a database, not a function per question.
- `KC9` — a design is reasoned before it is optimised.
- `KD5` — correctness is checked against an external number.
