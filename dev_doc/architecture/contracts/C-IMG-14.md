---
id: C-IMG-14
title: A zoom is one lens in N configurations, its image held at each and its positions those of the cam curves; one lens is optimised over its configurations together
parties:
  provides: imaging_algebra, imaging_measures (core zoom.py: combined_power, Group, two_group_position, cam, donders, object_shift, astigmatism_shift_free; bridge lens_zoom.py: zoom_position, zoom, cam_table, groups_of, rms_across_field, set_field_angles; bridge lens_configurations.py: ConfigurationProblem, Configuration, element_moved, wavefront_residuals, focal_length_residual, desensitising, nominal_only; lens_tolerance.py's element_decenter and element_tilt_deg)
  relies:   Optiland's MultiConfiguration, paraxial solves and rigid-element moves (ElementDecenterTolerance, ElementTiltTolerance); scipy's brentq and least_squares (bridge only); the core's paraxial sums (C-IMG-12)
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/zoom.py; ray_tracing_shapely_optiland/lens_zoom.py, lens_configurations.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_zoom.py::test_the_core_places_the_groups_where_optiland_does
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_zoom.py::test_table_a1_5_is_the_mixed_rays_sums
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-14 — Zooms and lenses in several configurations

**Assumptions.** A rotationally symmetric lens on its axis, its object at
infinity for the zoom. Two moving gaps: the one after surface ``gap``
(changes the focal length) and the image distance (holds the image).
Distances in mm, positions from the image, negative in front of it.

**Guarantees.**
- **A position is solved, not guessed**: `zoom_position` sets the gap for the
  focal length (a root of the EFL, to 1e-12 mm in the gap), then the image
  distance for the paraxial focus; with an image height, the field for it;
  with an F-number, the entrance pupil f/N. `zoom` returns the positions as
  one `MultiConfiguration`.
- **The cam curves are the positions**: the lens split at the gap gives two
  thick groups (`groups_of`, the core's `Group` from the paraxial matrix), and
  `two_group_position` (eq. 18.2 with principal planes) places them where
  Optiland's solve does, to 1e-6 mm.
- **Object shifting** (Table A1.5): `object_shift` gives the coefficients of
  a moved object from those at infinity, the pupil's W̄040 and the slopes;
  they are the Seidel sums of the mixed rays, and of Optiland's paraxial rays
  from the near object, to 1e-9. The colour rows (eqs. 18.4, 18.5) with the
  pupil's chromatic coefficients.
- **Optimisation over configurations**: one lens, its variables shared, is
  derived into each configuration by a function; every configuration's
  residuals are minimised together. A configuration that cannot be traced
  reads a large residual, not an error. `desensitising` is Table 10.8: the
  nominal (focal length held) and each element decentred and tilted in turn,
  the image distance shared; `nominal_only` is the standard solution's
  problem.
- **Element tolerances**: each element's decentre (x, y) and tilt (about x,
  y) reach Optiland's `Tolerancing` as rigid moves; quick focus is refused
  with them, as with surface tilts.
- **Refusals.** Gaps not after surfaces 1 ≤ gap < back = K; a focal length
  no gap in the bracket reaches; a group of no power; an afocal group's
  principal planes; a Donders magnification of zero; surface lists of the
  wrong lengths.

**Not covered.**
- Zooms of three groups and more solved as lenses (the Donders afocal is
  thin, first order only); mechanically compensated zooms with more than one
  compensator; vignetting across the zoom.
- A desensitised lens is not promised better as built: the Monte Carlo
  judges it, the problem only lowers its merit.
- The reverse-tracing method of Fig. 18.10.

**Why silent.** A zoom position with the wrong root, an image distance left
from the last position, a thick group placed by its vertices instead of its
principal planes: each gives a lens that traces and a focal length that
reads plausibly. Only the two routes (the core's cam against Optiland's
solve, the formulas against Optiland's rays) show it.

**Checked by.**
- `test_lens_zoom.py`: a position's focal length, focus, F-number and field;
  the core's layout against Optiland's; the cam table; a moved element; a
  problem over configurations reaching its target; Table 10.8's labels;
  element tolerances; the refusals.
- `test_imaging_zoom.py`: eq. 18.2, thick groups by their matrix, Donders,
  Table A1.5 against the mixed rays with the colour rows, eq. 18.6, the
  refusals.

The notebook `46_p6_zoom_and_configurations` adds Fig. 18.2, Table 18.1 in
three positions, Fig. 18.5, a Donders telescope, a moved object by two
routes, and the Cooke desensitised and judged by Monte Carlo.
