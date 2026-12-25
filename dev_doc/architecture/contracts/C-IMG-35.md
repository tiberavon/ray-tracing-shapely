---
id: C-IMG-35
title: An image at infinity is judged in angle (the direction cosines and a perfect lens behind give the same angular aberrations, their vergence is in diopters, and the Seidel sums' angular forms are their third order)
parties:
  provides: imaging_algebra (core optical_elements/imaging/lens_forms.py: angular_aberrations, vergence_diopters); imaging_measures (lens_afocal.py: angular_fan, perfect_lens_fan, vergence)
  relies:   lens_forms.transverse_aberrations, seidel_tables.seidel_table (core); Optiland's real ray trace and its paraxial (perfect) surface
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/lens_forms.py), imaging_measures (ray_tracing_shapely_optiland/lens_afocal.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_afocal.py::test_the_vergence_and_the_third_order
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_afocal.py::test_two_routes_give_the_same_angles
tracked_by: null
conflicts_with: null
refines: C-IMG-30
rationale: KD5
since: 0.6
---

# C-IMG-35 — An image at infinity is judged in angle

**Assumptions.**
- A centred system whose image is at infinity or near it: a telescope, or an
  eyepiece or magnifier seen from the eye. The stop is where the eye is, so the
  heights at the stop are the exit pupil's.
- An angular aberration is the ray's direction in image space less its field's
  chief ray's (primary wavelength), in radians. A slope is the same in tan θ.
- The core's sign: a positive thin lens has positive S_I.

**Guarantees.**
- **Two routes** (`angular_fan`, `perfect_lens_fan`):
  - One route reads atan(M/N) (meridional) or atan(L/N) (sagittal) after the
    last surface.
  - The other puts a perfect lens of focal length F at the image's place and
    reads atan(Y/F) in its focal plane.
  - They agree to rounding, because Optiland's perfect lens takes tan θ to
    F·tan θ exactly.
- **The vergence** (`vergence_diopters`, `vergence`): −δθ/h with h in metres,
  read at the pupil's centre from two rays about the chief ray.
  - Negative means the rays diverge from a point in front of the eye.
  - On the axis it is the paraxial −u′/y.
- **The third order** (`angular_aberrations`): the Seidel sums as angles at
  the pupil's edge, the transverse forms behind a perfect lens divided by its
  focal length:
  - spherical −S_I/(2n′y);
  - coma −3S_II/(2n′y);
  - the tangential and sagittal fields −(3S_III + S_IV)/(2n′y) and
    −(S_III + S_IV)/(2n′y);
  - distortion −S_V/(2n′y);
  - axial colour −C_L/(n′y), lateral colour −C_T/(n′y);
  - the paraxial defocus u′.

  The cubic term of the real slopes against the height at the exit pupil, at
  small apertures, is the spherical term.
- **Refusals**:
  - A section other than x or y.
  - A perfect lens of focal length that is not positive.
  - A chief ray stopped by the apertures.
  - A lens that Optiland traces backwards.
  - A pupil height or ray height of zero.

**Not covered.**
- Higher orders, which the notebook measures against the third order.
- A stop that is not at the exit pupil. The heights are read at the stop.
- Decentred systems.

**Why silent.**
- **The backwards launch.** For an object at infinity, Optiland starts each ray
  one entrance-pupil diameter in front of the first surface. When the entrance
  pupil is virtual and lies further in front than that, the start falls behind
  the pupil and the rays run backwards. The angles come out finite and wrong.
  The fans refuse such a lens.
- **Angles against third order.** With the image near but not at infinity, a
  perfect spherical wave's angles already carry a cubic term, h³/(3R³). Angles
  compared with the third order then disagree by a few per cent. Slopes do not.

**Checked by.**
- `test_lens_afocal.py`:
  - the two routes on a made-up Galilean telescope;
  - the axial vergence against the paraxial ray;
  - the slopes' cubic term against `angular_aberrations`;
  - the refusals, including the backwards launch.
- `test_imaging_eccentricity.py`: the angular forms against the transverse
  forms behind a perfect lens, and the vergence's sign.
- The notebook `48_p7_eyepieces_and_afocal` reads a textbook's telescopes,
  eyepieces and magnifier (private).
