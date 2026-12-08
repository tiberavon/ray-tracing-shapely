---
id: C-DRW-11
title: Route A's singlet is the drawing's; Optiland's sag of each face, the centre thickness and the diameter equal the design's before Optiland draws it, and nothing is written otherwise
parties:
  provides: cad_export (iso10110.sequential_singlet, iso10110.check_singlet, iso10110.build_iso10110)
  relies:   the optician reading an ISO 10110 element drawing; Optiland's optiland.iso10110 (optional, OPTILAND_PIN); C-DRW-02 (the prescriptions)
binds: cad_export (iso10110.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_cad/tests/test_iso10110.py::test_c_drw_11_the_singlet_is_the_drawings; src-python/ray_tracing_shapely_cad/tests/test_iso10110.py::test_c_drw_11_a_prescription_not_the_design_and_a_part_not_a_singlet; src-python/ray_tracing_shapely_cad/tests/test_iso10110.py::test_c_drw_11_route_a_draws_the_singlet; src-python/ray_tracing_shapely_cad/tests/test_iso10110.py::test_without_iso10110_route_a_says_what_to_install
witness: src-python/ray_tracing_shapely_cad/tests/test_iso10110.py::test_c_drw_11_the_singlet_is_the_drawings
tracked_by: null
conflicts_with: null
refines: C-DRW-02
rationale: KD1
since: 0.1
---

# C-DRW-11 — Route A's singlet is the drawing's

**Assumptions.** A revolved part with exactly one entrance and one exit
face, each a plane, sphere, conic or even asphere crossing the axis; its
material's glass code. Optiland's `iso10110`, which is on Optiland's master
branch and not in a release (D6, amended): it is detected at import, and
tested against the pinned commit `OPTILAND_PIN`.

**Guarantees.**
- **The singlet.** The faces in the order the light meets them, each
  radius and its terms signed by the face's own sag along the light (the
  drawing's prescriptions are unsigned); the centre thickness between the
  vertices; the index and Abbe number from the glass code; the entrance
  pupil from the entrance face's clear aperture, else the diameter, and
  recorded as which.
- **Checked before drawing.** Optiland's sag of each face, at the design's
  points, equals the design's within the face's sag budget (its export's
  sag tolerance, 1 µm by default); the centre thickness and the diameter
  equal the design's within 1e-6 mm.
- **Refused loudly.** A part that is not such a singlet, or a face whose
  sag differs, raises `CadError` (the first naming `build_drawing`) and
  no file is written. Without `optiland.iso10110`, `build_iso10110` raises
  and gives the install line.
- **Recorded.** `part.iso10110.json` holds the check, the entrance pupil,
  the tolerances carried into Optiland's `DrawingSpec` and those it could
  not carry, and the SHA-256 of each file (PDF, PNG, the DXF where `ezdxf`
  is installed).

**Not covered.** Tolerances `DrawingSpec` has no field for (fringes per
cm, scratch/dig), which are listed as not carried. The layout of
Optiland's page. Parts other than singlets, drawn by `C-DRW-10`.

**Checked by.** `test_iso10110.py` in the satellite; the tests that need
Optiland or its `iso10110` are skipped without them, and run in CI's
`iso10110` job (not blocking) at the pinned commit.
