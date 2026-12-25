---
id: C-IMG-11
title: A lens toleranced as the book reads it: each tolerance on the surfaces it names, the back focus at the criterion's best in every trial, a Monte Carlo seeded and stored chunk by chunk
parties:
  provides: imaging_algebra, imaging_measures (core tolerancing.py: rss, criterion_statistics, budget_total, budget_remainder, radius_to_rings, rings_to_radius, focal_shift_from_index, trials_for, share_within; manufacturing GLASS_LENS_GRADES; bridge lens_tolerance.py: build_tolerancing, from_tolerance_set, BackFocusTolerancing, sensitivity, monte_carlo, as_built, ToleranceSweepSpec, tolerance_job, rows_to_json, optic_from_json; lens_design DesignReport.as_built)
  relies:   Optiland's Tolerancing, MonteCarlo and tolerance types (fringes, irregularity, thickness, index, abbe, surface tilt), its RMS wavefront operand, and flows' sweep store (C-FLOW-04)
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/tolerancing.py; ray_tracing_shapely_optiland/lens_tolerance.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_tolerance.py::test_the_back_focus_reaches_the_best_image_distance
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_tolerance.py::test_a_seeded_monte_carlo_draws_the_same_twice
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-11 — A lens toleranced as the book reads it

**Assumptions.** A sequential lens of spheres or planes, its object at
infinity, its last gap the image distance. The criterion is the mean RMS
wavefront (waves, piston removed) over the field points and wavelengths
named, by default the field's centre and four points at its full field
(±x, ±y) at every wavelength of the lens. A tolerance is a ± limit.

**Guarantees.**
- **Each tolerance on what it names.**
  - `thickness`: every gap inside the lens, not the image distance.
  - `fringes`: every curved surface, in rings at the test wavelength (one
    ring is half a wavelength of sag at the edge). Optiland's radius for a
    ring count is the core's `rings_to_radius` to 1e-9.
  - `irregularity`: every surface.
  - `index` and `abbe`: every surface light enters glass through.
  - `surface_tilt_arcmin`: every surface, about x and about y, in arc
    minutes.
  - `glass_thickness`: every glass's centre thickness only, not the air
    gaps (a moulder's or grinder's thickness).
  - `radius_percent`: every curved surface's radius, by that percentage of
    it.
  - `surface_decenter`: every curved surface along x and along y, one face
    against the other.
- **A moulder's table as tolerances.** `from_tolerance_set` reads a
  `manufacturing.tolerances` set by its entries' modes and units (a centre
  thickness, a radius in % or power in fringes, a surface decentre, a face's
  wedge, an index or Abbe change) and lists every entry it does not map, with
  why (derived entries, the diameter, form per unit length, roughness,
  cosmetics, and units without a conversion).
- **The back focus at the criterion's best.** In every trial, sensitivity
  row and inverse search, the image distance is set where the criterion is
  least, from any start. The compensator moves two steps at a time while the
  least lies beyond its three points, then refines three times. `reset` puts
  the gap back before the perturbations are undone.
- **Seeded and stored.** One seed draws the same trials. A sweep's chunk k
  draws from `chunk_seed(seed, k)`. Its merge stores every trial's criterion
  and image distance, and the nominal, mean, σ, the yields within 10 % and
  20 %, the trials and the core-seconds.
- **The report.** `as_built` states what was drawn (tolerances,
  distribution, compensator, trials, seed), the mean and σ with their noise
  (σ/√N, σ/√(2(N − 1))) and the yield within a stated loss.
  `DesignReport.to_markdown` prints it.
- **The arithmetic.** `rss` is eq. 10.4. A budget's shares come back from
  `budget_remainder`. `focal_shift_from_index` is −f·Δn/(n − 1).
- **Refusals.**
  - An unknown tolerance, a negative limit, or an unknown distribution or
    compensator.
  - Optiland's quick focus with surface tilts or decentres: it is for coaxial
    lenses and leaves the best focus under them.
  - A Monte Carlo of fewer than two trials.
  - A medium that is not a catalogue glass, a model glass or air.
  - Rings on a plane.

**Not covered.**
- The book's nominal level on its Cooke triplet (0.34 or 0.328 λ RMS). With
  N-LAK33A and a model TIF6 standing in it reads 0.27 λ, compensated.
- Element decentres and tilts in a Monte Carlo (Optiland has them; the
  book's example uses surface tilts only). One decentre is compared by
  three routes in the notebook.
- Air spaces as compensators, and tolerancing over configurations.

**Why silent.** A Monte Carlo always returns numbers. A compensator that
stops short of the best focus inflates every criterion. A thickness tolerance
put on the image distance is undone by the compensator. A chunk seeded like
its neighbour repeats its trials. Each still prints a plausible mean and σ.

**Checked by.** `test_lens_tolerance.py`:
- the back focus found from twelve steps out, and the gap restored;
- Optiland's rings against the core's;
- a seeded Monte Carlo drawn twice;
- the sensitivity's RSS;
- the sweep's chunks and merge;
- the report's as-built lines;
- the refusals.

`test_imaging_tolerancing.py` checks the arithmetic, and
`test_manufacturing_tolerancing.py` the grades of Table 10.1. The notebook
`46_p3_tolerancing` adds the book's Cooke triplet: sensitivity, inverse
sensitivity, a 1000-trial Monte Carlo and its categories, and a decentre by
three routes.
