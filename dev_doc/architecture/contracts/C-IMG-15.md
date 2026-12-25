---
id: C-IMG-15
title: A mirror system's primary aberrations by the structural coefficients, by the sums surface by surface and by Optiland agree; distortion is read where it is right
parties:
  provides: imaging_algebra, imaging_measures (core mirrors.py: trace, aspheric_sums, mirror_seidel_sums, TwoMirror, two_mirror_structural, two_mirror_conics, concentric_two_mirror, schwarzschild, afocal_two_mirror_sums, MirrorSystem, paul, paul_baker, offner, the single-mirror formulas; bridge lens_mirrors.py: mirror_optic, two_mirror_optic, two_mirror_system, paraxial_mirror_surfaces, core_seidel_sums, optiland_seidel_sums, seidel_routes, real_w311)
  relies:   the core's structural coefficients (reflecting_surface, combine) and paraxial sums (C-IMG-12); Optiland's mirrors, conics and even aspheres, its paraxial rays and its Seidel sums (KW-OPTILAND-12)
binds: imaging_algebra, imaging_measures (core optical_elements/imaging/mirrors.py; ray_tracing_shapely_optiland/lens_mirrors.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_mirrors.py::test_two_mirrors_by_the_table_the_core_and_optiland
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_mirrors.py::test_table_16_2_is_the_two_mirrors_own_coefficients_and_the_surface_sums
tracked_by: KW-OPTILAND-12
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-15 — Mirror systems by three routes

**Assumptions.** A coaxial system of mirrors (and lenses), each surface a
sphere, a conic or a sphere with a fourth-order term A₄; the book's sign: a
concave mirror facing the light has a negative radius, the index and the
distance after a reflection are negative. Fourth order (Seidel) only.

**Guarantees.**
- **A mirror is a surface from n to −n.** `trace` gives the paraxial rays
  with the index signed; `mirror_seidel_sums` adds each conic's and A₄'s
  terms (q = Δn(Kc³ + 8A₄)y⁴ and its ȳ/y powers) to the spherical sums.
- **Three routes agree**: the closed forms (Table 16.2 as corrected here,
  Table 16.4, Table A3.7's `combine` of the mirrors' own coefficients), the
  sums surface by surface, and Optiland's sums, S_I to S_IV to 1e-9 of the
  system's scale. Distortion S_V: the core's sum and the real chief ray's
  cubic term (`real_w311`) agree to 1e-4; Optiland's agrees when a plane
  surface stands before the first mirror (`KW-OPTILAND-12`).
- **The book's tables, corrected and named**: Table 16.2's σ_III (+m) and
  σ_V ((1 + mL)²); Table 16.3's Ritchey–Chrétien K₂ ((m − 1)³). The module's
  docstring states each correction and what settled it.
- **The solutions hold**: each conic kind of Table 16.3 has σ_I = 0 (the
  Ritchey–Chrétien σ_II = 0); the concentric pairs σ_I = σ_II = σ_III = 0;
  Schwarzschild's σ_I to σ_IV = 0; Paul S_I to S_III = 0, Paul–Baker S_I to
  S_IV = 0, Offner all five.
- **Refusals.** Lists of the wrong lengths; a stop outside them; an object
  without its aperture (an entrance pupil at infinity, an object-space slope
  at a finite distance); m = 0 or 1 or 1 + mL = 0; an unknown kind; an oblate
  ellipsoid's astigmatism-free pupil; real distortion on a curved image or a
  finite object.

**Not covered.**
- Orders above the fourth: the systems are free of what the book says to
  fourth order; real rays are not promised the same.
- Obscuration, baffles and stray light; off-axis (tilted) mirrors; the 2D
  section and the 3D trace of mirrors (planned separately).
- Afocal systems in Optiland: its sums divide by the image space's marginal
  slope and read NaN; the core's sums hold.

**Why silent.** A table misprint, a sign lost at a reflection, an asphere
term on the wrong face: each gives a plausible number. Optiland's S_V with a
mirror first is 2.8 times the right value and of the other sign, and nothing
raises. Only routes that must agree show it.

**Checked by.**
- `test_imaging_mirrors.py`: Table 16.2 against Table A3.7 and the sums;
  Table 16.3's kinds; the concentric and Schwarzschild solutions; Table
  16.4; Paul, Paul–Baker, Offner; one mirror (16.4–16.7, the Schmidt plate,
  16.11); the refusals.
- `test_lens_mirrors.py`: two kinds by the table, the core and Optiland, and
  the real chief ray's distortion; Optiland's S_V with and without a plane in
  front; a finite object and an asphere read back; the refusals.

The notebook `46_p7_mirror_systems` adds chapter 16's systems one by one,
Optiland's Hubble sample, and the Meinel telescope of Table 16.5.
