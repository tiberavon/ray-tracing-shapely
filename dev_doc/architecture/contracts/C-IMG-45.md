---
id: C-IMG-45
title: Fifth order per surface with mirrors uses the Seidel sums' sign convention (the index changes sign at each reflection, slopes and heights stay in the fixed axis), so the third-order rows are the signed Seidel rows
parties:
  provides: imaging_measures (lens_buchdahl.py: buchdahl_table with mirrors)
  relies:   Optiland's sequential trace through reflective surfaces, its recorded points and direction cosines in global coordinates (N negative after a reflection), its unsigned indices and its paraxial marginal ray as dy/dz; its object-space telecentric launch for a relay whose entrance pupil is at infinity; C-IMG-38's fit and differencing
binds: imaging_measures (ray_tracing_shapely_optiland/lens_buchdahl.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_buchdahl.py::test_a_lens_and_mirror_reads_with_signed_indices
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_buchdahl.py::test_a_concentric_relay_keeps_only_tangential_fifth_order_astigmatism
tracked_by: null
conflicts_with: null
refines: C-IMG-38
rationale: KD5
since: 0.6
---

# C-IMG-45 — Fifth order per surface with mirrors

**Assumptions.**
- A centred system of lenses and mirrors as an Optiland ``Optic``, with no tilted or decentred surface. A mirror
  keeps the medium it is in (a mirror inside glass is read like one in air).
- Optiland reports each space's index without sign. It records ray points and direction cosines in the lens's fixed
  axes, so N is negative while the light runs back along the axis. Its paraxial slopes are dy/dz in the same axes.
- The convention is the Seidel sums' (and the core's `seidel_table`): the index after a reflection is minus the
  one before.

**Guarantees.**
- **The index is signed** (`buchdahl_table`): its sign changes at each reflecting surface. In every space, n·u
  (u = dy/dz) and the Lagrange invariant then carry through a reflection unchanged.
- **The expansion and the scaling are C-IMG-38's**: −2n[u(y + (z_v − z)M/N) − y_par·M/N], with n signed. M/N is
  dy/dz however the light runs, so the formula is the same in a space that runs backwards.
- **The third-order rows are the signed Seidel rows**: each surface's SA3 … DIST3 is the core's Seidel terms
  for the signed indices, with its signs reversed.
- **μ = −1/(2n′u′)** uses the signed image-space index, so it is positive for a concave mirror forming a real image
  back toward the object.
- **A concentric 1:1 relay** (a made-up three-mirror relay) has no third order and no fifth-order spherical
  aberration, coma, SOBSA, distortion or sagittal astigmatism (C₅ + P₅). Its tangential fifth-order astigmatism
  (5C₅ + P₅) is not zero.

**Not covered.**
- **Tilted, decentred and off-axis-section surfaces**, which are still refused (C-IMG-43 places them and traces
  them, without this expansion).
- **Obscuration.** Rays are traced through every mirror as if it were whole, as a design program's ray fans are.
- **A relay with its entrance pupil at infinity under paraxial aiming.** The paraxial pupil is not defined there.
  The caller sets Optiland's object-space telecentric launch, and the chief ray then leaves the object parallel to
  the axis.

**Why silent.**
- **The wrong sign of n after a reflection gives plausible numbers.** The third-order rows flip sign after the
  mirror, but each one still looks like a Seidel term, and the totals of a symmetric relay can still come out
  zero.
- **An unsigned image-space index changes μ's sign**, and the transverse aberrations change with it. Nothing
  else shows it.

**Checked by.**
- `test_lens_buchdahl.py`:
  - a made-up lens with a concave mirror behind it: each third-order row is the core's Seidel term for the signed
    indices; the rows add up to the totals; μ is positive;
  - a made-up concentric three-mirror relay at 1:1: the third-order sums and the fifth-order spherical aberration,
    coma, SOBSA, distortion and C₅ + P₅ are zero; 5C₅ + P₅ is not;
  - tilted surfaces and an even degree are refused.
- The notebook `49_p7_lithographic_optics` (private) reads a textbook's Dyson and Offner relays surface by surface.
  Their AST3 and PETZ3 rows are the printed S3 and S4 with their signs reversed.
