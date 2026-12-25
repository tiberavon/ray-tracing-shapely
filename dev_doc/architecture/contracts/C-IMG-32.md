---
id: C-IMG-32
title: A thin cemented achromat has one coma-free shape, and the crown indices that also free it of spherical aberration are found, not guessed
parties:
  provides: imaging_algebra (core optical_elements/imaging/thin_doublet.py: cemented_partner, cemented_doublet, CementedDoublet, zero_spherical_crown_indices)
  relies:   thin_doublet (thin_doublet, element_conjugates, aplanatic_doublets, doublet_curvatures), structural (thin_lens_constants, thin_lens_curvatures), chromatic.achromat_powers (core)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/thin_doublet.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_chromatic.py::test_at_the_crown_index_found_the_cemented_doublet_is_aplanatic
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_chromatic.py::test_the_cemented_doublet_is_coma_free_and_cemented
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.6
---

# C-IMG-32 — The coma-free cemented doublet

**Assumptions.**
- Two thin lenses in contact, with the stop at the doublet. Their powers are
  the achromat's (`chromatic.achromat_powers`). The structural coefficients
  follow the core's thin-lens tables (`structural.thin_lens`).
- Cemented means the first element's back curvature equals the second's
  front curvature.

**Guarantees.**
- **The partner** (`cemented_partner`): X₂ = g(X₁ − 1) − 1, where
  g = ρ₁(n₂ − 1)/(ρ₂(n₁ − 1)). The two inner curvatures from
  `doublet_curvatures` are equal for any X₁. As the pair bends, σ_I is
  quadratic in X₁ and σ_II linear. σ_III, σ_IV and σ_L do not change, and
  σ_V and σ_T stay zero.
- **The coma-free cemented doublet** (`cemented_doublet`): the one shape
  with σ_II = 0 and the inner curvatures equal. Both conditions are linear
  in X₁, so the shape is unique. It holds for either glass order, and its
  power is the doublet's. The spherical aberration it leaves is
  `structural().sigma_I`.
- **The aplanatic crown indices** (`zero_spherical_crown_indices`): for a
  flint (n₂, V₂) and a crown V₁, the crown indices in the bracket at which
  the coma-free cemented doublet also has σ_I = 0.
  - They are found by a scan for changes of sign, each refined by bisection.
  - There, the cemented doublet is one of `aplanatic_doublets`' split
    solutions.
  - On either side of a root, σ_I has opposite signs.
  - The list is empty when there is no root.
- **Refusals**:
  - Glasses for which the two conditions are parallel.
  - A bracket that does not lie above 1 or does not increase.
  - Equal V numbers (from `achromat_powers`).

**Not covered.**
- Thickness. Real cemented doublets are thick, and an optimiser then
  balances the real rays. The thin shape is their form and their start,
  within a few 10⁻⁴ per mm in curvature for doublets of about f/5.
- The secondary spectrum and the field. A thin doublet at the stop cannot
  change σ_III or σ_IV.

**Why silent.** A shape of the wrong partner (Y₂ from the misprinted
conjugate, or a curvature taken from the wrong face) still gives a
plausible doublet with small coma. A crown index from the wrong root, or
from a σ_I of the other sign convention, puts a glass on the wrong side of
the locus. Only the cemented, coma-free and aplanatic conditions checked
together catch these.

**Checked by.**
- `test_imaging_chromatic.py` (made-up glasses BK7 and F2):
  - coma-free and cemented, in both glass orders, at the doublet's power;
  - the bending's σ_I has no cubic term;
  - at the crown index found, σ_I = 0, and the doublet is a split
    solution;
  - opposite signs on either side;
  - an empty bracket, and the refusal.
- The notebook `48_p4_achromatic_doublets` puts the thin shapes beside a
  textbook's listings and their real rays (private).
