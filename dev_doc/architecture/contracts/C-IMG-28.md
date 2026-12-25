---
id: C-IMG-28
title: A lens's image irradiance follows the closed forms on the axis, and its relative illumination is the power the 3D trace delivers over the image area per solid angle, read beside the pupil's area, Optiland's direction-cosine area and cos^4 with the measured vignetting
parties:
  provides: imaging_algebra (core optical_elements/imaging/radiometry.py: image_irradiance, t_number, cos4, uncoated_transmission, area_jacobian, illumination_from_power); imaging_measures (bridge lens_radiometry.py: chief_ray_heights, pupil_area_share, covering_beam, power_3d, relative_illumination_routes)
  relies:   numpy (core); the 3D trace (blocks.to_3d, trace_3d), LensSection.per_face, lens_vignetting's widened pupil, Optiland's RelativeIllumination (bridge)
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/radiometry.py); imaging_measures (ray_tracing_shapely_optiland/lens_radiometry.py)
port: null
viewpoint: physical
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_radiometry.py::test_the_3d_route_is_sasians_closed_form_and_the_transmission_is_fresnels
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_imaging_radiometry.py::test_cos4_from_the_power_and_the_image_scale_and_an_f_theta_lens
tracked_by: null
conflicts_with: null
refines: C-IMG-27
rationale: KD5
since: 0.6
---

# C-IMG-28 — A lens's image irradiance

**Assumptions.**
- A Lambertian object at infinity, its fields as angles along y.
- A rotationally symmetric lens in air, with one clear radius per surface.
- The stop's radius is its opening.
- The 3D trace reflects at each face with Fresnel's share, branching each
  ray. A ray's flux is constant.

**Guarantees.**
- **The closed forms**:
  - E′ = πtL/(4F²), with F the working F-number.
  - The T-number is F/√t.
  - cos⁴θ.
  - The uncoated transmission is the product of the normal-incidence
    Fresnel transmissions.
  - At unit magnification the F-number doubles and E′ quarters.
- **The image area per solid angle** (`area_jacobian`): y′(dy′/dθ)/sin θ
  from the real chief ray, and (dy′/dθ)² on the axis. For y′ = f tan θ it
  is f²/cos³θ.
- **The relative illumination** (`illumination_from_power`): (P/P₀)(J₀/J).
  A distortion-free lens with a pupil foreshortened by cos θ gives cos⁴θ.
- **The pupil area passed** (`pupil_area_share`): real rays on a grid over a
  widened pupil, each passing or stopped by the apertures. It is 1 for an
  unvignetted lens. The stop's opening in the radii is what passes, so a
  lens is stopped down by scaling that entry.
- **The covering beam** (`covering_beam`): a parallel beam that takes in
  every ray the apertures pass, aimed at the pupil real rays find. Behind
  glass the line through the stop's centre is not the chief ray, and off
  axis a stopped-down lens's pupil grows past its axial size: a round beam
  centred on that line and sized on the axis clips the light.
- **The 3D power** (`power_3d`): from the covering beam by default; counts only the rays that pass every
  refracting face once, in order. Ghosts, rays turned back and rays that
  miss the lens (it has no barrel) are not counted. The power comes with
  its binomial noise.
- **The four routes** (`relative_illumination_routes`):
  - The 3D power as a beam area, the pupil's energy (the pupil area passed
    times cos θ, over the same image area), Optiland's, and cos⁴ × V are
    reported side by side, with the 3D trace's noise and its axial
    transmission.
  - On a made-up lens with its stop behind the glass, the covering beam
    passes what a beam twice the pupil passes, and the 3D route is the
    pupil's energy within its noise.
  - On a made-up front-stop singlet, the 3D route is Sasián's eq. 13.6
    within its noise, and its transmission is Fresnel's product.
  - On a textbook double Gauss, the 3D route and the pupil's energy agree
    within the noise at every field and F-number; Optiland agrees with them
    at full aperture.
- **Refusals**:
  - Not one radius per surface.
  - An object at a finite distance.
  - An angle beyond the lens's field.
  - Angles that do not increase from 0.
  - A grid under 51.
  - A transmission outside (0, 1].
  - An F-number that is not positive.
  - A negative radiance.
  - θ of 90° or more.
  - An index below 1.

**Not covered.**
- Objects at a finite distance.
- Spectral weighting: everything is at the primary wavelength.
- Coatings, absorption and scattered light.
- Fields along x.
- Optiland's route on a singlet with its stop in front: it reads a rising
  illumination (1.017 at 10°), where the 3D power, energy conservation and
  eq. 13.6 give 0.96. On a double Gauss stopped down it reads the edge of
  the field low against the 3D power and the pupil's energy, and lower as
  its pupil sampling is refined. It is reported, not trusted alone.
- A beam given by diameter much wider than the lens's rims: it can pass
  around the outside of a stop in air.

**Why silent.** Each route gives a number that looks plausible:
- cos⁴ alone ignores the pupil's aberration and the distortion;
- a 3D count of all the light on the detector includes the light that went
  round a barrel-less lens;
- a stop-down that keeps the iris open changes nothing;
- a beam aimed through the stop's centre, or sized on the axis, clips the
  light off axis and reads low, like a vignetting the lens does not have;
- one route's error, read alone, is not seen.

**Checked by.**
- `test_imaging_radiometry.py` (made-up numbers): the irradiance and the
  T-number agree; unit magnification quarters the irradiance; cos⁴ follows
  from the power and the image scale, and an f-θ lens gives more; a plate
  transmits (1 − R)²; the refusals.
- `test_lens_radiometry.py` (a made-up singlet): the pupil area is passed
  whole or cut by a rim; the 3D route is eq. 13.6 and the pupil's energy;
  the transmission is Fresnel's; with the stop behind the glass, the
  covering beam takes in all the light; the refusals.
- The notebook `47_p9_radiometry` reads a textbook double Gauss (private).
