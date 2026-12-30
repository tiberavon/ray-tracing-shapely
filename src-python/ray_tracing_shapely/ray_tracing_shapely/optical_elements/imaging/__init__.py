"""
Python-specific module: imaging package
Copyright 2026 ray-tracing-shapely authors and contributors

Licensed under the Apache License, Version 2.0 (the "License");
you may not use this file except in compliance with the License.
You may obtain a copy of the License at

    http://www.apache.org/licenses/LICENSE-2.0

Unless required by applicable law or agreed to in writing, software
distributed under the License is distributed on an "AS IS" BASIS,
WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
See the License for the specific language governing permissions and
limitations under the License.

===============================================================================
The design layer of imaging lenses (Sasián, *Introduction to Lens Design*)
===============================================================================
A primary-aberration solution is found from first-order optics and the
structural aberration coefficients, then optimised with real rays (in
Optiland, through the bridge). This package is the first half: algebra on a
few numbers per glass, with no ray tracer.

- `structural`: the structural coefficients σ, the thin lens in its shape and
  conjugate factors, the Seidel sums and wave coefficients from them, stop
  shifting, a mirror, and a system of thin components.
- `field_curves`: the Petzval, sagittal, medial and tangential curves, and the
  criterion for flattening the field artificially.
- `chromatic`: colour and temperature as constructions: the achromat, its
  Petzval radius, secondary spectrum, the apochromat from two doublets, the
  opto-thermal coefficient and the athermal achromat.
- `thin_doublet`: the thin achromatic doublet's coefficients (Table 8.1) and
  its aplanatic shapes; the coma-free cemented doublet and the crown indices
  that make it aplanatic.
- `two_group`: the first order of two thin groups (telephoto, reverse
  telephoto, two positive groups) and their rays, for `combine`; Kidger's
  Petzval rule of thumb and the second group's coma that cancels the
  astigmatism.
- `evaluation`: how good an image is: the Airy pattern, the Strehl ratio from
  the wave coefficients, the MTF of a perfect lens, resolving power and depth
  of focus, the sine condition.
- `least_squares`: damped least squares as a lens design program takes its
  step: the merit function, finite-difference derivatives, damping searched,
  exact constraints, bounds; Shannon's practical limits on an element;
  Kidger's multiplicative damping, damping search and glass boundary.
- `image_quality`: image quality as rules: focus and shift per wave, peak to
  RMS, three Strehl forms, the empirical MTF, the MTF of an obscured, apodised
  or aberrated pupil, bar targets, pixels, an energy specification.
- `stress`: how a lens's power is spread (W) and how symmetric it is about
  its stop (S), from its paraxial rays; R from real rays' n sin I; the thick
  Petzval radius; the thin Cooke triplet's four equations.
- `operating_point`: where a finished lens is used: its depth of focus at a
  contrast, the F-number from which it stays diffraction limited, its aperture
  of best contrast, a finite-conjugate lens's track and principal points.
- `radiometry`: image irradiance E = πtLu′², the T-number, cos⁴, the uncoated
  transmission, the relative illumination from a measured power and the
  image's area per solid angle; a black body's photon emittance and signal per
  kelvin, at a wavelength and over a band.
- `triplet`: the thin triplet's starting point from its marginal ray heights
  (Shannon's eq. 73): from the spaces, from the heights as a linear set, and
  the heights moved until the lateral colour is met; then Kidger's shapes
  (S_II, S_III, S_V zero) and the space ratio walked for a wanted S_I.
- `eccentricity`: the chief ray from the marginal ray by the eccentricity E,
  the stop shift to a surface, the pupil's sums by Wynne's relations, and the
  sums after a conjugate shift (Wynne's polynomial, and the moved rays).
- `lens_forms`: the Seidel sums as transverse aberrations (and as angles for an
  image at infinity, with the vergence in diopters), the thick lens's
  principal points, aplanatic conjugates, the axicon's conic, Kidger's thin-lens
  B and C as X and Y.
- `ray_measures`: the wavefront from a ray fan, the geometric MTF by summation
  over equal-area rings, Conrady's D − D chromatic wavefront,
  Kidger's relative partial dispersion and a thin achromat's secondary spectrum.
- `seidel_tables`: a listing's paraxial table and Seidel sums surface by
  surface, the chief ray through the paraxial stop or aimed at the real one;
  a real meridional trace through conics, aspheres and mirrors.
- `pupils`: pupil aberrations from the exchanged rays and from the image
  coefficients (Table A2.1), the pupil's colour, eq. 13.6.
- `ghosts`: two-bounce ghost images to first order (Table 14.1), the thin
  lens's ghost slope, the shares of light in ghosts, the narcissus product.
- `zoom`: zoom lenses to first order (eq. 18.2, thick groups placed for a
  focal length, cam curves, the Donders afocal) and object shifting (Table
  A1.5, eq. 18.6); a zoom listing with its positions, eq. 9.2's conjugate
  and the symmetric variator.
- `matrices`: a layout as a chain of 2 x 2 matrices on (y, n u), one per
  gap and power; their product read (object and image, afocal, the focal
  planes); the pupils from the chief ray; the stop seen through one side as
  a layout of its own (`pupil_layout`). The sheet that draws them is
  `analysis.matrix_sheet`.
- `cardinal`: the six cardinal points (F F', P P', N N') of a centred lens,
  each from its first surface, with any medium on each side; from surfaces,
  a matrix, a `Layout` or a `LensPrescription`. Drawn by
  `analysis.cardinal_drawing`.
- `decentred`: a decentred listing's surfaces placed in SIGMA's convention
  (decentres, then α, β, γ; new-axis surfaces), its frames as turns about
  fixed axes, and two rays' closest approach.
- `mirrors`: mirror systems to fourth order: one mirror (Table 16.1, eqs.
  16.1-16.8), two-mirror telescopes and their conics (Tables 16.2, 16.3,
  corrected), the concentric and Schwarzschild pairs, afocal pairs (Table
  16.4), the Paul, Paul-Baker and Offner systems; sums surface by surface
  with conics and A4.
- `miniature`: miniature (phone) lenses: the sensor's specification (Tables
  17.1, 17.2), plastics (Table 17.4) and their thermal defocus (eq. 7.17),
  the moulding guidelines on an element's thickness, the tolerance grades.
- `stock`: designing with off-the-shelf lenses (chapter 15): a stock-lens
  list (JSON, checked), a part's focal length and shape, the split into
  plano pieces, the nearest part and its orientation, the substitution order.
- `sampling`: what a lens program samples and how it adds up (chapter 11):
  field points (traditional, equal-area), pupil grids, sampling until the
  answer settles, the eye's spectral weights (CIE photopic and scotopic), the
  merit function (eq. 11.1) and by categories (eq. 11.2).
- `operations`: the mechanical lens operations of §11.6 on prescription rows:
  scale, reverse, split a singlet, bend a singlet.
- `tolerancing`: a tolerance analysis's arithmetic: RSS sums and error
  budgets, Newton rings and radius errors, a Monte Carlo's trials and yield,
  the √N rule, eq. 6.1's sag error and the neutral point (Shannon); a
  glass's centring axis, the wavefront a figure error makes at a surface or a
  mirror, and the nearest test plate (Kidger).
- `layout`: a lens to first order: the y-nu trace of thin lenses or surfaces,
  the marginal and chief rays, the invariant, clear diameters, solves.
- `section`: a sequential prescription laid out in the 2D scene, one
  `SingletLens` per glass, and one meridional ray traced through it.
- `prescription`: the lens record, `LensPrescription` (``P-LENS-PRESCRIPTION``):
  its surfaces and system data, a JSON form, and adapters from a book's rows,
  a zoom listing, a mirror system and a decentred listing.

Sign: the book's. A positive thin lens has positive spherical aberration.
===============================================================================
"""
from .gaussian_beam import (Beam, abcd_matrix, aperture_transmission, beam_from_q, beam_radius, divergence,
                            q_parameter, rayleigh_range, transform_q, wavefront_radius)
from .chromatic import (achromat_powers, achromatic_athermal_powers, apochromat_rescale, athermal_focal_ratio,
                        chromatic_focal_shift, doublet_opto_thermal, doublet_petzval_radius,
                        opto_thermal_coefficient, partial_dispersion, secondary_spectrum, band_abbe,
                        axial_colour_blur, indices_from_partial, normal_line, apochromat_triplet_powers,
                        separated_colour_quadratic)
from .evaluation import (DIFFRACTION_LIMITED_STREHL, MARECHAL_RMS, aberration_for_rms, aberration_for_strehl,
                         airy_encircled_energy, airy_intensity, airy_radius_um, airy_zero, cutoff_frequency,
                         depth_of_focus, diffraction_mtf, numerical_aperture, nyquist_frequency, resolving_power,
                         rms_for_strehl, sine_condition_offence, strehl_from_rms, wavefront_rms)
from .least_squares import (DAMPINGS, FORMS, Iteration, LeastSquaresResult, Trial, damped_least_squares, damped_step,
                            glass_boundary, halving_search, jacobian, steepest_radius, thickness_range, weighted_merit)
from .image_quality import (ATF_SCALE, EMPIRICAL_STREHL_SCALE, PEAK_TO_RMS, aberration_transfer,
                            airy_radius_for_energy, approximate_mtf, bar_target_image, bar_target_spectrum,
                            defocus_strehl, defocus_waves, diffraction_transfer, focus_per_wave_mm,
                            gaussian_amplitude, geometric_defocus_mtf, largest_f_number_for_energy,
                            lateral_shift_per_wave_mm, obscured_transfer, peak_to_rms, pixel_mtf, primary_wavefront,
                            pupil_mtf, pupil_otf, pupil_strehl, rms_for_mtf, square_wave_response, strehl_empirical,
                            strehl_marechal)
from .field_curves import (FLATTENING_RATIO, field_curvatures, flattening_astigmatism, mean_square_spot,
                           petzval_radius, wavefront_variance)
from .structural import (Component, SeidelSums, Structural, aplanatic_thin_lens, combine, conjugate_factor,
                         conjugate_factor_from_slopes,
                         min_spherical_shape, pupil_from_stop_shift, reflecting_surface, shape_factor,
                         stop_shift_for_zero_coma, stop_shift_from_pupil, stop_shift_parameter, thin_lens,
                         thin_lens_constants, thin_lens_curvatures, thin_lens_power, wavelength_mm, zero_coma_shape,
                         WAVELENGTH_RANGE_UM)
from .stress import (ParaxialSurface, chief_invariant, petzval_radius_thick, power_distribution, ray_stress,
                     stop_symmetry, thin_petzval, thin_triplet, weighted_power)
from .pupils import (PUPIL_TERMS, exchanged, lagrange_invariant, pupil_chromatic, pupil_coefficients, pupil_coefficients_mm,
                     pupil_from_image, pupil_seidel_sums, relative_illumination, seidel_sums, seidel_terms,
                     ubar_prime)
from .seidel_tables import SeidelTable, aimed_chief_start, paraxial_surfaces, real_meridional, seidel_table, seidel_table_of
from .eccentricity import (chief_from_eccentricity, conjugate_shift_for_object, conjugate_shifted, eccentricity,
                           shift_marginal, stop_shift_to, wynne_pupil_sums)
from .lens_forms import (angular_aberrations, aplanatic_conjugates, axicon_conic, shape_conjugate_from_kidger,
                         shape_conjugate_to_kidger, thick_lens, transverse_aberrations, vergence_diopters)
from .ray_measures import (conrady_delta_w, equal_area_rings, geometric_mtf,
                           relative_partial_dispersion, secondary_spectrum_power, wavefront_from_fan)
from .ghosts import (FirstOrderGhost, GhostLens, first_order_ghosts, fresnel_reflectance, ghost_count, ghost_ray,
                     ghost_share, narcissus_products, thin_lens_ghost_slope, two_bounce_share)
from .decentred import (DecentredSurface, SurfaceFrame, closest_approach, fixed_axis_angles, sigma_rotation,
                        surface_frames)
from .zoom import (Group, ListingPosition, ZoomListing, ZoomPosition, astigmatism_shift_free, cam, combined_power,
                   conjugate_length, conjugate_travel, conjugates, donders, object_shift, symmetric_variator,
                   two_group_position)
from .matrices import (MatrixError, MatrixReading, MatrixStep, Pupils, layout_pupils, layout_steps, pupil_layout,
                       read_matrix, system_matrix, trace_steps)
from .cardinal import (POINT_NAMES, CardinalError, CardinalPoints, cardinal_points, cardinal_points_of_matrix,
                       layout_cardinal_points, prescription_cardinal_points)
from .mirrors import (TWO_MIRROR_KINDS, MirrorSystem, TwoMirror, afocal_two_mirror_sums, asphere_coma,
                      asphere_spherical, aspheric_sums, astigmatism_free_pupils, concentric_two_mirror, mirror_power,
                      mirror_seidel_sums, offner, paraboloid_coma, paul, paul_baker, schmidt_a4, schwarzschild,
                      sphere_spherical, two_mirror_conics, two_mirror_structural)
from .miniature import (FAMILY_SOURCE, LENS_RULES_BY_SHAPE, ONE_THIRD_INCH, TABLE_17_1, TABLE_17_2, TABLE_17_4,
                        MtfTarget, Plastic, SensorFormat, ThicknessProfile, TypicalSpecification, conic_sag,
                        focus_shift_from_w020, half_field_deg, image_circle, implied_expansion, moulding_findings,
                        moulding_material, mtf_targets, pixel_for_nyquist, plastic, telephoto_ratio, thermal_w020,
                        thickness_profile, tolerance_grade, typical_rows)
from .prescription import (APERTURE_KINDS, LensPrescription, Medium, PrescriptionError, PrescriptionPosition,
                           PrescriptionSurface)
from .stock import (Match, StockGlass, StockLens, StockList, StockListError, equi_radius, load_stock_list,
                    nearest_parts, nearly_equi, orientation, paraxial_focal_length, part_focal_length, split_plano,
                    stock_list_dict, substitution_order)
from .sampling import (CATEGORIES, PHOTOPIC, SCOTOPIC, SPECTRAL_NM, TRADITIONAL_FIELDS, Convergence, MeritTerm,
                       area_weights, equal_area_fields, merit, merit_by_category, peak_wavelength, polar_pupil_grid,
                       pupil_mean, ring_fields, sample_until_converged, spectral_weight, spectral_weights,
                       square_pupil_grid)
from .operations import (back_focal_distance, bend_element, element_focal_length, elements, petzval_sum, reverse_rows,
                         scale_rows, split_element)
from .tolerancing import (TEST_WAVELENGTH_UM, CentringAxis, TestPlate, budget_remainder, budget_total,
                          centring_axis, combined, criterion_statistics, error_budget, focal_shift_from_index,
                          nearest_test_plate, neutral_point, per_item, radius_to_rings, rescale_tolerance,
                          rings_to_radius, rss, sag_error, share_within, trials_for, wavefront_per_sag)
from .section import FLAT_SAG_MM, LensSection, SectionRay
from .layout import (Layout, LayoutRay, Solved, angle_solve, clear_diameters, image_distance_solve, layout_chief,
                     layout_invariant, layout_marginal, layout_power, magnification, nodal_field_angle_deg,
                     solve_layout, trace_layout, working_f_number)
from .two_group import (TwoGroup, astigmatism_free_coma, equal_groups, petzval_rule_of_thumb, reverse_telephoto,
                        separation_for_focal_length, telephoto)
from .operating_point import (best_aperture, conjugate_track, depth_at_contrast, diffraction_limited_from,
                              principal_separation)
from .radiometry import (area_jacobian, band_photons, cos4, illumination_from_power, image_irradiance,
                         photon_emittance, photon_signal, t_number, uncoated_transmission)
from .triplet import (solve_triplet, triplet_bendings, triplet_for_spherical, triplet_from_heights,
                      triplet_from_spacings, triplet_lens_sums, triplet_spherical_scan)
from .thin_doublet import (AplanaticDoublet, CementedDoublet, aplanatic_doublets, cemented_doublet,
                           cemented_partner, doublet_curvatures, element_conjugates, thin_doublet,
                           zero_spherical_crown_indices)

__all__ = ["DAMPINGS", "FORMS", "Iteration", "LeastSquaresResult", "Trial", "damped_least_squares", "damped_step",
           "glass_boundary", "halving_search", "jacobian", "steepest_radius", "thickness_range", "weighted_merit",
           "ATF_SCALE", "EMPIRICAL_STREHL_SCALE", "PEAK_TO_RMS", "aberration_transfer", "airy_radius_for_energy", "approximate_mtf", "bar_target_image", "bar_target_spectrum", "defocus_strehl", "defocus_waves", "diffraction_transfer", "focus_per_wave_mm", "gaussian_amplitude", "geometric_defocus_mtf", "largest_f_number_for_energy", "lateral_shift_per_wave_mm", "obscured_transfer", "peak_to_rms", "pixel_mtf", "primary_wavefront", "pupil_mtf", "pupil_otf", "pupil_strehl", "rms_for_mtf", "square_wave_response", "strehl_empirical", "strehl_marechal",
           "Layout", "LayoutRay", "Solved", "angle_solve", "clear_diameters", "image_distance_solve",
           "layout_chief", "layout_invariant", "layout_marginal", "layout_power", "magnification",
           "nodal_field_angle_deg", "solve_layout", "trace_layout", "working_f_number", "DIFFRACTION_LIMITED_STREHL", "MARECHAL_RMS", "ParaxialSurface", "chief_invariant",
           "petzval_radius_thick", "power_distribution", "ray_stress", "stop_symmetry", "thin_petzval",
           "thin_triplet", "weighted_power", "solve_triplet", "triplet_from_heights", "triplet_from_spacings", "triplet_bendings", "triplet_for_spherical", "triplet_lens_sums", "triplet_spherical_scan", "best_aperture", "conjugate_track", "depth_at_contrast", "diffraction_limited_from", "principal_separation", "area_jacobian", "cos4", "illumination_from_power", "image_irradiance", "t_number", "uncoated_transmission", "band_photons", "photon_emittance", "photon_signal", "band_abbe", "axial_colour_blur", "indices_from_partial", "normal_line", "apochromat_triplet_powers", "separated_colour_quadratic", "Beam", "abcd_matrix", "aperture_transmission", "beam_from_q", "beam_radius", "divergence", "q_parameter", "rayleigh_range", "transform_q", "wavefront_radius", "FirstOrderGhost", "GhostLens", "first_order_ghosts",
           "fresnel_reflectance", "ghost_count", "ghost_ray", "ghost_share", "narcissus_products",
           "thin_lens_ghost_slope", "two_bounce_share", "Group", "ZoomPosition", "astigmatism_shift_free", "cam",
           "combined_power", "donders", "object_shift", "two_group_position", "ListingPosition", "ZoomListing", "DecentredSurface", "SurfaceFrame", "closest_approach", "fixed_axis_angles", "sigma_rotation", "surface_frames", "conjugate_length", "conjugate_travel", "conjugates", "symmetric_variator", "MirrorSystem", "TWO_MIRROR_KINDS", "TwoMirror", "afocal_two_mirror_sums", "asphere_coma", "asphere_spherical", "aspheric_sums", "astigmatism_free_pupils", "concentric_two_mirror", "mirror_power", "mirror_seidel_sums", "offner", "paraboloid_coma", "paul", "paul_baker", "schmidt_a4", "schwarzschild", "sphere_spherical", "two_mirror_conics", "two_mirror_structural",
           "PUPIL_TERMS", "exchanged",
           "lagrange_invariant",
           "pupil_chromatic", "pupil_coefficients", "pupil_coefficients_mm", "pupil_from_image", "pupil_seidel_sums", "relative_illumination",
           "seidel_sums", "seidel_terms", "ubar_prime", "SeidelTable", "aimed_chief_start", "paraxial_surfaces",
           "real_meridional", "seidel_table", "seidel_table_of", "chief_from_eccentricity", "conjugate_shift_for_object", "conjugate_shifted",
           "eccentricity", "shift_marginal", "stop_shift_to", "wynne_pupil_sums", "aplanatic_conjugates",
           "axicon_conic", "shape_conjugate_from_kidger", "shape_conjugate_to_kidger", "thick_lens",
           "transverse_aberrations", "angular_aberrations", "vergence_diopters", "conrady_delta_w", "equal_area_rings", "geometric_mtf",
           "relative_partial_dispersion", "secondary_spectrum_power", "wavefront_from_fan", "TEST_WAVELENGTH_UM", "budget_remainder", "budget_total",
           "combined", "criterion_statistics", "error_budget", "focal_shift_from_index", "neutral_point", "CentringAxis", "TestPlate", "centring_axis", "nearest_test_plate", "wavefront_per_sag", "per_item",
           "radius_to_rings", "rescale_tolerance", "rings_to_radius", "rss", "sag_error",
           "share_within", "trials_for", "aberration_for_rms", "aberration_for_strehl",
           "airy_encircled_energy", "airy_intensity", "airy_radius_um", "airy_zero", "cutoff_frequency",
           "depth_of_focus", "diffraction_mtf", "numerical_aperture", "nyquist_frequency", "resolving_power",
           "rms_for_strehl", "sine_condition_offence", "strehl_from_rms", "wavefront_rms",
           "AplanaticDoublet", "Component", "FLAT_SAG_MM", "LensSection", "SectionRay", "TwoGroup", "FLATTENING_RATIO", "SeidelSums", "Structural", "WAVELENGTH_RANGE_UM", "wavelength_mm", "achromat_powers", "equal_groups",
           "achromatic_athermal_powers", "aplanatic_doublets", "CementedDoublet", "cemented_doublet", "cemented_partner", "zero_spherical_crown_indices", "aplanatic_thin_lens", "apochromat_rescale",
           "athermal_focal_ratio", "chromatic_focal_shift", "combine", "conjugate_factor",
           "conjugate_factor_from_slopes", "doublet_curvatures", "doublet_opto_thermal", "doublet_petzval_radius",
           "element_conjugates", "field_curvatures", "flattening_astigmatism", "mean_square_spot",
           "min_spherical_shape", "opto_thermal_coefficient", "partial_dispersion", "petzval_radius",
           "pupil_from_stop_shift", "reflecting_surface", "reverse_telephoto", "secondary_spectrum",
           "separation_for_focal_length", "shape_factor",
           "stop_shift_for_zero_coma", "stop_shift_from_pupil", "stop_shift_parameter", "telephoto", "petzval_rule_of_thumb", "astigmatism_free_coma", "thin_doublet", "thin_lens",
           "thin_lens_constants", "thin_lens_curvatures", "thin_lens_power", "wavefront_variance",
           "zero_coma_shape",
           "FAMILY_SOURCE", "LENS_RULES_BY_SHAPE", "ONE_THIRD_INCH", "TABLE_17_1", "TABLE_17_2", "TABLE_17_4",
           "MtfTarget", "Plastic", "SensorFormat", "ThicknessProfile", "TypicalSpecification", "conic_sag",
           "focus_shift_from_w020", "half_field_deg", "image_circle", "implied_expansion", "moulding_findings",
           "moulding_material", "mtf_targets", "pixel_for_nyquist", "plastic", "telephoto_ratio", "thermal_w020",
           "thickness_profile", "tolerance_grade", "typical_rows",
           "Match", "StockGlass", "StockLens", "StockList", "StockListError", "equi_radius", "load_stock_list",
           "nearest_parts", "nearly_equi", "orientation", "paraxial_focal_length", "part_focal_length",
           "split_plano", "stock_list_dict", "substitution_order",
           "CATEGORIES", "PHOTOPIC", "SCOTOPIC", "SPECTRAL_NM", "TRADITIONAL_FIELDS", "Convergence", "MeritTerm",
           "area_weights", "equal_area_fields", "merit", "merit_by_category", "peak_wavelength", "polar_pupil_grid",
           "pupil_mean", "ring_fields", "sample_until_converged", "spectral_weight", "spectral_weights",
           "square_pupil_grid",
           "back_focal_distance", "bend_element", "element_focal_length", "elements", "petzval_sum", "reverse_rows",
           "scale_rows", "split_element",
           "APERTURE_KINDS", "LensPrescription", "Medium", "PrescriptionError", "PrescriptionPosition",
           "PrescriptionSurface",
           "MatrixError", "MatrixReading", "MatrixStep", "Pupils", "layout_pupils", "layout_steps", "pupil_layout",
           "read_matrix", "system_matrix", "trace_steps",
           "POINT_NAMES", "CardinalError", "CardinalPoints", "cardinal_points", "cardinal_points_of_matrix",
           "layout_cardinal_points", "prescription_cardinal_points"]
