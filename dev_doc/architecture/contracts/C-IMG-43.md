---
id: C-IMG-43
title: A decentred listing states SIGMA's convention; each surface is placed from one axis or a new axis, built in Optiland in absolute coordinates, and focused by two close real rays
parties:
  provides: imaging_algebra (decentred.py: DecentredSurface, SurfaceFrame, surface_frames, sigma_rotation, fixed_axis_angles, closest_approach); imaging_measures (lens_decentred.py: DecentredLens, decentred_optic, trace_rays, TwoRayFocus, two_ray_focus)
  relies:   Optiland's sequential surfaces placed by absolute position and turns about the fixed x, y and z axes (applied x, then y, then z), its conics, Abbe and ideal materials and its real-ray trace
binds: imaging_algebra (optical_elements/imaging/decentred.py); imaging_measures (ray_tracing_shapely_optiland/lens_decentred.py)
port: P-LENS-PRESCRIPTION
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_decentred.py::test_a_fold_set_up_two_ways_is_the_unfolded_lens
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_decentred.py::test_the_tilts_signs
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.6
---

# C-IMG-43 — A decentred listing and its two-ray focus

**Assumptions.**
- A listing is a list of surfaces, the last of them the image surface. Each row carries the separation and
  index of the space before its surface. The first surface sits at the origin of the first axis.
- Each surface's curvature, conic and clear radius are in its own frame. Tilts are in degrees.
- The first surface is the stop unless another is named. Rays enter along +z, or at a stated direction.

**Guarantees.**
- **The order** (`sigma_rotation`, `surface_frames`): decentre (dx, dy) on the current axis, then α about x,
  then β about the new y′, then γ about the new z″, each about the decentred vertex. The frame is
  Rx(α)·Ry(β)·Rz(γ), with these signs:
  - a positive α leans the normal toward +y, so a plane mirror at α = +45° sends a ray along z toward −y;
  - a positive β leans it toward +x, so a mirror at β = +45° sends the ray toward −x (the opposite of Code V's β);
  - γ turns as a standard rotation about z.
- **One axis or a new axis.** The vertex is at (dx, dy, z) on the current axis, with z the previous surface's z
  plus the separation. Decentres do not accumulate. A new-axis surface makes its own decentred, tilted frame
  the axis, with z starting again from 0. A fold after a mirror at α therefore carries the axis on at 180 + 2α.
- **In Optiland** (`decentred_optic`): each surface goes in at its absolute vertex, with the turns about the
  fixed axes (`fixed_axis_angles`) that give its frame. Mirrors are mirrors. A space with a dispersion is an
  Abbe glass at n and V = (n − 1)/dispersion; without one it is an index alone. Planes in one medium that are
  not the stop, not a mirror and not the image are left out unless asked for. `index_of` says what each listed
  surface became.
- **Real rays** (`trace_rays`): rays from any points in any directions. The result is each surface's
  intersection and direction in global coordinates.
- **The two-ray focus** (`two_ray_focus`): two parallel rays a stated offset apart. The result is their point of
  closest approach after the last surface before the image, the gap between them there, the distance along the
  first ray, and offset / sin(angle between them) as the focal length. Rays that leave parallel, or that the
  lens does not pass, are refused.

**Not covered.**
- **SIGMA's printed numbers by themselves.** SIGMA's image position is the crossing of a pair a finite distance
  apart (1 % of the first clear radius matches the printed positions), so it includes that pair's aberrations.
  Its focal length is the limit of a close pair. Choosing the offset is the caller's job.
- **Skew pairs.** With α and β both set, the pair does not meet (gap > 0). The angle between the rays then
  differs from the y direction cosine that a program may print as its focal length.
- **Toroids, offset aspheres as a mechanical centre, and surfaces with an active side.** Optiland chooses each
  intersection from the ray, so a surface listed turned by 180° traces like the same surface with its curvature
  reversed.
- **Optimisation of a decentred system.** No merit function is defined here.

**Why silent.**
- **The β sign.** A listing written for a program with the opposite β traces without complaint. Its fold goes
  the other way in x and its image lands elsewhere.
- **The order of rotations.** Applying β before α, or about the global y, gives a frame that differs at second
  order in the angles. At 5° the image moves by hundredths of a millimetre, which looks like rounding.
- **The separation's space.** Taking a row's separation as the space after its surface, as in a centred
  listing, shifts every surface by one row. The lens still traces.

**Checked by.**
- `test_imaging_decentred.py`:
  - the signs of α, β and γ on plane mirrors;
  - `fixed_axis_angles` giving the frame back, including the gimbal case, and refusing a non-rotation;
  - global decentres and a new-axis fold at α −90;
  - the closest approach of two rays, and its refusals.
- `test_lens_decentred.py`:
  - a spherical mirror tilted by α and by β has Coddington's tangential and sagittal focal lengths (f cos θ and
    f / cos θ);
  - a fold built with a new-axis surface, and again globally, focuses like the unfolded lens;
  - refusals.
- The notebook `49_p9_decentred_systems` reads a textbook's decentred listings (private).
