---
id: C-IMG-08
title: A lens on its axis, or with a group moved off it, is one lens in the sequential trace, the 2D section and the 3D trace
parties:
  provides: imaging_algebra, imaging_measures, imaging_agentic (lens_section: group_offsets, moved_optic, section_of; LensSection: frame, build, lit_scene (pupils, depths), offsets, moved; field_pupils, lit_section; SingletLens.symmetry; lens_blocks: lens_offsets, lens_section with axis, the lens_3d template)
  relies:   the 3D bridge (to_3d revolve, a flat light's depth_3d, components_3d, cemented_faces, spot_3d); Optiland's per-surface coordinate systems; C-IMG-05 (the 2D section against Optiland's trace)
binds: imaging_algebra, imaging_measures, imaging_agentic (core optical_elements/imaging/section.py; ray_tracing_shapely_optiland/lens_section.py, lens_blocks.py)
port: P-LENS-SECTION
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_3d.py::test_a_moved_group_reads_back_and_the_two_traces_still_agree
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_3d.py::test_a_decentred_doublet_moves_the_3d_image_as_the_sequential_one
tracked_by: null
conflicts_with: null
refines: C-IMG-05
rationale: KD5
since: 0.6
---

# C-IMG-08 — One lens, three traces, on or off its axis

**Assumptions.** A lens is decentred and tilted in its meridional plane, a
group of glasses at a time: a singlet, or glasses cemented, as one rigid
piece. Optiland holds each surface's place as an absolute coordinate system.
The 2D scene holds a glass's own line (`SingletLens.symmetry`) and the scene
axes; the 3D bridge revolves each glass about a line.

**Guarantees.**
- **The axis.** `LensSection.build` lays the lens along a scene axis: its
  own, `"axis"`, through its first vertex along +x, or one given (a name, a
  `SymmetryAxis`). Each glass is bound to it, and `coaxial_offsets` reads 0
  for a glass on it.
- **A group moved.** `moved_optic` turns each surface of a group about the
  group's pivot (halfway between its first and last vertices) and moves it
  across the axis, in Optiland's coordinate systems. `group_offsets` reads
  back what was set, and refuses a group whose surfaces are not one rigid
  piece, a surface moved outside a group, and a move out of the plane.
- **The section moves alike.** `section_of` moves the same groups in the 2D
  section by the same offsets. Its rims and stop are the lens's on the axis.
  The 2D and sequential traces then agree as `C-IMG-05` asks, to 10 nm.
  `coaxial_offsets` reads each glass's tilt exactly, and its decenter at its
  centroid.
- **3D.** `to_3d` revolves a glass moved off the scene axis about its own
  line. It makes a stop's two blockers one black ring. A face two glasses
  share has the other glass outside it on both (`cemented_faces`), so the
  light crossing it loses only that face's reflection. `spot_3d` gives the
  direct light's centroid and RMS radius, with the ghosts' power apart.
- **The beams are the lens's pupils.** `field_pupils` reads each field's
  pupil from Optiland's real rays where they cross the first vertex's
  plane: its chief ray's angle, its tangential marginal rays (the field's
  vignetting applied), and its depth, the distance between its sagittal
  marginal rays. `lit_section` makes each field's beam that pupil. A beam
  with a depth (`depth_3d`, kept by the scene file) is revolved into an
  ellipse of its width by its depth, so an oblique or vignetted field is
  lit as Optiland samples it.
- **A lens's JSON** keeps its groups' offsets (`Lens.to_dict`, `offsets`).

**Not covered.**
- Offsets out of the meridional plane, and rolls.
- A moved glass's own vignetting, beyond the rims it keeps.
- Tolerance analysis (sensitivities, Monte Carlo).
- The 3D trace's noise: it is stated with each reading.
- Fresnel weighting. The 3D trace loses each face's reflection, unevenly
  across a steep beam; Optiland traces uncoated faces without loss. At the
  Petzval's edge field the two centroids part by about 30 µm for this alone.

**Why silent.** Each trace runs whatever it is given. A decenter with the
wrong sign, a stop left behind by its group, a cemented face read as two
faces in air, or a lens revolved about the wrong line each give a plausible
image. Only a second trace of the same lens shows it.

**Checked by.** `test_lens_3d.py`, which covers:
- offsets read back, and the two traces agreeing on a moved doublet;
- the refusals;
- the cemented face against the Fresnel product;
- each field's beam lying between its pupil's lines, as deep as its
  sagittal rays stand apart (1/cos θ of its width at 30°);
- the stop ring passing its share;
- a decentred doublet's 3D image moving as the sequential image does.

Also `test_imaging_section.py` (the axis, and a group turned with its stop),
`test_lens_blocks.py` (`lens_offsets`, the JSON, the section along an axis),
`test_blocks_3d.py` (a beam with a depth is an ellipse), `test_scene_file.py`
(the depth kept and refused), and the notebook `45_p8_lens_3d` (the five lenses
in 3D, three fields each).
