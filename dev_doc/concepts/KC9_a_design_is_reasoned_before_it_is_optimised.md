---
key: KC9
title: Why an imaging lens is reasoned to a starting point before an optimiser touches it
one_line: A lens is laid out from its specification by first-order optics, a Petzval budget and parts with known properties, and only then optimised, because an optimiser polishes the design it is given and cannot say why the result is what it is.
status: active
informs: [imaging_algebra, imaging_measures, imaging_agentic, P-LENS-SPEC, P-LENS, C-IMG-02, C-IMG-24]
since: 0.7
---

A lens optimiser finds the nearest minimum of a merit function. Started from
a poor layout it finds a poor lens, often after a long time, and it never
explains its answer. Started from a layout that already has the right powers,
the right stop position and a flat enough field, it finds a good lens
quickly, and the reasons the lens works are the reasons the layout was
chosen.

**The sources agree on the order of work.** Sasián constructs a lens from
thin elements whose shapes are solved for named aberrations before it is
thickened and optimised with real rays. Shannon lays a lens out to first order
and grows the merit function in stages. Kidger starts from rules of thumb and
thin-lens bendings, and his sequel synthesises lenses from simple fictitious
elements. Shafer puts it most bluntly: if the design was thought through, the
computer only polishes it; if not, optimising is a lottery. Their common
steps are these. Specify the lens. Lay it out with thin elements and a stop.
Budget the Petzval sum. Place parts whose properties are known, and solve
what remains by thin-lens algebra, in one colour first. Choose real glass,
thicken, and only then optimise.

## What the codebase does because of it

- A lens is built from what it must do (`KC2`): a specification, a layout,
  targets for the aberrations. The constructions give the radii.
- Each construction step is its own function, and in a graph its own block,
  with its result recorded on the lens (the steps a `P-LENS` carries). The
  user sees which step made each element and can change that step.
- The optimiser is one step among the others, after the reasoning, and what
  it changed is recorded like any other step.
- A starting point from an outside generator is set beside a reasoned one and
  optimised the same way, never taken on trust (`KD15`).

## Why this matters more for an agent

An agent that can only call an optimiser can only report what came out.
An agent that can lay out a lens, place parts with stated properties and see
each step's numbers can explain the design, and change it for a reason. The
reasoned steps are also what a person can follow in the graph.

## What this does not claim

That the optimiser matters little. Every finished design in the sources is
optimised, and optimised hard. The claim is about the order of work and where
the design's reasons live.

## Read also

- `KC2` — elements are built from optical requirements, not vertices.
- `KC8` — a lens is read surface by surface.
- `KA10` — the graph is a view of compiled notebook code.
- `KD15` — an outside proposal is checked against the code before anything is built.
