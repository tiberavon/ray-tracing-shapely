---
id: C-APL-02
title: An SMS optic tends to the aplanat as its receiver shrinks with f held - its law and its surfaces, at second order in the receiver's size
parties:
  provides: nonimaging_design (aplanatic.trace_law, aplanatic.AplanaticOptic, rx_concentrator.RXConcentrator)
  relies:   the reading of an aplanat as the SMS optic's limit (Chaves Fig. 11.6); a Köhler concentrator built on either
binds: nonimaging_design (aplanatic.py, rx_concentrator.py)
port: null
viewpoint: numerical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_aplanatic.py::test_the_sms_rx_tends_to_the_aplanat_as_its_receiver_shrinks
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_aplanatic.py::test_the_sms_rx_tends_to_the_aplanat_as_its_receiver_shrinks
tracked_by: null
conflicts_with: null
refines: C-APL-01
rationale: KD5
since: 0.4
---

# C-APL-02 — the SMS optic's small-receiver limit

**Assumptions.** An SMS RX (`RXConcentrator`) with a receiver of size R
immersed in an index n and an acceptance ±θ, f = n R / (2 sin θ) held as R
shrinks (θ with it); its top on the axis at a fixed height above R, its
mirror's seed a fixed depth down the first ray. Between two symmetric flow
lines the beam's étendue 2 (2ρ) sin θ is the receiver's 2 n R sin α (Chaves
Fig. 11.6): in the limit, ρ = f sin α, the aplanat's law.

**Guarantees.**
- **The law.** On the SMS RX's own surfaces the vertical ray at ρ (the
  flow line's limit as the receiver shrinks) reaches R's neighbourhood at α
  with ρ − f sin α falling four times per halving of R (2.1e-4 f at R = 1,
  θ = 6°, Example 11.1's f), and its line passing R by a miss that falls as
  fast.
- **The surfaces.** The SMS RX's top and mirror approach, as fast, those of
  the aplanatic RX grown from the same two axis points; with the mirror's
  seed 7.5 down the first ray its vertex tends to Example 11.1's (0, −5).

**Why the RX, not the RR lens.** The proposal named an RR SMS lens. The
library's `RRLens` is Example 9.1's construction for a finite emitter, with
that example's seed angles: shrunk about its midpoints it fails to build at
half and a quarter of its size, and builds a different lens at a tenth. The
SMS RX is built for a source at infinity and an acceptance ±θ, the setting
of Fig. 11.6, and Example 11.1 is an RX.
