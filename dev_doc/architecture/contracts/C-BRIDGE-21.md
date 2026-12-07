---
id: C-BRIDGE-21
title: Exported free-form faces (NURBS, Forbes Q2D, planes) traced in Optiland's sequential engine in the design's own frame, every hit checked against its face's rectangle and region, a ray that leaves a face counted and not valid
parties:
  provides: optiland_scene_bridge (ray_tracing_shapely_optiland.sequential_freeform - SequentialFace, sequential_system, trace_sequential, SequentialTrace)
  relies:   a free-form export checked by tracing (C-FREEFORM-02, C-MFG-19; F116's checks between the design rays and a face against the pair); Optiland's sequential NurbsGeometry and ForbesQ2dGeometry
binds: ray_tracing_shapely_optiland (sequential_freeform.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_sequential_freeform.py::test_c_bridge_21_a_paraboloid_focuses_as_a_nurbs_and_as_a_forbes; src-python/ray_tracing_shapely_optiland/tests/test_sequential_freeform.py::test_c_bridge_21_a_folded_mirror_focuses_each_quadrant; src-python/ray_tracing_shapely_optiland/tests/test_sequential_freeform.py::test_c_bridge_21_a_ray_off_the_face_is_counted_not_traced_silently
witness: src-python/ray_tracing_shapely_optiland/tests/test_sequential_freeform.py::test_c_bridge_21_a_ray_off_the_face_is_counted_not_traced_silently
tracked_by: null
conflicts_with: null
refines: C-BRIDGE-20
rationale: KB7
since: 0.4
---

# C-BRIDGE-21 — Exported free-form faces in the sequential engine, each hit checked

**Assumptions.** Faces in the order light meets them, each a NURBS net
(`C-FREEFORM-02`, design units), a Q2D export (`C-MFG-19`) or a plane,
placed at its vertex in the design's frame, the glass, "mirror" or air
after it; rays given by origin and direction, in any direction (light
falling along −z needs no turning over).

**Guarantees.**
- **Traced as exported.** `sequential_system` builds the Optiland system
  (an object plane, the faces, the last the image); `trace_sequential`
  returns each ray's hit on each face, its end and direction. A NURBS
  traces as its B-spline: its hits on the face to 1e-12, a paraboloid
  mirror's rays on its focus to 1e-9, and the XR Köhler's folded mirror
  each quadrant's rays on that quadrant's focus to 1e-9. A Forbes export
  traces to its normal residual (a mirror's focus within twice it times
  the focal length).
- **Every hit checked.** Optiland's NURBS pins a ray meeting its plane off
  the patch to the patch's edge, with no error, and refracts or reflects it
  there as if the face went on. Each hit is held to its face's rectangle
  (to 1e-9 of its size) and `region`: a ray off any face is not `valid`,
  and `left` counts it on the first face it left. The valid rays are
  traced as if the others were not there.

**Not covered.** A scene: no Fresnel split, no sides, no shading of one
face by another, no wall at a jump. Where a ray meets a NURBS near a jump
(knots of multiplicity p + 1) is not checked here: it is measured in the
Köhler export notebook.

**Checked by.** `test_sequential_freeform.py`.
