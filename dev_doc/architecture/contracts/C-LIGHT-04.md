---
id: C-LIGHT-04
title: A gate becomes a lens specification held backwards: F-number one over twice n sin theta, focal length R over tan beta, half field beta, the gate kept with it
parties:
  provides: analysis_field (analysis.plane_light.Gate); imaging_measures (lens_design.specification_from_gate, starting_points.spec_to_dict, spec_from_dict)
  relies:   every lens tool of the bridge that takes a Specification
binds: analysis_field (plane_light.py); imaging_measures (ray_tracing_shapely_optiland/lens_design.py, starting_points.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_light_lenses.py::test_a_gate_asks_for_its_lens_and_survives_the_json
witness: src-python/ray_tracing_shapely_optiland/tests/test_light_lenses.py::test_a_gate_asks_for_its_lens_and_survives_the_json
tracked_by: null
conflicts_with: null
refines: null
rationale: KC10
since: 0.7
---

# C-LIGHT-04 — A gate as a lens specification

**Assumptions.** A `Gate` (radius R, n sin θ, tilt, n) and a beam
half-angle β in (0, 90)°.

**Guarantees.**
- **Held backwards.** The target at infinity is the lens's object, the gate
  its image: `specification_from_gate` gives focal length R / tan β,
  F-number 1/(2 n sin θ), half field β; an F/2.8 gate of 40 tan 8° asks for
  f = 40 mm.
- **The gate travels.** `Specification.gate` holds it; the specification's
  JSON carries it and gives it back equal; a specification without one keeps
  the JSON it had.
- `Gate.lens_words(β)` also gives the pupil (−1/tilt), whether it is
  telecentric, and the smallest last lens for the beam, 2√U/(π sin β).

**Not covered.** Light that is not even across the gate: the even gate is
the one that holds the quantile.

**Checked by.** `test_light_lenses.py`; demonstrated in stream 52's notebooks.
