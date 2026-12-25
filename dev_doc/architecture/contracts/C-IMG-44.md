---
id: C-IMG-44
title: Manufacture's arithmetic is stated and test plates are fitted one surface at a time; the nearest plate, the edging axis through two centres, and the wavefront a figure error makes
parties:
  provides: imaging_algebra (tolerancing.py: nearest_test_plate, TestPlate, centring_axis, CentringAxis, wavefront_per_sag); imaging_measures (lens_staged.py: fit_test_plates, PlateFit, PlateStep)
  relies:   the core's Newton rings (radius_to_rings) and damped least squares; the bridge's LensVariables and optimise_stage with their solves (the angle solve, the paraxial image); Optiland's paraxial focal length
binds: imaging_algebra (optical_elements/imaging/tolerancing.py); imaging_measures (ray_tracing_shapely_optiland/lens_staged.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_staged.py::test_test_plate_fitting_one_surface_at_a_time
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_tolerancing.py::test_nearest_test_plate
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.6
---

# C-IMG-44 — Test plates, centring and figure

**Assumptions.**
- A plate list is radii without sign: one plate pair serves a convex and a concave surface. `math.inf` in the list
  is a flat.
- A Newton ring is half the test wavelength of sag difference at the surface's semi-diameter (He-Ne by default),
  as `radius_to_rings` counts it.
- A glass's faces are spheres (or planes) with centres on the mechanical axis, except for the decentre being
  asked about.

**Guarantees.**
- **The nearest plate** (`nearest_test_plate`): the plate takes the surface's sign; a flat carries none. With a
  semi-diameter, the plates are ranked by the rings between surface and plate; without one, by the relative change
  of curvature. A flat's rings are the surface's whole sag. Refused: a plane surface, an empty list, a radius
  that is not positive, and no plate reaching the semi-diameter.
- **Fitting** (`fit_test_plates`): the lens is first reoptimised with all its variables, so the loss is the
  plates' alone. Then, at each step:
  - the free surface nearest a plate goes on it;
  - the remaining free curvatures, the named thicknesses and the defocus are reoptimised, with the angle solve
    holding the focal length.

  The angle-solve surface goes on its plate last. The focal length is then let go, and only the thicknesses and
  defocus are reoptimised. Each step records the surface, its radius before, the plate, the rings, the merit (root
  sum square of the defects) and the focal length. The lens is changed in place.
- **The edging axis** (`centring_axis`): the line through the two centres of curvature, when the second face is
  decentred across the first. Its tilt is atan(decentre / (t + r2 − r1)). It crosses the first vertex's plane at
  −decentre · r1 / (t + r2 − r1). A plane face's centre is at infinity: the axis is then its normal through the
  other centre. A monocentric glass (the centres coinciding) and two plane faces are refused.
- **Figure** (`wavefront_per_sag`): the wavefront per unit sag of figure error is |n′ − n| at a refracting surface
  and 2n at a mirror in a medium of index n.

**Not covered.**
- **Which plates a shop has.** The lists are the caller's. The fit is greedy, one surface at a time, and does not
  search the orders in which surfaces could be fitted.
- **Thicknesses on stock values**, spacers, and the cost of a plate.
- **Centring tolerance.** The axis is geometry. How much edge a shop will grind away, and the wedge it accepts,
  are not modelled. Aspheres and toroids are not covered.
- **Figure as a power spectrum.** The factor holds for slopes small enough that the ray paths do not change.

**Why silent.**
- **A signed plate list.** Matching −20.3 to the plate 20 by signed difference picks the flat or the wrong plate,
  with no error. The fit then reoptimises around a needless change.
- **Fitting the focal-length surface early.** Without the angle solve the focal length drifts at every later
  step, and the merit still looks fine.
- **The centre distance's sign.** The axis tilt written as atan2 of a negative distance turns the axis by 180°,
  and only the tilt column shows it.

**Checked by.**
- `test_imaging_tolerancing.py`:
  - the axis of a 2 mm-centred meniscus, worked by hand;
  - a biconvex lens's axis ten times steadier;
  - plane faces, and the refusals;
  - the four figure factors;
  - the nearest plate by curvature and by rings (a flat's rings from the sag), and the refusals.
- `test_lens_staged.py`: a made-up doublet fitted to a 3 % list.
  - Every surface ends on a plate, and the surface holding the focal length goes last.
  - The focal length is held until then and recorded after.
  - The refusals.
- The notebook `49_p10_manufacturability` runs a textbook's chapter on manufacture as experiments (private).
