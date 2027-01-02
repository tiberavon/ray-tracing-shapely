---
key: KC10
title: Why a nonimaging optic and the lens after it are designed on the light that is there
one_line: The light that actually reaches the handover plane and the target, traced from the real source through the real parts, is what both the nonimaging optic and its lens are judged and shaped on, after the étendue limit has said what is possible; not the optic's edge rays, and not the lens's sharpness.
status: active
informs: [analysis_field, imaging_measures, optiland_scene_bridge, manufacturability, C-LIGHT-01, C-LIGHT-02, C-LIGHT-03, C-LIGHT-04, C-LIGHT-05, C-LIGHT-06, C-LIGHT-07, C-LIGHT-08, C-LIGHT-09, C-LIGHT-10, C-LIGHT-11, C-LIGHT-12, C-LIGHT-13, nonimaging_design, C-FIELD-15]
since: 0.7
---

A nonimaging optic is designed from edge rays: a point, or the edges of a
source, sent to a direction or to the edges of a target. A lens is designed
for sharpness: a point imaged to a point, its aberrations held small. Each
method is right for its own side, and each describes a light that is not the
one there. A real LED is a chip of finite size under a dome, not the point
the optic was designed for; it reflects some light back and loses some at the
rims. The light leaving the optic is a spread of positions and directions
that neither design method draws. A lens placed after it meets that spread,
not the beam its own design assumed.

**So both are judged on the same thing, the light that is there.** The rays
of the real source are traced through the real parts in 3D, reflections
included. The light is read where one side hands it to the other, as
positions and directions on a plane, and where it lands: the share of it in
the target, with its error. The optic's numbers and the lens's numbers are
then shaped on that share, in turn, each step never worse than the one
before.

**The étendue limit comes first.** Before any design is shaped, the étendue
of the source and that of the target say how much of the light any optic of
that size can deliver. A design is read against that limit, so "the optic is
poor" is not confused with "nothing could do better". The route follows from
it: an optic alone, an optic and a lens, or a zoom only when the limit asks for
one.

## What the codebase does because of it

- The light at a plane is an object of its own, read from rays (a trace, a ray
  file, an ideal gate) by stated quantiles, so stray rays do not move it
  (`C-LIGHT-01`); its étendue and its pupil are measured, with the reading's
  own resolution reported (`C-LIGHT-02`, `C-LIGHT-03`).
- A lens is asked what share of that light it accepts, not only how sharp it
  is (`C-LIGHT-05`); the light at the handover can become a lens's
  specification, held backwards (`C-LIGHT-04`).
- One merit serves both sides: the share inside the target less a weight
  times its unevenness, and its optimiser never returns a worse design than
  its start (`C-LIGHT-06`). Lenses are laid out and shaped on it over every
  zoom position (`C-LIGHT-07`); a nonimaging design is shaped on it, traced in
  3D with its LED's package, a design that cannot be built refused rather than
  scored (`C-LIGHT-09`).
- The route names the étendue limit first and the approach after it, with its
  reason (`C-LIGHT-08`).
- What lands is read as a profile on the same rays as the merit, so the
  reading and the score cannot disagree (`C-LIGHT-10`); where the light goes
  between the source and the target is measured as a field, with the rays it
  took to resolve it (`C-FIELD-15`).
- An agent and a user build the design on the light from blocks: the LED as
  its package, the task, the LED's own light through a scene's optics, and its
  reading with its error, each the library's own call (`C-LIGHT-11`); and
  the process as a flow whose every decision is on record with the design it
  made (`C-LIGHT-12`).
- The cup is built back from its faces, each a brick with the property it was
  designed by (a collimating face, a TIR face, a wall) and that property
  checked when it is made; joined, they are the constructor's section and read
  the same light (`C-LIGHT-13`).

## What the light showed that the designs did not

- **A sharper lens is not a lens that takes more light.** Over a collection of
  published lenses, the size of a lens's spot barely predicts the share of a
  given light it accepts: the correlation is weak, under a quarter. Ranking
  lenses by sharpness for a nonimaging optic ranks them by the wrong thing.
- **The source's real shape moves the result more than the optic's fine
  numbers.** A cup whose numbers are searched on the light finds a flat family
  of shapes within a point of each other, while moving the LED by a fraction of
  a millimetre costs many points. A design that is good for a point source is
  a start, not an answer.
- **More parts are not more light.** Lenses designed on the light of a small
  cup, and the cup designed again through them, deliver less than a wider cup
  alone, once each uncoated face's reflection is traced. Only the light, traced
  through every part, says so.

## What this does not claim

That edge-ray design or aberration theory are wrong. A nonimaging optic still
starts from its edge rays, and a lens from its first-order layout and its
aberrations (`KC9`); those give the reasons the design has its shape. The claim
is about what the design is finally judged and shaped on, when one side hands
its light to the other.

## Read also

- `KC9` — a design is reasoned before it is optimised.
- `KC2` — elements are built from optical requirements, not vertices.
- `KB7` — Optiland verifies 2D designs in 3D and hands them back.
- `KD5` — correctness is checked against an external number.
