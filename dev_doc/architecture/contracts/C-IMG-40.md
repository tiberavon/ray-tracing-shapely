---
id: C-IMG-40
title: A lens's secondary spectrum is judged at each colour's real best focus, with its paraxial and zonal foci beside it; a glass no catalogue holds is rebuilt from its printed index, Abbe number and a stated partial dispersion, and the thin-lens apochromat conditions are the core's
parties:
  provides: imaging_measures (lens_colour.py: Focus, paraxial_foci, best_foci, zonal_foci, secondary); imaging_algebra (chromatic.py: indices_from_partial, normal_line, apochromat_triplet_powers, separated_colour_quadratic)
  relies:   Optiland's sequential trace with its recorded ray points and directions on the image surface, its hexapolar pupil; the bridge's printed-index glasses (C-IMG-20)
binds: imaging_measures (ray_tracing_shapely_optiland/lens_colour.py); imaging_algebra (optical_elements/imaging/chromatic.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_colour.py::test_each_colours_paraxial_zonal_and_best_focus
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_chromatic.py::test_a_glass_rebuilt_from_its_partial_dispersion_and_a_triplet_free_of_secondary_spectrum
tracked_by: null
conflicts_with: null
refines: C-IMG-20
rationale: KD5
since: 0.6
---

# C-IMG-40 — Secondary spectrum at the real foci

**Assumptions.**
- A centred lens as an Optiland ``Optic`` whose image surface is the plane
  the foci are measured from.
- Secondary spectrum is the middle wavelength's focus less the mean of the
  band's two ends' foci.
- An apochromat's colour is often balanced against spherochromatism, so its
  paraxial foci may lie far apart while its real images coincide.

**Guarantees.**
- **Three foci per colour, all axial distances from the image surface**
  (positive behind it):
  - `paraxial_foci`: where a ray at a very small pupil height crosses the
    axis;
  - `zonal_foci`: where the meridional ray from each pupil zone crosses the
    axis; zone 0 is refused;
  - `best_foci`: the plane of smallest RMS spot over a hexapolar pupil, with
    that RMS, found by a scan and a golden-section search. On axis the RMS is
    about the axis, off axis about the centroid. A minimum at the edge of the
    search raises an error rather than returning the edge.
- **`secondary(f_short, f_mid, f_long)`** = f_mid − (f_short + f_long)/2.
- **A glass from (n, V, P)** (`indices_from_partial`): n_F and n_C such that
  (n − 1)/(n_F − n_C) = V and (n − n_F)/(n_F − n_C) = P exactly.
- **The normal line** (`normal_line`): P at V on the line through two
  reference glasses given as (V, P); equal reference V values are refused.
- **The apochromatic triplet** (`apochromat_triplet_powers`): three thin
  powers in contact with sum Φ, Σφ/V = 0 and Σφ P/V = 0. Three glasses on
  one line in the (V, P) plane are refused.
- **The separated-group quadratic** (`separated_colour_quadratic`): d·a·b,
  the λ² coefficient of K₁ + K₂ − dK₁K₂ with K₁ = aλ and K₂ = K₀ − bλ.

**Not covered.**
- **Off-axis colour.** Lateral colour and the change of magnification with
  wavelength are not measured here.
- **Which partial dispersion a missing glass had.** The caller states it,
  for instance the value that zeroes a printed lens's secondary spectrum, and
  reports its offset from the normal line.
- **Thick-lens apochromat conditions.** The triplet's powers are thin and in
  contact; a real lens needs the foci from rays.

**Why silent.**
- **Foci differ by tenths of a millimetre at most.** A paraxial focus taken
  for a best focus, a glass rebuilt with the catalogue successor's P, or the
  RMS taken about the centroid on axis each gives a plausible secondary
  spectrum of the wrong size, or of the wrong sign.

**Checked by.**
- `test_lens_colour.py`, on a made-up cemented doublet:
  - each colour's paraxial focus is a y-nu matrix's from the glasses'
    indices;
  - the smallest zone's focus is paraxial; the zones spread with spherical
    aberration;
  - the best focus lies between the paraxial and marginal foci, and is found
    again at 0 when the image is moved there;
  - a search too narrow and zone 0 are refused.
- `test_imaging_chromatic.py`:
  - a glass rebuilt from (n, V, P) gives back V and P;
  - the normal line passes through its glasses;
  - the triplet's powers meet the three conditions, and glasses on one line
    are refused;
  - d·a·b is the fitted λ² coefficient of the two-group power.
- The notebook `49_p4_secondary_spectrum` measures a textbook's achromat,
  apochromats and separated-group designs (private).
