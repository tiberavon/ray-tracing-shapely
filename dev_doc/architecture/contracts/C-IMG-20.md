---
id: C-IMG-20
title: A glass held at printed indices is exact at them and refused outside them, and a lens's vignetting is measured from its clear apertures by two routes that agree
parties:
  provides: imaging_algebra, imaging_measures (bridge catalogue.py: printed_glass; bridge lens_vignetting.py: with_apertures, pupil_centre, vignetting_factors, section_vignetting, compare_vignetting, GRID, TOLERANCE, WIDE; core section.py: LensSection.per_face, the trace stopping a ray at a glass's rim; core lenses/singlet.py: SingletLens(semi_diameter_back), back_semi_diameter)
  relies:   Optiland's DataMaterial (tabulated indices, linear between, refused outside), its RadialAperture and real-ray clipping, paraxial ray aiming; the bridge's prescription_optic and section_of; the core's simulator recording each hit's edge (hit_edge_index) and BasePrism.edge_label
binds: imaging_algebra, imaging_measures (ray_tracing_shapely_optiland/catalogue.py, lens_vignetting.py; core optical_elements/imaging/section.py, optical_elements/lenses/singlet.py)
port: P-LENS-PRESCRIPTION
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_vignetting.py::test_both_routes_measure_the_same_cut_below_the_chief_ray
witness: src-python/ray_tracing_shapely_optiland/tests/test_catalogue.py::test_a_printed_glass_is_exact_at_its_printed_wavelengths_and_linear_between
tracked_by: null
conflicts_with: null
refines: C-IMG-04
rationale: KD5
since: 0.6
---

# C-IMG-20 — A glass from printed indices; vignetting measured from clear apertures

**Assumptions.** A coaxial lens of spheres, planes, conics and even aspheres, as an
Optiland ``Optic`` with paraxial ray aiming and fields as angles or heights. Clear
apertures are circular, one radius per surface, the stop's included. A printed
glass's indices are the ones a source prints at its own wavelengths.

**Guarantees.**
- **A printed glass is what was printed**: `printed_glass` gives back each printed
  index at its wavelength exactly, is linear between them, and refuses a wavelength
  outside them when traced. Its name and metadata carry the source.
- **The factors are measured, not set**: `vignetting_factors` clips Optiland's real
  rays by the apertures, over a pupil `WIDE` times the lens's so that only the
  apertures clip; each edge is bisected to `TOLERANCE` of the pupil's radius.
- **The bundle's centre is the ray through the stop's centre** (`pupil_centre`), not
  ``Py = 0``: the factors VUY, VLY (and VUX across, at that centre) are measured
  from it, in units of the paraxial entrance pupil's radius, as a lens-design
  program of the 1990s prints them.
- **Two routes agree**: `section_vignetting` measures the meridional factors on the
  2D section with each face reaching its own aperture (`LensSection.per_face`); a ray
  that meets a glass's rim is stopped. The two routes agree to 1e-4 of the pupil.
- **Each face its own rim**: `SingletLens(semi_diameter_back=...)` draws the rim
  straight from the front face's edge to the back face's; without it the lens is as
  before. `LensSection.per_face` False keeps one rim per group of glasses.
- **Refusals.** A printed glass with fewer than two points, a wavelength repeated or
  not positive, an index under 1, or no source; not one positive radius per surface;
  a field none of whose rays crosses the stop's centre; a back semi-diameter not
  positive or beyond its face's reach.

**Not covered.**
- A bundle split by two apertures into two passes: flagged (``contiguous`` False),
  not measured piece by piece.
- Apertures that are not circular, or decentred.
- Ray aiming other than paraxial: the factors are a statement about the paraxial
  entrance pupil.

**Why silent.** A successor glass a few 1e-5 off, or factors set rather than
measured, give a lens that traces and a report that looks right; only the printed
numbers show the difference.

**Checked by.**
- `test_catalogue.py`: a printed glass exact at its points, linear between, refused
  outside; its refusals.
- `test_lens_vignetting.py`: a made-up two-singlet lens, the two routes' factors
  agreeing, cut below and not above, the centre on the stop's ray; the refusals.
- `test_singlet_lens_profile.py`: a singlet with each face's own aperture, its rim,
  edge thickness and refusals.
- `test_imaging_section.py`: a ray outside a face's aperture stopped at the rim with
  `per_face`, passed without it.
- The notebook `47_p1_book_listings` sets both routes beside the printed factors of a
  1995 listing (private).
