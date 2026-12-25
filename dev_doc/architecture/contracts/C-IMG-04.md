---
id: C-IMG-04
title: A glass is named with its catalogue and resolved strictly: a bare name, or one its catalogue does not hold, is refused
parties:
  provides: imaging_measures (ray_tracing_shapely_optiland.imaging.prescription_optic, glass_numbers, glass_index); optiland_scene_bridge (catalogue.catalogue_material)
  relies:   Optiland's glass catalogues (a bare name resolves in whichever catalogue is found first: KW-OPTILAND-11)
binds: imaging_measures (ray_tracing_shapely_optiland/imaging.py)
port: P-LENS-PRESCRIPTION
viewpoint: physical
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_imaging_prescription.py::test_refusals; src-python/ray_tracing_shapely_optiland/tests/test_catalogue.py::test_refusals_name_the_reason
witness: src-python/ray_tracing_shapely_optiland/tests/test_imaging_constructions.py::test_glass_numbers_by_their_definitions
tracked_by: null
conflicts_with: null
refines: null
rationale: KD3
since: 0.6
---

# C-IMG-04 — Glass by name and catalogue

**Assumptions.** Optiland resolves a bare glass name in whichever catalogue
it finds first, and a name close to one it holds may resolve to that one
(`KW-OPTILAND-11`). The same name can be a different glass in two
catalogues, or an old and a new version of one.

**Guarantees.**
- A catalogue glass is `(name, catalogue)`. A bare name is refused, with the
  form to use.
- A name the catalogue does not hold exactly is refused, naming the nearest
  it does hold. It is never resolved to that one quietly.
- A glass no catalogue still holds is given by its n_d and ν_d
  (`abbe_glass`) and says so.

**Not covered.** Which version of a glass the book used (a check that
misses by a few tenths of a percent is read against the glass first).

**Checked by.** `test_imaging_prescription.py`, `test_catalogue.py`.
