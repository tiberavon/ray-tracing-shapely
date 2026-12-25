---
id: C-IMG-19
title: A lens with conic and aspheric faces and mirrors is one lens in the sequential trace, the 2D section and the 3D trace, its obscured light and its sky light counted apart
parties:
  provides: imaging_algebra, imaging_measures (core section.py: LensSection's conic and aspheric faces, mirrors and holes, lit_scene's detector facing the light and sized to the field; core lenses/singlet.py: face_sag, reaches; bridge lens_section.py: section_of, compare_section, obscured, HOLE_MARGIN; bridge blocks.py: to_3d pairing a holed mirror's halves into one ring, spot_3d's mirror rule and obscured_watts; bridge geometry.py: CutConicGeometry's self-hit threshold)
  relies:   Optiland's sequential trace (conics, even aspheres, mirrors), its non-sequential tracer and its ConicGeometry; the core simulator's ConicMirror and its glass edges; C-IMG-05 and C-IMG-08 for spheres and planes
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/section.py, optical_elements/lenses/singlet.py; ray_tracing_shapely_optiland/lens_section.py, blocks.py, geometry.py)
port: P-LENS-SECTION
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_mirrors_3d.py::test_its_rays_land_where_the_sequential_trace_puts_them
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_section.py::test_a_two_mirror_telescope_agrees_and_its_central_rays_are_obscured
tracked_by: null
conflicts_with: null
refines: C-IMG-08
rationale: KD5
since: 0.6
---

# C-IMG-19 — Conics, aspheres and mirrors in 2D and 3D

**Assumptions.** A coaxial lens as an Optiland ``Optic``: spheres, planes, conics and
even aspheres, refracting or reflecting; a mirror may be holed where a later mirror
or the image stands behind it. The object at infinity, fields as angles.

**Guarantees.**
- **2D**: the section draws each conic and aspheric face by its exact sag
  (`face_sag`) and each mirror as a reflecting curve, holed where the light passes
  back through it. Its meridional rays reach the image as Optiland's do, to 10 nm
  (`compare_section`); a ray a mirror or a glass stands in front of is counted as
  obscured, not compared, and one the 2D scene lets through counts against the
  agreement.
- **3D**: `to_3d(..., "revolve")` turns a holed mirror's two halves into one ring
  whose inner radius is the hole. Each 3D ray that meets the lens's faces once each,
  in order, lands on the image plane where Optiland's sequential trace started from
  the same point puts it, to 1e-5 mm (the mirror systems checked agree to 1e-10).
- **What reaches the image, read by `spot_3d`** in a scene with mirrors: light that
  met no mirror (sky light) or turned back off a non-mirror face is ghost; light that
  crossed the detector's back before reaching its face is obscured
  (``obscured_watts``) and is not part of the spot. A scene without mirrors reads as
  before.
- **The detector faces the light**: `lit_scene` turns the image detector toward the
  last surface's outgoing light, and sizes it to the field when it stands inside
  the lens's length (a Schmidt camera's image).
- **No self-hit**: a ray reflected by a cut conic (a holed mirror) does not meet the
  same face again where it left it; the threshold is 1e-11 of the ray's largest
  coordinate.

**Not covered.**
- Off-axis or decentred mirror systems, and spiders or other supports.
- Aspheres beyond the even polynomial (no odd terms, no Zernike or freeform faces).
- The 3D scene's ghosts are measured, not set against a first-order ghost list
  (C-IMG-13 covers refracting lenses).

**Why silent.** A mirror that passes 2 % of its light unreflected, or a detector
whose back is read as image, gives a spot that is a little too large and a power
that is a little too high, and nothing fails.

**Checked by.**
- `test_mirrors_3d.py`: a made-up two-mirror telescope's holed primary is one ring;
  its 3D rays land on the sequential ones to 1e-9 mm; no ray meets the primary again;
  its sky light is ghost. A made-up Schmidt-like camera: its detector obscures part
  of the beam, and its spot is the sequential one.
- `test_lens_section.py`: a conic singlet and a two-mirror telescope agree with
  Optiland, the telescope's central rays obscured.
- `test_imaging_section.py` and `test_conic_mirror.py` (core): conic and aspheric
  faces, mirrors and holes in the section.
- The notebook `46_p11_conics_aspheres_mirrors_in_2d_and_3d` does the same on a
  textbook's Schmidt camera, a Ritchey–Chrétien on the Hubble layout and a phone
  lens (private).
