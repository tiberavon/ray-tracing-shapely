---
id: C-IMG-37
title: A face used twice is one record (the sequential model lists it at each pass, the drawing shows it once with the holes and silvered zones real rays need, and the obscuration is counted by real rays)
parties:
  provides: imaging_measures (lens_catadioptric.py: faces_of, face_of_surface, catadioptric_optic, PickupError, face_extents, Extent, blocked_rays, obscured_share, draw_faces, draw_faces_3d)
  relies:   Optiland's sequential trace with material 'mirror' (the medium before a mirror continues after it) and its recorded ray points per surface; lens_section's face reading and nominal vertices (C-IMG-19); core lenses/singlet.py face_sag
binds: imaging_measures (ray_tracing_shapely_optiland/lens_catadioptric.py)
port: P-LENS-SECTION
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_catadioptric.py::test_two_passes_of_one_face_drifted_apart_are_refused
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_catadioptric.py::test_a_cassegrain_and_a_plate_carrying_its_secondary_block_what_their_silvered_zones_cover
tracked_by: null
conflicts_with: null
refines: C-IMG-19
rationale: KD5
since: 0.6
---

# C-IMG-37 — A face used twice is one record

**Assumptions.**
- A coaxial catadioptric lens as an Optiland ``Optic``: spheres, planes,
  conics and even aspheres. Mirrors are surfaces with material `'mirror'`, and
  the spaces after a mirror are negative.
- A physical face the light meets more than once is listed at each pass, as a
  design program lists it. Examples are a Mangin mirror's front face, a
  secondary silvered on a lens's face, and a lens passed three times.
- The object is at infinity and the fields are angles. Lengths are in mm along
  Optiland's axis, with the first surface's vertex at 0.

**Guarantees.**
- **One record per face** (`faces_of`, `catadioptric_optic`):
  - Surfaces at one vertex with one shape are one face, with its passes in
    order and the passes that reflect.
  - Two surfaces at one vertex whose radii differ by less than `PICKUP_DRIFT`
    (10⁻³ of the radius) but more than the tolerance are refused with
    `PickupError`: a pickup that has drifted.
  - `catadioptric_optic` builds the ``Optic`` from one record per face and the
    light's path through them, so every pass of a face is the same curve by
    construction. A listing rebuilt this way traces the same rays as the
    listing.
- **Extents from real rays** (`face_extents`):
  - A face's rim is the highest ray at any pass.
  - Its silvered zone is the highest ray at a reflecting pass.
  - Its hole is the highest ray that, on a leg after the face's last pass,
    crosses the face or passes through a glass the face bounds.
  - All are measured over the given fields and a pupil grid, times their
    margins.
- **Obscuration by real rays** (`blocked_rays`, `obscured_share`): a ray of a
  uniform pupil grid is blocked when one of these happens:
  - one of its legs crosses a face it is not leaving or reaching, between that
    face's hole and rim;
  - a leg passes through a glass it is not crossing;
  - a transmitting pass meets a face's silvered zone (a silvered spot is
    opaque to the light going in);
  - Optiland cannot trace it.

  A Cassegrain blocks the share of the pupil its secondary covers.
- **Each face drawn once** (`draw_faces`, `draw_faces_3d`):
  - Each face is drawn from its hole to its rim, with glass between two faces
    shaded and silvered zones dark.
  - The real rays come from Optiland's recorded points, each ray ending where
    it is blocked.
  - The 2D drawing reports how many faces and surfaces it drew.

**Not covered.**
- Tilted or decentred faces, and segmented or off-axis mirrors.
- Baffles and mounts. They are not faces of the lens, so a baffle is checked
  with straight lines outside this module.
- Obscuration by the image surface or the detector.
- Light that is not in the sequential path: ghosts and stray light (C-IMG-19's
  sky light is counted in 3D).
- The extents are read at the primary wavelength.

**Why silent.**
- **A drifted pickup.** Two passes of one face that drift apart in a design
  still trace. Nothing says the lens can no longer be made.
- **The sequential trace has no obscuration.** Every ray reaches the image,
  so a spot or MTF computed from the sequential trace counts light that the
  secondary, the hole or the silvered spot would stop.
- **The drawing.** A drawing of the sequential surfaces shows a Mangin as two
  or three lenses, and rays passing through the secondary and the primary's
  hole.

**Checked by.**
- `test_lens_catadioptric.py`:
  - a thin Mangin from one record per face has its silvered face's focal
    length in glass, lists its front face twice and is drawn with two faces;
  - a pickup drifted by 2 × 10⁻⁴ of the radius is refused;
  - a Cassegrain blocks its secondary's share, and a plate that carries the
    secondary on its back face blocks the share of that silvered spot.
- The notebook `48_p9_catadioptric` reads a textbook's catadioptric systems
  (private).
