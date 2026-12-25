---
id: C-IMG-22
title: A lens's aberrations by order are fitted to real rays, the third order being the Seidel sums, each higher coefficient reported with its residual and spread; the stop-shift equations move the sums; the astigmatic foci are found by real rays
parties:
  provides: imaging_measures (bridge lens_orders.py: order_coefficients, OrderFit, TERMS, THIRD, FIFTH, SEVENTH, third_order_sums, natural_stop, stop_shifted, astigmatic_foci; imaging.prescription_optic's image surface)
  relies:   Optiland's real trace (trace_generic with paraxial aiming), its paraxial marginal and chief rays, its third-order and first-order chromatic sums (TSC, TCC, TAC, TPC, DC, TAchC, TchC)
binds: imaging_measures (ray_tracing_shapely_optiland/lens_orders.py; ray_tracing_shapely_optiland/imaging.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_orders.py::test_the_fitted_third_order_is_optilands_and_settled
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_orders.py::test_the_stop_shift_equations_give_the_lens_with_its_stop_moved
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-22 — Aberrations by order

**Assumptions.** A rotationally symmetric lens as an Optiland `Optic`, focal (not
afocal), with a field off the axis given as angles or object heights. The rays are
aimed at the paraxial entrance pupil.

**Guarantees.**
- **The fit**: `order_coefficients` puts the image at the paraxial focus and fits
  the meridional (ε_y over pupil y) and sagittal (ε_x over pupil x) transverse
  aberration of real rays by polynomials in the pupil coordinate ρ and the paraxial
  field H. Each fan keeps only the terms its symmetry allows, up to an odd degree
  of at least 7. The fit covers an inner part of the pupil and field (`scale`) and
  is scaled back, so its coefficients are Taylor coefficients.
- **What it reports**: SA3, TCO, TAS, SAG, DIS (third), SA5, TCO5, OTSA, ECOM,
  TAS5, DIS5, SAG5, OSSA (fifth) and SA7, transverse at full pupil and field. With
  them come every fitted coefficient, the fans' RMS residuals, the paraxial image
  height, and each named coefficient's spread against a second fit at
  `check_scale`.
- **The third order is the Seidel sums**: the fitted SA3 … DIS are Optiland's
  sums under the same names (TAS = 3 TAC + TPC, SAG = TAC + TPC) to 1e-6 of the
  lens's units. No coefficient depends on where the image plane was.
- **The stop-shift equations**: `stop_shifted(sums, Q)` gives the third-order sums
  and lateral colour of the lens with its stop moved, Q being ȳ/y of the new chief
  ray in the old stop. It matches Optiland's sums on the lens with the stop
  actually moved to rounding. `natural_stop` is Q = −S_II/S_I, which leaves no
  coma.
- **The astigmatic foci**: `astigmatic_foci` finds the tangential and sagittal
  foci of a field where pairs of real rays next to the chief ray cross. It reads
  them as they leave the last surface before the image, and gives each focus's
  axial distance from the image surface.
- **An image in glass**: `prescription_optic` gives the image surface the last
  space's medium. Nothing is refracted at the image, and Optiland's field curves
  read the same foci.
- **Refusals.** A scale outside (0, 1]; an even degree or one below 7; an afocal
  lens; no field off the axis; a field type other than angles and object heights;
  rays failing inside the fitted part; `natural_stop` with no spherical
  aberration; an offset outside (0, 1) for the foci.

**Not covered.**
- The Petzval parts of the fifth order are a split by convention, not a fit.
  (CODE V's printed sums satisfy PTZ5 = (5 SAG5 − TAS5)/4, as PTZ = (3 SAG − TAS)/2.)
- Wavefront (W) coefficients and Zernike fits of a lens's wavefront.
- Systems that are not rotationally symmetric.

**Why silent.** A fit over the whole pupil gives coefficients that look plausible
but carry the higher orders folded into the lower ones. An image surface with air
behind it refracts the rays and moves every focus read there.

**Checked by.**
- `test_lens_orders.py`, on a made-up meniscus and a glass block:
  - the fitted third order equals Optiland's sums, with a small residual and
    spread;
  - moving the image plane changes no coefficient;
  - the stop-shift equations equal the lens with its stop moved, and the natural
    stop has no coma;
  - the refusals;
  - the block's foci are one at the centre of curvature and three to one at the
    surface, and Optiland's field curves agree on the image inside the glass.
- The notebook `47_p3_aberrations_by_order` does the same on a textbook's single
  surface, singlet and double Gauss, and its sixteen printed third-, fifth- and
  seventh-order sums (private).
