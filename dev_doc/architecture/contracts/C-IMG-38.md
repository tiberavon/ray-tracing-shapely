---
id: C-IMG-38
title: Fifth order per surface is the change in the real rays' expansion across the surface (fitted in successive spaces with the rays aimed at the paraxial pupil, scaled by −2n′u′ of each space, differenced; the totals are the image-space fit)
parties:
  provides: imaging_measures (lens_buchdahl.py: buchdahl_table, BuchdahlTable, transverse, NAMES, THIRD, FIFTH)
  relies:   Optiland's sequential trace with paraxial ray aiming and its recorded ray points and directions per surface; its paraxial marginal ray and indices; lens_orders' field mapping and Chebyshev nodes (C-IMG-22)
binds: imaging_measures (ray_tracing_shapely_optiland/lens_buchdahl.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_buchdahl.py::test_third_order_rows_are_the_seidel_terms
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_buchdahl.py::test_rows_add_up_and_totals_are_the_image_space_fit
tracked_by: null
conflicts_with: null
refines: C-IMG-22
rationale: KD5
since: 0.6
---

# C-IMG-38 — Fifth order per surface is the change in the real rays' expansion

**Assumptions.**
- A centred lens as an Optiland ``Optic``, with no tilted or decentred surface.
  With mirrors, the index is signed after each reflection (C-IMG-45). Its fields are angles or object heights, and its image
  space is not afocal.
- The coefficients are Buchdahl's, in Rimmer's arrangement. The transverse
  aberration is μ = −1/(2n′u′) times a polynomial in the normalised pupil ρ
  (azimuth θ) and field η.
  - Third order: B, F, C, Π, E, which are the Seidel S1 … S5 with their signs
    reversed.
  - Fifth order: B₅, F₁ + F₂, M₁ + M₂ + M₃, M₂, N₁ + N₂, C₅, Π₅, E₅.
  - Seventh-order spherical aberration B₇.
- The names are a design program's: SA3, COMA3, AST3, PETZ3, DIST3, SA5,
  COMA5, LCOMA, AST5, PETZ5, SOBSA, TOBSA, DIST5 and SA7.

**Guarantees.**
- **The sum through a surface is an expansion of real rays** (`buchdahl_table`):
  - The rays are aimed at the paraxial entrance pupil, so ρ is linear across
    it. The field is linear in the paraxial field, as in C-IMG-22.
  - In the space after surface k, the transverse aberration at that space's
    paraxial image, times −2 n_k u_k, is fitted over ``scale`` of the pupil and
    field. The fit uses the terms each fan's symmetry allows: meridional for
    pupil y, sagittal for pupil x.
  - It is computed as −2n[u(y + (z_v − z)M/N) − y_par·M/N]. There is no
    division by u, so an intermediate afocal space is read in angle.
- **A surface's row is the difference** of the sums through it and through
  the surface before. So it includes the fifth order the surface induces
  because the beam reaching it is already aberrated.
- **The rows add up to the totals.** The totals are the image-space fit:
  `transverse` (μ times each, 3μ for COMA3) gives C-IMG-22's
  `order_coefficients` (SA5, TCO5, OTSA, OSSA, ECOM, DIS5, SA7, TCO; AST5 =
  (TAS5 − SAG5)/4).
- **The third-order rows are the Seidel terms.** Each surface's SA3 … DIST3 is
  the core's `pupils.seidel_terms` with its signs reversed, for the paraxial
  chief ray.
- **Each term carries its spread**, the difference between the fits at
  ``scale`` and ``check_scale``, per surface and in total. μ is reported from
  the paraxial marginal ray.

**Not covered.**
- **Mirrors' sign convention**, which is C-IMG-45's (the index signed after
  each reflection).
- **Tilted, decentred and non-rotational surfaces.**
- **The coefficients F₁ and F₂, M₁ and M₃, N₁, N₂ and N₃ apart.** They need a
  skew fan; the textbook notebook reads them from a diagonal fan.
- **The analytic recursion.** Buchdahl's and Rimmer's equations are not
  implemented. This route measures what they compute.
- **A chief ray aimed at the real stop.** C-IMG-29's aimed tables are a
  different convention for the third order.

**Why silent.**
- **A per-surface fifth order is not observable at the image.** A wrong
  scaling, a wrong space or a wrong difference gives plausible numbers, and the
  totals still look right.
- **A program's summary converts with its own μ,** which may be a target
  rather than the traced angle. A copied summary then differs from real rays by
  a factor that nothing flags.

**Checked by.**
- `test_lens_buchdahl.py`, on a made-up triplet with its stop inside:
  - the third-order rows equal the core's Seidel terms;
  - the rows add up to the totals, and the totals times μ are the
    image-space fit;
  - the plane stop's row is zero;
  - a tilted surface and an even degree are refused (mirrors: C-IMG-45).
- The notebook `49_p1_fifth_order` reproduces a textbook's three per-surface
  tables entry by entry (private).
