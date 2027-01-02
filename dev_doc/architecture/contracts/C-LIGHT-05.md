---
id: C-LIGHT-05
title: The light a lens accepts from a gate is the overlap of its Jacobian-weighted pupil cone with the gate's cone at each height, as given, telecentric and with the best field lens
parties:
  provides: imaging_measures (lens_radiometry.accepted_etendue)
  relies:   a lens chosen for a gate (book, collection, generated starts) and the route's imaging branch
binds: imaging_measures (ray_tracing_shapely_optiland/lens_radiometry.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_light_lenses.py::test_ideal_lenses_accept_what_their_pupil_allows
witness: src-python/ray_tracing_shapely_optiland/tests/test_light_lenses.py::test_ideal_lenses_accept_what_their_pupil_allows
tracked_by: null
conflicts_with: null
refines: null
rationale: KC10
since: 0.7
---

# C-LIGHT-05 — Accepted étendue

**Assumptions.** An Optiland lens with its object at infinity and its
fields as angles; a `Gate` (its n sin θ and tilt used, its heights the
lens's chief-ray heights).

**Guarantees.**
- **The overlap.** At each gate height a grid of pupil rays gives the lens's
  cone in (L, M), each cell weighted by the Jacobian of the pupil-to-(L, M)
  map; the share is its area inside the gate's disc (radius n sin θ, centred
  at the gate's tilt × height) over the disc's area; the average over the
  gate weights each height by itself (ring area). Clear radii cut rays.
- **Ideal lenses** (paraxial, f = 40, F/2.8, ±8°): a telecentric stop accepts
  0.966 (theory 0.969, tan against sin); the stop at the lens 0.505 at the
  edge; the best field lens's tilt is −1/f within 10 %, and a gate made with
  that tilt is accepted as the field lens reading says, within 0.02.
- **Three readings:** as given, telecentric, and the best of 81 tilts (an
  ideal field lens made for this lens), with the edge against the centre.
- **Refused:** an object at a finite distance, a grid under 11, not one
  radius per surface.

**Not covered.** Light outside the meridional chief-ray heights' symmetry
(the cone is read in the plane of the field); aberrated gates.

**Checked by.** `test_light_lenses.py`; demonstrated in stream 52's notebooks.
