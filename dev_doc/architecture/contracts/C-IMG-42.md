---
id: C-IMG-42
title: A zoom listing is one prescription and a table of positions; each position's first-order quantities come from the record, and each position is built as its own lens for real rays
parties:
  provides: imaging_algebra (zoom.py: ZoomListing, ListingPosition, conjugate_length, symmetric_variator, conjugate_travel, conjugates); imaging_measures (lens_zoom.py: listing_optic, listing_optics)
  relies:   the core's y-nu matrix (abcd_matrix, C-IMG-41); Optiland's sequential surfaces, even aspheres, Abbe and ideal materials and its float-by-stop-size aperture
binds: imaging_algebra (optical_elements/imaging/zoom.py); imaging_measures (ray_tracing_shapely_optiland/lens_zoom.py)
port: P-LENS-PRESCRIPTION
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_zoom.py::test_a_zoom_listing_built_at_each_position
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_zoom.py::test_a_listing_with_positions
tracked_by: null
conflicts_with: null
refines: C-IMG-14
rationale: KD5
since: 0.6
---

# C-IMG-42 — A zoom listing with its positions

**Assumptions.**
- A listing numbers its surfaces from 1. The space after surface s is space s; space 0 is the object distance.
  The last space is the image distance. Each index is the medium after its surface.
- A position sets some spaces and leaves the rest as listed. It may move the object.
- Media in front of the first surface and behind the last are taken as air for principal planes and focal
  lengths.

**Guarantees.**
- **One record** (`ZoomListing`): radii, spaces, indices, stop and positions, with Abbe numbers, conics,
  aspheric coefficients and clear radii carried for building the lens. A stop outside the lens, lists of
  different lengths, or a position that sets a space the lens does not have are refused.
- **Per position, from the record:** the spaces; the object distance; the matrix of any run of surfaces; its
  focal length and principal planes; the paraxial back focus of the position's object; the track.
- **A group's conjugates** (`group_conjugates`): its object is the image the surfaces in front of it form of
  the position's object. The group's magnification, object distance and image distance follow. Asking for the
  magnification of a first group whose object is at infinity is refused.
- **The Petzval sum** (`petzval`, P = −Σ c δ(1/n), eq. 9.1) is computed from curvatures and indices alone. It is
  the same at every position by construction.
- **Eq. 9.2** (`conjugate_length`): f(2 − m − 1/m), equal at m and 1/m, least (4f) at −1. For a thick group the
  object-image distance is this plus the gap between its principal planes.
- **`symmetric_variator(Z)`** gives −1/√Z and −√Z. `conjugate_travel` is how far the conjugate changes over a
  range of magnifications: the movement a compensator takes up.
- **The lens at a position** (`listing_optic`): an Optiland lens with the position's spaces and object distance
  set. Glasses are Abbe glasses at n and V, and an index alone where V is 0. The stop's clear radius sets the
  aperture unless an entrance pupil is given. Its paraxial focal length is the record's.

**Not covered.**
- **Solving a position.** The record holds printed positions. Solving gaps for a focal length is
  `zoom_position` (two groups, C-IMG-14), and a cam between positions is not interpolated.
- **Where a position focuses.** The record gives the paraxial back focus. A lens's printed image plane may be
  its best focus, which real rays find (`best_foci`), or a misprint.
- **Glass dispersion.** An Abbe glass is exact at the d line only. The primary wavelength a book prints
  (587.60 nm) differs from it by 1e-6 in focal length.

**Why silent.**
- **A space off by one surface.** The listing's "separation 4" set as the fourth thickness counted from 0
  moves the wrong gap. The lens still traces, and its focal length is wrong by an amount that looks like
  rounding.
- **A thin-lens conjugate for a thick group.** Eq. 9.2 alone omits the principal planes' gap. That error is
  constant across a zoom, so differences between positions still look right.

**Checked by.**
- `test_imaging_zoom.py`: eq. 9.2 and the symmetric variator in closed form. A made-up two-group listing:
  - each position's EFL and back focus against a matrix built by hand;
  - the groups combined across their principal planes' gap (eq. 18.2);
  - the rear group's magnification equal to the system's EFL over the front group's;
  - the thick-group conjugate as eq. 9.2 plus the principal planes' gap.

  A finite object position against Newton's form. Refusals.
- `test_lens_zoom.py`: the listing built at each position. Optiland's focal length is the record's; a near
  object's paraxial image lies at the record's back focus; the conic is carried; refusals.
- The notebook `49_p8_zoom_lenses` reads a textbook's eleven zoom listings (private).
