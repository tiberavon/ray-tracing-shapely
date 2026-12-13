---
id: C-GRIN-03
title: A skew ray through a revolved or extruded element, traced in its 2D section with the reduced index, is the 3D ray - the same faces, points, directions and optical path
parties:
  provides: 'nonimaging_design (optical_elements.skew_trace.trace_skew); optiland_scene_bridge (RevolvedProfileSolid, add_rayfile_source_3d: the 3D trace it is checked against)'
  relies:   a revolved or extruded design's skew rays assessed without leaving 2D (the RXI's, a lens's off the meridian)
binds: nonimaging_design (skew_trace.py)
port: P-PROFILE
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_skew_trace.py::test_c_grin_03_a_skew_ray_through_a_revolved_lens_is_the_3d_ray; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_skew_trace.py::test_c_grin_03_an_extruded_prism_through_tir_to_its_absorbing_base; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_skew_trace.py::test_turning_the_ray_about_the_axis_turns_the_trace_and_the_flux_is_fresnels; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_skew_trace.py::test_a_graded_medium_converges_on_the_closed_form; src-python/ray_tracing_shapely_optiland/tests/test_skew_trace_3d.py::test_c_grin_03_a_revolved_singlet; src-python/ray_tracing_shapely_optiland/tests/test_skew_trace_3d.py::test_c_grin_03_the_rxis_skew_rays
witness: src-python/ray_tracing_shapely_optiland/tests/test_skew_trace_3d.py::test_c_grin_03_the_rxis_skew_rays
tracked_by: null
conflicts_with: null
refines: C-GRIN-02
rationale: KD5
since: 0.4
---

# C-GRIN-03 — A skew ray traced in the section is the 3D ray

**Assumptions.** A 2D glass with an outline whose spans are its faces
(lines, arcs, conics, aspheres, splines), with their labels and mechanisms;
a generator: a revolve about a line of the plane, or an extrusion (taken as
infinite: its end caps are not traced). A 3D ray in the scene frame
(a, b, c), c out of the plane, as the bridge reports rays.

**Guarantees.**
- **The reduction** (Chaves Ch. 14, §17.5). A revolve keeps h = ρ p_φ and
  the ray moves in its meridian half-plane in n*² = n² − h²/ρ²; an
  extrusion keeps p₃ and the ray moves in the section in n*² = n² − p₃². At
  a face, Snell's law with n* on both sides, and total internal reflection
  where the far side's n*² is less than the tangent momentum squared. The
  azimuth (dφ/dσ = h/ρ²) or x₃ (dx₃/dσ = p₃) rides along, and the 3D ray is
  put back together from them.
- **Exact in a uniform medium.** The reduced trace is followed in closed
  form: through a revolved singlet and an extruded prism (a TIR included)
  the faces, hit points (10⁻¹²), end point on a plane (10⁻¹¹), directions
  (10⁻¹³) and optical path (10⁻¹⁰) are those of a closed-form 3D trace of
  straight lines and spheres or planes.
- **The 3D bridge's ray.** As a one-record rayfile through the solid the
  bridge revolves from the element's profile, the records that took the
  transmitted branch at every refraction meet the same faces in the same
  order at the same points within 10⁻⁹ (seen: 10⁻¹³): a revolved singlet,
  and the RXI through its mirrors, a TIR at its top and its spline faces.
- **Symmetry and flux.** Turning the ray about the axis turns the trace; the
  flux is the unpolarised Fresnel transmittance at each refraction, ½(t_s +
  t_p) from the 3D angles (the bridge's rule), (1 − 0.04)² on the axis of
  an n = 1.5 singlet; a mirror's reflectance; zero once absorbed at a face
  with no mechanism (the bridge's absorbing face).
- **A graded medium** (a `grin.Medium` in the section's coordinates): RK4
  in σ, the step near a revolve's axis at most `near_axis` ρ. A ray turning
  0.009 from the axis converges on the closed form, the error falling about
  sixteen-fold as `near_axis` halves, 10⁻⁹ at 0.025.

**Not covered.** The bridge's reflected Fresnel branches (the section trace
follows the transmitted one); a ray that enters and leaves within one step
(a graze across a corner); an extrusion's end caps; a GRIN glass of the 2D scene (`trace_skew`
takes a `grin.Medium`, not a `GrinGlass`).

**Checked by.** `test_skew_trace.py`, `test_skew_trace_3d.py`.
