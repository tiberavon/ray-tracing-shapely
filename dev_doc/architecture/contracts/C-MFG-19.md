---
id: C-MFG-19
title: A designed face exports as a Forbes surface (Q2D for a free-form face, Q for a face of revolution) fitted on Optiland's own basis, read back through Optiland's geometry, its sag and normal residuals reported between its fitted points and refused above tolerance, a fold or a jump named
parties:
  provides: optiland_scene_bridge (ray_tracing_shapely_optiland.freeform_export - export_forbes_q2d, export_forbes_q, ForbesExport, Q2D_LADDER)
  relies:   manufacturability (a free-form or aspheric face handed to the toolmaker in a form a lens-design program reads, as C-MFG-05's even asphere); Optiland's ForbesQ2dGeometry and ForbesQNormalSlopeGeometry
binds: ray_tracing_shapely_optiland (freeform_export.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_freeform_export.py::test_c_mfg_19_a_sphere_is_its_base_sphere; src-python/ray_tracing_shapely_optiland/tests/test_freeform_export.py::test_c_mfg_19_a_fold_is_not_a_polynomial; src-python/ray_tracing_shapely_optiland/tests/test_freeform_export.py::test_c_mfg_19_tolerances_and_refusals; src-python/ray_tracing_shapely_optiland/tests/test_freeform_export.py::test_c_mfg_19_a_face_of_revolution
witness: src-python/ray_tracing_shapely_optiland/tests/test_freeform_export.py::test_c_mfg_19_tolerances_and_refusals
tracked_by: null
conflicts_with: null
refines: C-MFG-05
rationale: KD1
since: 0.4
---

# C-MFG-19 — A face exported as a Forbes surface says how far it is from the design, and is refused past its tolerance

**Assumptions.** A free-form face (a `BSplineSurface`, `C-FREEFORM-01`),
optionally cut to a region (a trimmed lens's outline), or a designed
glass's labelled face of revolution (as `export_surface` takes it,
`C-MFG-05`); a `PhysicalScale` (`C-MFG-14`); a sag tolerance (µm) and a
normal tolerance (µrad), by default `export_surface`'s 1 µm and 200 µrad.

**Guarantees.**
- **The fit.** `export_forbes_q2d` fits a Q2D surface (a base sphere plus
  azimuthal orders m = 0..M, radial n = 0..N−1, cosine and sine), its
  vertex at (0, 0) or a given point of the face; `export_forbes_q` a Q
  (normal-slope) surface, its vertex and axis the even-asphere scan fit's.
  Each is a linear least squares on sag and slope together, its columns
  Optiland's own sag with one coefficient set to 1 (no basis re-implemented);
  the normalisation radius just beyond the farthest point checked (Optiland's
  sag is not smooth past u = 1). The base: Q2D, the vertex sphere fitted to
  the sag; Q, the sphere through the vertex and the rim (the Q departure
  vanishes at u = 1).
- **Read back, between the fitted points.** The geometry Optiland builds
  from the exported coefficients is evaluated on the check points (a grid
  at least as fine as the fit's, or at least as many points along the
  meridian): the sag along z (Q2D) or the axis (Q) and the angle between
  the normals, each as an RMS and a maximum, in µm and µrad at the scale.
- **The orders.** The fewest from a ladder (Q2D: `Q2D_LADDER`, (2, 4) to
  (12, 14); Q: 0 to `max_terms` radial terms) within tolerance, or those
  given; every rung tried reported (`candidates`).
- **Refused above tolerance.** Outside it on every rung the export raises
  `ExportError` with the best rung's sag and normal and the tolerance;
  a face with folds or jumps (`creases`, `C-FREEFORM-02`) has them named
  and the NURBS pointed to. With `accept` the best is returned marked
  (`within` False, "OUTSIDE").
- **Exact cases.** A sphere exports as its base sphere with no terms (Q2D:
  terms below the interpolant's error; Q: none, the radius to 1e-7); a
  parabola as a Q within tolerance on one term.
- **Units.** Fitted in design units; `geometry`, `surface_kwargs` and
  `to_dict` in design units or mm, every length (radius, normalisation
  radius, coefficients) times the scale; `flip` turns it over.

**Invariants.** A check coarser than the fit, a vertex outside the face,
fewer fit equations than terms, a face of revolution turning parallel to
its axis, raise.

**Not covered.** A conic base (K = 0 always); a free-form face's tilt (the
vertex frame is the design's). Whether a residual matters to the light is
the trace's question (`C-BRIDGE-21`, the export notebooks).

**Checked by.** `test_freeform_export.py` (the bridge's).
