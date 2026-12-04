"""
Python-specific module: test prescribed-irradiance Köhler optics -- channels on the lens of section 10.3, U3 onto its wavefronts, the pattern against the smooth lens's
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
Köhler channels on a lens for a prescribed irradiance (Chaves section 12.4,
eq. 12.7, Fig. 12.37-12.44), `C-KOH-02` and `C-KOH-03`
===============================================================================
- U3 from the smooth lens's eikonals equals eq. 12.7's strings to its edge
  wavefronts, sampled here by tracing the rays from E1 and E2 through it;
- the channels keep U1 = U2 = U3; each exit lenticulation sends the ray from
  its focus out along its wavefront's ray (the bisector's, or w1's);
- traced: with the whole emitter the Köhler lens's pattern is the smooth
  lens's; with a small source moved inside the emitter the smooth lens's
  pattern changes its shape and the Köhler lens's keeps it;
- the refusals, and the scene-file round trip the measuring tools rely on.

The smooth lens is `test_irradiance_lens.py`'s: an emitter 0.5 wide, a flat
receiver 6 wide 6 above it, a uniform irradiance.
===============================================================================
"""

import math

import numpy as np
import pytest

from ray_tracing_shapely.analysis import kohler_view as kv
from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.analysis.misalignment import pattern_sweep
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.optical_elements.prisms.kohler import KohlerError, march_on_optic
from ray_tracing_shapely.optical_elements.prisms.kohler_irradiance import KohlerIrradianceLens, SmoothWavefronts

EMITTER = ((-0.25, 0.0), (0.25, 0.0))
RECEIVER = ((-3.0, 6.0), (3.0, 6.0))
O1 = (-1.0, 0.5)
N = 1.5
BLEND = 0.004


@pytest.fixture(scope="module")
def lens():
    return KohlerIrradianceLens(Scene(), *EMITTER, *RECEIVER, O1, BLEND, name="koehler")


def _refract(d, m, n1, n2):
    m = m if d @ m > 0.0 else -m
    c = d @ m
    k = 1.0 - (n1 / n2) ** 2 * (1.0 - c * c)
    return (n1 / n2) * d + (math.sqrt(k) - (n1 / n2) * c) * m


def _sampled_wavefront(lens, E, path, count=4000):
    """w_E sampled: E's rays through the flat bottom and out of the smooth top, each advanced to the
    optical path ``path``. Written here from Snell's law, not from the eikonals under test."""
    c2 = lens.wavefronts.c2
    pts = []
    for xb in np.linspace(O1[0] + 1e-3, -O1[0] - 1e-3, count):
        B = np.array([xb, O1[1]])
        d = B - np.array(E)
        S = float(np.linalg.norm(d))
        d = _refract(d / S, np.array([0.0, 1.0]), 1.0, N)
        hits = [(t, s) for t, s in c2.line_hits(tuple(B), tuple(d)) if t > 1e-9]
        t, s = hits[0]
        Q, S = B + t * d, S + N * t
        d = _refract(d, np.array(c2.left_normal(s)), N, 1.0)
        pts.append(Q + (path - S) * d)
    return np.array(pts)


def _distance(Q, poly):
    a, b = poly[:-1], poly[1:]
    ab = b - a
    t = np.clip(np.einsum("ij,ij->i", Q - a, ab) / np.einsum("ij,ij->i", ab, ab), 0.0, 1.0)
    return float(np.min(np.hypot(*(a + t[:, None] * ab - Q).T)))


def test_u3_from_the_eikonals_is_the_strings_to_the_sampled_wavefronts(lens):
    w1, w2 = (_sampled_wavefront(lens, E, 3.0) for E in EMITTER)
    for c in lens.march.channels:
        Q1, Q2 = np.array(c.q1), np.array(c.q2)
        # eq. 12.7, w_i here E_i's wavefront: the book's w1 is the wavefront of the right edge ray r_R, E2's
        strings = _distance(Q1, w1) + _distance(Q2, w2) - _distance(Q1, w2) - _distance(Q2, w1)
        assert lens.wavefronts.u3((c.q1, c.q2)) == pytest.approx(c.u3, abs=1e-12)
        assert strings == pytest.approx(c.u3, abs=1e-7)              # 2e-8 measured: the polylines' chords


def test_the_channels_keep_their_etendue_and_take_most_of_the_smooth_lenss(lens):
    r = lens.report()
    assert r["stopped"] == "min_share" and len(r["channels"]) == 5
    for c in lens.march.channels:
        assert c.residual < 1e-10 and c.u1 > 0.0
        assert c.u1 == pytest.approx(c.u2, abs=1e-10) and c.u2 == pytest.approx(c.u3, abs=1e-10)
        assert c.p1[1] == pytest.approx(O1[1]) and c.p2[1] == pytest.approx(O1[1])      # on the flat bottom
    shares = [c.u1 for c in lens.march.channels]
    assert all(b < 0.6 * a for a, b in zip(shares, shares[1:]))                         # about half each
    assert r["smooth_etendue"] == pytest.approx(lens.smooth.etendue)
    assert 0.85 < r["share_of_smooth"] < 0.95                                            # 0.905 measured
    # what the channels leave to the smooth surface beyond them makes up the rest, both by strings
    assert lens.etendue + lens.unchannelled_etendue == pytest.approx(lens.smooth.etendue, rel=1e-6)
    # the rims have no thickness: the two surfaces, the bottom split at the axis (KW-CORE-05)
    assert len(lens.path) == 3 and lens.path[2]["x"] == pytest.approx(0.0, abs=1e-12)


@pytest.mark.parametrize("exit_oval", ["bisector", "w1"])
def test_each_exit_lenticulation_sends_its_focus_out_along_its_wavefront(exit_oval, lens):
    k = lens if exit_oval == "bisector" else KohlerIrradianceLens(Scene(), *EMITTER, *RECEIVER, O1, BLEND,
                                                                    exit_oval="w1")
    wf = k.wavefronts
    fam = wf.family(exit_oval)
    for c in k.march.channels:
        oval = wf.exit_oval((c.p1, c.p2), c.q1, c.q2)
        F = np.array(oval.F)
        assert F == pytest.approx(np.array(c.p1) if exit_oval == "w1" else 0.5 * (np.array(c.p1) + np.array(c.p2)))
        for t in (0.2, 0.5, 0.8):
            X = np.array(oval.point(t))
            u = (X - F) / np.linalg.norm(X - F)
            out = _refract(u, np.array(oval.normal(t)), N, 1.0)
            _, d, _ = fam.at(tuple(X))
            assert math.degrees(math.acos(min(1.0, float(out @ np.array(d))))) < 1e-5
        # the oval's optical path to the wavefront is the same at both ends
        ends = [N * math.dist(oval.F, oval.point(t)) - fam.at(oval.point(t))[0] for t in (0.0, 1.0)]
        assert ends[0] == pytest.approx(ends[1], abs=1e-10)


def test_the_refusals():
    with pytest.raises(KohlerError, match="below the lens"):
        KohlerIrradianceLens(Scene(), (-0.25, 7.0), (0.25, 7.0), *RECEIVER, O1, BLEND)
    with pytest.raises(KohlerError, match="smooth lens cannot be designed"):
        KohlerIrradianceLens(Scene(), (-0.5, 0.0), (0.5, 0.0), *RECEIVER, O1, BLEND)
    with pytest.raises(KohlerError, match="exit_oval is"):
        KohlerIrradianceLens(Scene(), *EMITTER, *RECEIVER, O1, BLEND, exit_oval="w3")
    with pytest.raises(KohlerError, match="would fold"):                 # the outer lenticulations narrow
        KohlerIrradianceLens(Scene(), *EMITTER, *RECEIVER, O1, BLEND, min_share=0.01)


def test_wavefronts_are_placed_by_etendue_and_the_patches_refused(lens):
    wf = lens.wavefronts
    assert isinstance(wf, SmoothWavefronts)
    with pytest.raises(KohlerError, match="placed by étendue"):
        march_on_optic(wf.c1, wf.c2, EMITTER, RECEIVER, N, placement="flow_line", output=wf)
    s = Scene()
    s.add_object(lens)
    _beam(s, -0.25, 0.25)
    with pytest.raises(ValueError, match="pattern_sweep"):
        kv.patch_prediction(lens, s)


def test_the_scene_file_round_trip(lens):
    s = Scene()
    s.add_object(KohlerIrradianceLens(s, *EMITTER, *RECEIVER, O1, BLEND, irradiance=[[-3.0, 1.0], [3.0, 1.0]],
                                      name="k", partial_reflect=False))
    back = sf.scene_from_dict(sf.scene_to_dict(s))
    k = next(o for o in back.objs if getattr(o, "name", None) == "k")
    assert type(k) is KohlerIrradianceLens and k.partialReflect is False
    assert k.serialize() == s.objs[0].serialize()
    assert k.serialize()["path"] == lens.serialize()["path"]             # a flat irradiance given as samples


def _beam(s, a, b):
    beam = Beam(s, {"p1": {"x": b, "y": 0.0}, "p2": {"x": a, "y": 0.0}, "brightness": 1.0, "lambert": True,
                    "emisAngle": 179.9, "random": True})
    beam.name = "E"
    s.add_object(beam)


def _scene(lens, kind, value, density=2.0):
    s = Scene()
    s.ray_density = density
    s.add_object(lens if kind == "kohler" else lens.smooth_glass(s, name="smooth", partial_reflect=False))
    a, b = (-0.25, 0.25) if value == "full" else (value - 0.05, value + 0.05)
    _beam(s, a, b)
    return s


def test_traced_the_koehler_lens_keeps_the_smooth_lenss_pattern_and_its_shape():
    """Fig. 12.44: with the whole emitter the Köhler lens gives the smooth lens's pattern; a source a
    fifth as wide, moved inside the emitter, changes the smooth lens's pattern (it images the source)
    and not the Köhler lens's. Density 2, two seeds, 10 bins: noise about 0.3-0.4 in the rms."""
    receiver = ((-3.5, 6.0), (3.5, 6.0))
    values = [-0.15, 0.15, "full"]
    sweeps = {}
    for kind in ("smooth", "kohler"):
        k = KohlerIrradianceLens(Scene(), *EMITTER, *RECEIVER, O1, BLEND, name="koehler", partial_reflect=False)
        sweeps[kind] = pattern_sweep(lambda v, k=k, kind=kind: _scene(k, kind, v), values, receiver, bins=10,
                                     seeds=(1, 2), reference=0)
    moved = {kind: sw.shape_difference(1) for kind, sw in sweeps.items()}
    # the source moved across the middle of the emitter: 1.37 and 0.25 measured
    assert moved["smooth"]["rms"] > 0.8 and moved["smooth"]["rms"] > 2.0 * moved["smooth"]["rms_noise"]
    assert moved["kohler"]["rms"] < 0.4 * moved["smooth"]["rms"]
    # with the whole emitter the two patterns are one (0.28 measured: the channels' artefacts and the
    # noise), closer than the smooth lens's own pattern is to its small source's (0.68-0.73)
    s_full, k_full = sweeps["smooth"].rows[2], sweeps["kohler"].rows[2]
    apart = float(np.sqrt(np.mean((np.array(k_full.profile) - np.array(s_full.profile)) ** 2)))
    own = min(type(sweeps["smooth"])(sweeps["smooth"].rows, 2).shape_difference(i)["rms"] for i in (0, 1))
    assert apart < 0.6 * own
    # and its power: the channels take 0.905 of the smooth lens's étendue; 0.95 of its power measured
    assert 0.85 * s_full.power < k_full.power < 1.02 * s_full.power
