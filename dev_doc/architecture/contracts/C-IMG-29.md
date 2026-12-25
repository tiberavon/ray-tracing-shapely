---
id: C-IMG-29
title: A per-surface Seidel table names its chief ray, either the paraxial ray through the stop's centre or the chief ray aimed at the real one, and reports the stop shift between the two
parties:
  provides: imaging_algebra (core optical_elements/imaging/seidel_tables.py: paraxial_surfaces, real_meridional, aimed_chief_start, seidel_table, SeidelTable; pupils.seidel_terms); imaging_measures (bridge lens_tables.py: aimed_chief_start, seidel_table_from_optic)
  relies:   numpy (core); pupils.seidel_sums and SeidelSums.stop_shifted, mirrors.aspheric_sums (core); Optiland's iterative ray aiming (bridge)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/seidel_tables.py); imaging_measures (ray_tracing_shapely_optiland/lens_tables.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_seidel_tables.py::test_the_aimed_table_is_a_stop_shift_of_the_paraxial_one
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_tables.py::test_optiland_aims_the_chief_ray_where_the_core_does
tracked_by: null
conflicts_with: null
refines: C-IMG-22
rationale: KD5
since: 0.6
---

# C-IMG-29 — A Seidel table names its chief ray

**Assumptions.**
- A rotationally symmetric system: refracting and reflecting surfaces,
  spheres, conics and even aspheric terms, its fields along y.
- A mirror is written as n′ = −n. The spaces after an odd number of
  reflections are negative.
- The object is at infinity (the field is an angle), or at a finite
  distance (the field is a height).
- The stop is one of the surfaces. Its opening is given by the entrance
  pupil, or by the object-space slope of the marginal ray.

**Guarantees.**
- **The terms per surface** (`pupils.seidel_terms`): one record of the
  seven sums per surface, in Welford's sign. `seidel_sums` adds them in the
  same order, so its results are unchanged bit for bit.
- **The table** (`seidel_table`) gives the paraxial rays at each surface,
  the terms, the conic and aspheric rows, their sums, the invariant, which
  chief ray was used, and the stop shift S̄ = Δȳ/y at the first surface.
  - **The paraxial chief ray** (the default) crosses the stop's centre.
  - **The aimed chief ray** (`aimed=True`) starts where the real chief
    ray, the one through the stop's centre, crosses the first vertex plane.
    Some design programs print their tables this way.
  - **A given start** (`chief=(height, slope)`) is used as it stands. The
    table refuses `aimed` together with `chief`.
  - The two tables differ by a stop shift alone: the aimed one is the
    paraxial one moved by S̄ (`SeidelSums.stop_shifted`). S_I, S_IV and
    the axial colour do not depend on the chief ray.
  - With the stop at the first surface the two chief rays coincide, and S̄
    is 0.
  - The lens database and its block `lens_tables` trace either, as asked
    (`chief`, C-IMG-48).
- **The conic and aspheric rows**: q = Δn(κc³ + 8A₄)y⁴ per surface, added to
  S_I and moved into the other sums by the chief ray's height.
- **The real meridional trace** (`real_meridional`): conics and even terms
  from h⁴, Snell's law by vector, and reflection where n′ = −n. A paraboloid
  focuses an axial beam to a point, and a plate keeps the ray's direction.
- **The aim** (`aimed_chief_start`) is found by secant on the vertex-plane
  height (object at infinity) or on the slope from the object point (finite
  object), from the paraxial start. A step that loses the ray is halved.
- **Optiland's route** (`lens_tables.aimed_chief_start`): Optiland's
  iterative ray aiming for one field angle, read where the ray crosses the
  first vertex plane. Optiland's aiming mode is put back afterwards. At the
  glass's own wavelength it matches the core's aim within 1e-5, and the
  sums from it agree within 1e-6.
- **Refusals**:
  - Lists of the wrong lengths.
  - A stop outside the surfaces.
  - A field angle of 90° or more.
  - A missing pupil, or a missing slope for a finite object.
  - `aimed` together with `chief`.
  - A chief ray that misses a surface or totally reflects.
  - An aim that does not converge.
  - In the bridge: an object at a finite distance, fields not given as
    angles, or a field beyond the largest one.

**Not covered.**
- Skew rays and fields along x.
- Decentred or tilted surfaces.
- Odd aspheric terms, and surfaces other than conics with even terms.
- Higher-order aberrations. The table is third order only, whichever chief
  ray it starts from.
- Index changes per space are given by the caller. The table does not look
  up glasses.

**Why silent.** Both chief rays give a plausible table. When the stop is
inside the system, a table from one convention compared with a printed
table from the other is off in S_II, S_III and S_V, with errors from a few
parts in 10⁻⁵ up to whole units. It looks like a wrong prescription,
not like a different chief ray. S_I and S_IV agree either way, so a check
on them alone does not show it. Naming the chief ray and reporting the stop
shift turns the difference into one number.

**Checked by.**
- `test_imaging_seidel_tables.py` (a made-up triplet):
  - the terms add up to the sums;
  - the aimed table is the paraxial one moved by its stop shift, with S_I,
    S_IV and the axial colour unchanged, and the aimed chief ray is 0 at the
    stop;
  - a given start gives the same table;
  - a front stop needs no aim;
  - a paraboloid focuses, and Snell's law holds through a plate;
  - a near object's chief ray is found by its slope;
  - the refusals.
- `test_lens_tables.py` (the same triplet in Optiland): Optiland aims the
  chief ray where the core does, and the sums agree; its aiming mode is put
  back; the refusals.
- The notebook `48_p1_seidel_tables` reads published design listings
  (private).
