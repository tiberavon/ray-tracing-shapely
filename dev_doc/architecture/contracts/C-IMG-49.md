---
id: C-IMG-49
title: A lens's section is traced on request into a context of its own - each object and face mapped to the lens's surface, in a barrel with a mount ring at each rim, its rims the record's clear semi-diameters, for the questions a sequential trace cannot answer
parties:
  provides: imaging_algebra (section.py: LensSection.face_map, LensSection.add_barrel, BARREL_NAMES, BARREL_MARGIN); imaging_measures (lens_section.py: traced_section); imaging_agentic (lens_blocks.py: the lens_section block's traced and overfill; lens_agentic.py: trace_lens_section); agentic_layer (agentic_db.py: populate_surface_tables and the tables surface_map, surface_hits, image_paths)
  relies:   C-IMG-05's section and its lit scene; C-IMG-47's prescription_of for the clear semi-diameters; the 2D simulator's record_surface_hits (each segment's object and edge); the core's set_context_from_result
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/section.py); imaging_measures (ray_tracing_shapely_optiland/lens_section.py); imaging_agentic (ray_tracing_shapely_optiland/lens_blocks.py, ray_tracing_shapely_optiland/lens_agentic.py); agentic_layer (ray_tracing_shapely/analysis/agentic_db.py)
port: P-RUN-BUNDLE
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_section.py::test_the_face_map_gives_each_object_and_face_its_surface; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_section.py::test_a_traced_doublet_s_paths_name_the_surfaces_they_met; src-python/ray_tracing_shapely_optiland/tests/test_lens_traced_section.py::test_a_traced_doublet_goes_into_a_context_of_its_own_its_faces_named; src-python/ray_tracing_shapely_optiland/tests/test_lens_traced_section.py::test_the_record_s_clear_semi_diameters_are_the_rims_and_a_narrow_face_stops_its_rays
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_traced_section.py::test_the_block_returns_the_run_and_the_tool_its_envelope
tracked_by: null
conflicts_with: null
refines: C-IMG-05
rationale: KC8
since: 0.7
---

# C-IMG-49 — A lens's section is traced on request, its faces named as surfaces

**Assumptions.**
- A coaxial lens the section can draw (`C-IMG-05`); a decentred or tilted group is drawn, but the barrel does not
  follow it.
- The questions asked of the run are the ones a sequential trace cannot answer: which paths a ghost takes, which
  rim stops which ray, which rays meet a glass's edge or the barrel, where light is totally reflected. The section
  is meridional, so it answers no question about sagittal or skew rays.

**Guarantees.**
- `face_map` gives every object `build`, `lit_scene` and `add_barrel` make, and each face of it, as one surface of
  the lens: a glass's `S1` and `S2` its front and back surfaces (a cemented surface is two faces with one
  number), its `RIM` no surface, a mirror its surface, the stop's blockers the stop, the detector the image
  surface, the barrel no surface, and each mount ring its surface.
- `add_barrel` puts two blockers along the lens just outside its largest rim, from where the first face reaches
  its rim to the last surface, and a ring at each surface's rim from the rim out to the barrel (none at the stop
  or a mirror); the first ring reaches as far out as the stop's blockers. A ray outside a surface's clear
  semi-diameter stops on that surface's ring.
- `traced_section` uses the record's clear semi-diameters as the rims when every surface has one, else the rims
  the section sizes from the lens's rays, and says which. It widens each field's beam by `overfill` about its
  centre, keeps rays down to 10^-4 of a source ray (two-reflection ghosts), and runs into a context named after
  the lens. The active context is left as it was.
- `surface_hits` has one row per segment that ended on a mapped object; `image_paths` one per ray at the image,
  its reflections and surfaces read from its own chain of parents. A ghost's two reflections are a later surface
  then an earlier one, and its light over its source's direct light is the product of the two Fresnel
  reflectances and the transmittances it crosses beyond the direct path.
- The block returns the run when `traced` is set, and the tool returns it in the error envelope.

**Invariants.** Every segment the simulator made is in `rays`; the three tables add names, never segments.

**On violation.** A non-positive `overfill` raises `ValueError` (the block's `BlockTypeError`, the tool's error
envelope); what `section_of` and `field_pupils` refuse is raised as they raise it. A lens the record cannot hold
keeps the drawn rims and the name "lens".
