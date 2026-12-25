---
id: C-IMG-25
title: A lens is toleranced from a per-surface table with a distribution per kind of error and judged by any measure of the as-built lens, the assembler's compensations made inside the measure; the shop grades and the budget arithmetic are exact
parties:
  provides: imaging_algebra (core optical_elements/imaging/tolerancing.py: sag_error, per_item, combined, error_budget, rescale_tolerance, neutral_point); manufacturability (core optical_elements/manufacturing/tolerances.py: FABRICATION_GRADES, the element_decenter, element_tilt and inhomogeneity modes); imaging_measures (bridge lens_tolerance.py: tolerance_places, build_tolerancing with per-place limits, per-kind distributions and extra tolerances, compensated_rms, mtf_at_best_focus, monte_carlo_measure, ToleranceSweepSpec with a measure, optic_from_json with fields and apertures)
  relies:   numpy (core); Optiland's tolerancing types and distributions, its wavefront and FFT MTF (bridge)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/tolerancing.py); manufacturability (ray_tracing_shapely/optical_elements/manufacturing/tolerances.py); imaging_measures (ray_tracing_shapely_optiland/lens_tolerance.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_tolerance.py::test_a_per_surface_table_and_its_distributions
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_tolerancing.py::test_root_n_rule_and_budgets
tracked_by: null
conflicts_with: null
refines: C-IMG-08
rationale: KD5
since: 0.6
---

# C-IMG-25 — A tolerance table per surface, any measure of the as-built lens

**Assumptions.** A sequential Optiland lens. Each tolerance is a symmetric
± limit. The measure is a function of the lens alone, and it makes the
compensations an assembler would (focus, tilt) itself.

**Guarantees.**
- **Places** (bridge): `tolerance_places` names where each tolerance key
  applies: gaps, glasses (each glass, the second of a cemented pair too),
  curved surfaces, or elements by their first surface. A limit is one number
  for all of them or a `{place: limit}` table; a place the lens does not have
  is refused, and text keys (from JSON) are read as numbers.
- **The table's columns**: a radius in millimetres (`radius_mm`), the Abbe
  number in per cent of each glass's (`abbe_percent`), an element's wedge as
  its last face tilted (`element_wedge_arcmin`), and any Optiland tolerance as
  it is (`extra`, an element turned about its own pivot, say). Fringes and
  irregularity are counted over a surface's radial aperture when it has one.
- **Distributions**: one for all, or one per tolerance key; a key not named
  draws from the truncated normal.
- **The Monte Carlo** (`monte_carlo_measure`): every tolerance drawn at once
  in a fixed order from one seeded generator, the measure read, the lens put
  back exactly. It returns the nominal, each trial's value and change, and
  each trial's draws. A measure may return one number or one per field. The
  same runs as a stored, chunked sweep (`ToleranceSweepSpec` with `measure`),
  its merge giving the mean, standard deviation and two-sigma ends per field.
- **Measures**: `compensated_rms` is the polychromatic RMS wavefront less
  each wavelength's piston and tilt and one focus shift common to all
  wavelengths (so longitudinal colour stays). `mtf_at_best_focus` is the
  polychromatic MTF (the mean of each wavelength's) at a frequency and
  azimuth for each field, at the image distance where their weighted mean is
  best, searched from the better of the image as found and the image moved
  by the axial wavefront's focus term (either way); the image distance is put
  back afterwards. (Far from focus the MTF is flat with side lobes, and a
  search started there is lost; Optiland's quick focus is no start under
  decentres.)
- **The grades** (core): Shannon's Table 6.2 in its three grades, each entry
  with its perturbation modes; the bridge maps each but the wavefront
  residual and the homogeneity, which it names as not traced.
- **The arithmetic** (core): eq. 6.1, the root-N rule each way, the shares
  of an RSS budget in proportions, a linear tolerance moved between shares,
  and the neutral point −b/a of coma a·d + b·θ.
- **Refusals**: an unknown tolerance, place, distribution or azimuth; a
  negative limit; weights not one per field; fewer than two trials; quick
  focus with tilts, decentres or extra tolerances; a zero radius, n below
  1, proportions all zero or negative, a zero share, no coma per decenter.

**Not covered.**
- Asymmetric limits, homogeneity, and a wedge's face chosen for the user:
  the table's `element_wedge_arcmin` tilts the last face, and a drawing that
  means the front face says so with `surface_tilt_arcmin`. The two can differ
  by a large factor next to a near-zero airspace.
- CODE V's statistical estimate of cumulative probabilities: here they come
  from the trials.
- A polychromatic MTF weighted by a spectrum, or summed as complex OTFs.

**Why silent.** A Monte Carlo always gives numbers. The wrong face for a
wedge, a distribution left at its default, or a measure that does not refocus
gives a yield that looks plausible and is wrong.

**Checked by.**
- `test_imaging_tolerancing.py`, on made-up numbers: eq. 6.1 against the
  exact sag, the root-N rule each way, budgets and rescaling, the neutral
  point cancelling the coma, the refusals.
- `test_manufacturing_tolerancing.py`: Table 6.2's grades and names.
- `test_lens_tolerance.py`, on a made-up doublet: a per-surface table placed
  where it says, refused where the lens has no such place, its distributions
  per kind, a seeded Monte Carlo of a measure repeated exactly and the lens
  put back; `compensated_rms` of a perfect lens defocused is zero with the
  focus removed and the defocus's RMS without.
- The notebook `47_p6_tolerancing` tolerances a textbook's doublet and double
  Gauss and checks its tables (private).
