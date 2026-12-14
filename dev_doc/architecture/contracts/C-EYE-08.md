---
id: C-EYE-08
title: exposure_from_rays measures an eye's exposure from rays the way IEC 62471 Sec. 5.2 does, merges chunks by addition, and states its noise and its collecting assumption
parties:
  provides: eye_safety (exposure_from_rays.py; the bridge's setup_trace.pupil_images_3d / eye_exposure_3d)
  relies:   the eye-safety measurement blocks; the eye study as a sweep (eye_jobs); any caller classifying a source from a trace
port: P-HAZARD-ROUTINES
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_exposure_from_rays.py::test_a_disc_filling_the_fields_shows_its_radiance; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_exposure_from_rays.py::test_a_small_disc_gives_I_over_d2_and_E_over_omega; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_exposure_from_rays.py::test_alpha_of_a_small_disc; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_exposure_from_rays.py::test_revolve_and_no_symmetry_agree; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_eye_exposure_from_rays.py::test_chunks_merge_by_addition; src-python/ray_tracing_shapely_optiland/tests/test_eye_jobs.py::test_two_chunks_merged_are_one_measurement_of_their_rays; src-python/ray_tracing_shapely_optiland/tests/test_eye_jobs.py::test_the_light_is_booked
witness: null
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.5
---

# C-EYE-08 — An eye's exposure, measured from rays as the lamp standard measures it

**Assumptions.** The rays are 3D: each ray's last free stretch (its start, its
direction, its watts), in millimetres, starting inside the sphere the eye sits
on. With `symmetry="revolve"` the source and the optics are solids of
revolution about the given axis.

**Guarantees.** For a pupil (7 mm by default) on a sphere (200 mm by default)
about the source's centre, at each viewing angle from its axis:

- **E**, the irradiance on the pupil, W/m².
- **The radiance over each field of view** (100 mrad and 11 mrad by default),
  W/(m²·sr): the watts inside the field, aimed where they are highest, over the
  pupil's area times the field's solid angle πγ²/4 (Eq. 5.3–5.4). A source
  wider than a field shows its own radiance; a source smaller than it shows
  E/Ω.
- **α**, the apparent source's angular subtense, from the image at a threshold
  (50 % of its peak by default): two axes, each clamped to 1.7–100 mrad, then
  averaged (Sec. 4.2.2).
- **The worst case** over angles, per field and for E, with its angle.

Its noise is stated, not hidden. Each field carries the rays behind it and
1/√n. Beside the scanned maximum, which noise biases upwards, an estimate
without that bias is given: one half of the rays picks the spot, the other
half measures it.

The collecting aperture is checked. Rays collected over a wider aperture
(20 mm by default) are scaled to the pupil; the irradiance is measured again
with a narrower one, and the difference is reported with its noise.

Chunks merge by addition. `pupil_images` returns only sums over rays, so the
images of chunks traced anywhere add up to the images of all their rays.
Anything that is not a sum (the scanned maximum, α) is measured on the merged
images only.

**Units and frames.** Millimetres in; E in W/m², radiance in W/(m²·sr), α in
radians, the standard's own units for the values it compares (D5). Per the
watts the rays carry: a result per watt *entering* a part is the caller's
division.

**If the assumption is violated.** Silent. Rays starting outside the sphere are
counted (`behind`) and left out. A source that is not a solid of revolution,
measured with `"revolve"`, is averaged over azimuth without any warning: use
`symmetry=None`. Light whose apparent direction falls outside the image is
reported as `outside_share`, not added to any field.

**Checked by.** Tests in `test_eye_exposure_from_rays.py`: a lambertian disc
wider than both fields shows its radiance in each; a disc smaller than
11 mrad gives E = L·A·cosθ/d² and E/Ω in each field; α of a small disc;
the two symmetries agree; chunks merge by addition and survive plain data.
