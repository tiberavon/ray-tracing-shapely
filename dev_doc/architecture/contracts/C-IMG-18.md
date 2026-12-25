---
id: C-IMG-18
title: A lens operation keeps what it should (scaled, the aberrations in proportion and the distortion in per cent; turned round, the even terms; split or bent, the element's focal length), and the merit function by categories is the merit function
parties:
  provides: imaging_algebra, imaging_measures, imaging_agentic (core sampling.py: TRADITIONAL_FIELDS, CATEGORIES, SPECTRAL_NM, PHOTOPIC, SCOTOPIC, equal_area_fields, ring_fields, area_weights, square_pupil_grid, polar_pupil_grid, pupil_mean, Convergence, sample_until_converged, spectral_weight, spectral_weights, peak_wavelength, MeritTerm, merit, merit_by_category; core operations.py: elements, scale_rows, back_focal_distance, reverse_rows, element_focal_length, split_element, bend_element, petzval_sum; bridge lens_operations.py: optic_rows, rebuilt, scaled, reversed_lens, split_element, bent_element, reaimed, operation_check; bridge lens_design.py: optimise_rms(wavelength_weights), merit_by_categories, OPERAND_CATEGORIES; bridge lens_blocks.py: reverse_lens, split_lens_element, bend_lens_element, reaim_lens, lens_merit, spectral_weights, the lens_adjust template; bridge lens_agentic.py: lens_merit, lens_sampling)
  relies:   the core's stock.paraxial_focal_length; the bridge's imaging_measures (prescription_optic, wave_coefficients, paraxial_summary); Optiland's sequential Optic, its updater (scale_system, image_solve), paraxial rays (EPD, XPD, magnification), Seidel sums and its OptimizationProblem's operands; the block registry and the graph's check_graph
binds: imaging_algebra, imaging_measures, imaging_agentic (core optical_elements/imaging/sampling.py and operations.py; ray_tracing_shapely_optiland/lens_operations.py, lens_design.py, lens_blocks.py, lens_agentic.py)
port: P-LENS
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_operations.py::test_a_lens_turned_round_keeps_its_even_aberrations
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_sampling.py::test_the_merit_function_by_categories_is_the_merit_function
tracked_by: null
conflicts_with: null
refines: C-IMG-02
rationale: KD5
since: 0.6
---

# C-IMG-18 — Using the software: sampling, the merit function by categories, the lens operations

**Assumptions.** A coaxial lens of spheres and planes in air, refracting (no
mirrors, no aspheres), as prescription rows ``(radius, thickness after, medium)``
or an Optiland ``Optic``. Indices are taken at the primary wavelength. The eye's
curves are the CIE photopic (1924) and scotopic (1951) luminous efficiencies,
tabulated from 400 to 690 nm in steps of 10 nm and read between by straight lines.

**Guarantees.**
- **Equal areas**: `equal_area_fields(n)` puts n points from the axis to the edge
  with the same area of the field between neighbours (n = 3: 0, √2/2, 1);
  `area_weights` gives each point the area it stands for, adding up to 1.
- **Enough samples is a stated test**: `sample_until_converged` stops at the first
  step that changes the answer by no more than the tolerance and names the
  sampling before it; it never claims a sampling settled that it did not try.
- **The merit function is one sum**: `merit` is eq. 11.1; `merit_by_category` is
  eq. 11.2, and with each category weighed by √(Σ W²) of its terms it gives eq.
  11.1's number. `merit_by_categories` reads `optimise_rms`'s own operands (the
  same fields, wavelengths and weights, soft edges): image quality, packaging,
  distortion, first order.
- **Wavelength weights reach the optimiser**: a spot's weight in `optimise_rms` is
  its field's weight times its wavelength's; a zero weight drops the operand.
- **Scaled**: every length times k; the wave coefficients times k, the F-number,
  the field and the distortion in per cent unchanged.
- **Turned round**: the surfaces in the other order, each radius's sign changed,
  the media and spaces with them; turned twice, the same prescription. The Petzval
  sum is the same. At a finite distance, with the exit pupil as the new entrance
  pupil and the image heights as the object heights, the focal length, W₀₄₀, W₂₂₂
  and W₂₂₀ are the same and W₁₃₁ and W₃₁₁ change sign (the field is measured from
  the other side). At infinity the turned lens keeps the pupil and field angles,
  its image at its paraxial focus.
- **Split and bent**: a singlet split in two of its glass, shape and thickness, or
  bent to a shape factor, keeps its thick focal length (to 1e-9); the image is
  refocused paraxially when asked; the rest keeps its spaces.
- **Re-aimed**: the field points scaled to the new half field, the pupil set to
  f′/N, the vignetting cleared, then re-optimised for the RMS spot when asked.
- **Blocks and tools**: every block works on a copy and refuses with
  ``BlockTypeError``; every block and input is explained; the tools only read and
  answer ``{"status": ...}`` (``C-AGENT-01``, ``C-IMG-06``).
- **Refusals.** Field points not increasing within 0..1; fewer than two samplings;
  a wavelength outside 400–690 nm or an unknown curve; no merit term of non-zero
  weight or a category without its weight; a scale not positive; a cemented group
  split or bent; a share outside (0, 1); a field outside (0°, 90°) or an F-number
  not positive; a re-aim at a finite distance; one weight per wavelength missing.

**Not covered.**
- The other sixteen modifications of §11.6 (stop shift, vignetting, aspheres,
  glass changes, ...): they are design decisions, not arithmetic.
- That a re-aimed lens keeps its image quality: the optimiser's answer is shown,
  not promised (the notebook `46_p10_using_the_software` reports it against §11.5).
- Element thicknesses in the re-optimisation (radii, air spaces and the image
  distance vary; glass thicknesses do not).

**Why silent.** A radius left with its old sign when a lens is turned round, a
stop left on the wrong surface after a split, or a wavelength weight applied to
the wrong spot all give a lens that traces and a merit that falls; only the
invariants show them.

**Checked by.**
- `test_imaging_sampling.py`: the equal-area points and areas; the pupil grids'
  weights and the polar grid's exact mean of ρ²; the eye's curves at Table 11.1's
  points and their peaks; eq. 11.2 against eq. 11.1; sampling that settles and
  one that does not; a prescription turned twice, its Petzval sum, the focus at
  infinity; scaling, splitting and bending, each with what it keeps.
- `test_lens_operations.py`: a scaled lens's ratios; a lens at finite conjugates
  turned round (the even terms equal, the odd ones opposite) and twice at
  infinity; a split and a bent singlet's focal length; re-aiming's pupil and
  fields; the merit by categories against eq. 11.1 on Optiland's own operands;
  the blocks, the `lens_adjust` template under `check_graph`, the two tools.
