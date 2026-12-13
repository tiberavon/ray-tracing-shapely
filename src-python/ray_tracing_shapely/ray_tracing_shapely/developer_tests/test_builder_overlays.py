"""
Python-specific module: test builder overlays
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
A designed element's parameter overlays: what each argument did, drawn on it
===============================================================================
- every overlay is named by one of its recipe's arguments, and its shapes
  are well formed, with finite coordinates;
- the RR lens's: the etendue's hyperbolas are the loci the seeds lie on
  (distances to the foci differing by U/2), each seed angle marks its seed,
  the index's design rays obey Snell's law at both seeds, and the points
  per section are the 2 (N_p + 1) first-section points;
- the RX's and the XR's dimensions measure their arguments;
- the editor's selection carries them; an element that draws none has
  none, and one whose drawing fails loses its overlays, not its selection;
- the page shows one when its eye is pressed, fades the rays under it,
  and hides it on a second press.
===============================================================================
"""

import http.server
import json
import math
import re
import shutil
import subprocess
import threading

import pytest

from ray_tracing_shapely.analysis import scene_file as sf
from ray_tracing_shapely.builder import SceneEditor, starters
from ray_tracing_shapely.builder.editor import parameter_overlays
from ray_tracing_shapely.builder.widget import _CSS, _ESM
from ray_tracing_shapely.core.scene import Scene

DRAWN = ("RRLens", "RXConcentrator", "XRConcentrator")


def _built(recipe, **changes):
    return sf.recipe_class(recipe)(Scene(), **dict(starters.EXAMPLES[recipe].args, **changes))


def _shapes(overlay, kind=None, style=None):
    return [s for s in overlay["shapes"] if (kind is None or s["kind"] == kind) and (style is None or s["style"] == style)]


def _labelled(overlay, label):
    return next(s["at"] for s in _shapes(overlay, "point") if s.get("label") == label)


def _length(points):
    return sum(math.dist(a, b) for a, b in zip(points, points[1:]))


@pytest.mark.parametrize("recipe", DRAWN)
def test_every_overlay_is_an_argument_and_well_formed(recipe):
    overlays = json.loads(json.dumps(_built(recipe).parameter_overlays()))
    arguments = {p["name"] for p in sf.recipe_parameters(recipe)}
    assert set(overlays) <= arguments and len(overlays) >= 6
    for name, o in overlays.items():
        assert o["caption"] and o["shapes"], name
        for s in o["shapes"]:
            assert s["style"] in ("key", "ray", "normal", "locus", "guide", "faint")
            pts = [s["at"]] if s["kind"] == "point" else s["points"]
            assert s["kind"] in ("point", "line") and pts and (s["kind"] == "point" or len(pts) >= 2)
            assert all(len(p) == 2 and all(math.isfinite(v) for v in p) for p in pts)


@pytest.mark.validation
def test_the_rr_lens_etendue_draws_the_hyperbolas_its_seeds_lie_on():
    lens = _built("RRLens", e1=[1.0, 2.0], e2=[3.0, 2.0], r1=[1.5, -2.0], r2=[2.5, -2.0])   # off x = 0
    o = lens.parameter_overlays()["etendue"]
    loci = _shapes(o, "line", "locus")
    assert loci
    def off(p, f, g):                                     # how far p is from the locus with foci f, g
        return abs(abs(math.dist(p, f) - math.dist(p, g)) - lens.etendue / 2)
    for curve in loci:                                    # each drawn point: distances differ by U/2
        assert all(min(off(p, lens.e1, lens.e2), off(p, lens.r1, lens.r2)) < 1e-6 for p in curve["points"])
    for seed, label in ((lens.seed_N, "N"), (lens.seed_X, "X")):
        assert _labelled(o, label) == pytest.approx(list(seed))
        near = min(math.dist(seed, p) for c in loci for p in c["points"])
        assert near < 0.05                                # the seed is on a drawn hyperbola


def test_each_seed_angle_marks_its_seed_with_its_normal():
    lens = _built("RRLens")
    overlays = lens.parameter_overlays()
    for name, seed, normal, label in (("seed_n_angle_deg", lens.seed_N, lens.n_seed_N, "N"),
                                      ("seed_x_angle_deg", lens.seed_X, lens.n_seed_X, "X")):
        o = overlays[name]
        assert _labelled(o, label) == pytest.approx(list(seed))
        drawn = _shapes(o, "line", "normal")[0]["points"]
        d = (drawn[1][0] - drawn[0][0], drawn[1][1] - drawn[0][1])
        assert abs(d[0] * normal[1] - d[1] * normal[0]) < 1e-9 * math.hypot(*d)       # along the normal
        assert str(round(getattr(lens, name), 1)) in o["caption"]


def _sin(d, n):
    m = math.hypot(*d)
    return abs(d[0] * n[1] - d[1] * n[0]) / m


def test_the_index_design_rays_obey_snells_law_at_both_seeds():
    lens = _built("RRLens", n=1.7)
    rays = _shapes(lens.parameter_overlays()["n"], "line", "ray")
    e1_ray = next(r["points"] for r in rays if r.get("label") == "E1")
    E1, N, X, R1 = e1_ray
    assert (N, X, R1) == (pytest.approx(list(lens.seed_N)), pytest.approx(list(lens.seed_X)), pytest.approx(list(lens.r1)))
    d_in, d_glass, d_out = ((b[0] - a[0], b[1] - a[1]) for a, b in zip(e1_ray, e1_ray[1:]))
    assert _sin(d_in, lens.n_seed_N) == pytest.approx(1.7 * _sin(d_glass, lens.n_seed_N), rel=1e-6)
    assert 1.7 * _sin(d_glass, lens.n_seed_X) == pytest.approx(_sin(d_out, lens.n_seed_X), rel=1e-6)


@pytest.mark.parametrize("np_", [5, 8])
def test_the_points_per_section_are_the_first_sections_points(np_):
    lens = _built("RRLens", n_points_per_section=np_)
    o = lens.parameter_overlays()["n_points_per_section"]
    key = [s["at"] for s in _shapes(o, "point", "key")]
    assert len(key) == 2 * (np_ + 1)
    assert [v for p in key for v in p] == pytest.approx([v for q in lens.CO_1 + lens.CO_2 for v in q.p])
    assert f"{np_ + 1} points each" in o["caption"]


def test_the_concentrators_dimensions_measure_their_arguments():
    rx = _built("RXConcentrator", top_height=2.5, mirror_depth=11.0)
    o = rx.parameter_overlays()
    assert _length(_shapes(o["top_height"], "line", "key")[0]["points"]) == pytest.approx(2.5)
    assert _length(_shapes(o["mirror_depth"], "line", "key")[0]["points"]) == pytest.approx(11.0)
    assert len(_shapes(o["n_seed"], "point", "key")) == len(rx.seed_points)

    xr = _built("XRConcentrator", p1_extension=9.0, wavefront_offset=14.0)
    o = xr.parameter_overlays()
    assert _length(_shapes(o["p1_extension"], "line", "key")[0]["points"]) == pytest.approx(9.0)
    assert _length(_shapes(o["wavefront_offset"], "line", "key")[0]["points"]) == pytest.approx(14.0)
    assert _labelled(o["p0"], "P0") == pytest.approx([0.0, -4.0])
    assert len(_shapes(o["n_points_on_seed_circle"], "point", "key")) == len(xr.seed_points)


def test_the_selection_carries_the_overlays_and_a_failed_drawing_loses_only_them():
    e = SceneEditor(quick_max_rays=0)
    e.handle({"type": "place", "name": "RRLens", "args": starters.EXAMPLES["RRLens"].args})
    sel = e.state()["selected"]
    assert {"etendue", "seed_n_angle_deg", "n_points_per_section"} <= set(sel["overlays"])
    json.dumps(sel)                                        # JSON as a view gets it

    e.handle({"type": "place", "name": "EquilateralPrism", "args": starters.EXAMPLES["EquilateralPrism"].args})
    assert e.state()["selected"]["overlays"] == {}

    class Broken:
        def parameter_overlays(self):
            raise ZeroDivisionError("a degenerate design")
    assert parameter_overlays(Broken()) == {}


# --- the page in a browser ----------------------------------------------------------------

_PAGE = """<!doctype html><html><head><meta charset="utf-8"><style>%(css)s</style></head>
<body><div id="app" style="width:1180px"></div><pre id="result">pending</pre>
<script type="module">
const listeners = {};
let state = null;
const model = {
  get: (k) => state,
  on: (evt, cb) => (listeners[evt] = listeners[evt] || []).push(cb),
  send: async (m) => {
    const r = await fetch("/msg", { method: "POST", body: JSON.stringify(m) });
    state = await r.json();
    for (const cb of listeners["change:state"] || []) cb();
  },
};
const mod = await import("/esm.js");
state = await (await fetch("/state")).json();
mod.default.render({ model, el: document.getElementById("app") });
const out = {};
const eye = (k) => document.querySelector(`[aria-label="show ${k} on the element"]`);
try {
  await model.send({ type: "select", name: "lens" });
  out.eyes = document.querySelectorAll(".rsb-eye").length;
  out.before = document.querySelectorAll(".rsb-explain").length;
  eye("etendue").click();
  const g = document.querySelector(".rsb-explain");
  out.loci = g ? g.querySelectorAll(".rsb-ex-locus").length : 0;
  out.labels = g ? [...g.querySelectorAll("text")].map((t) => t.textContent) : [];
  out.faded = !!document.querySelector("svg.rsb-explaining");
  out.caption = (document.querySelector(".rsb-explain-text") || {}).textContent || "";
  out.pressed = eye("etendue").getAttribute("aria-pressed");
  eye("etendue").click();
  out.after = document.querySelectorAll(".rsb-explain").length;
} catch (err) { out.error = String(err && err.stack || err); }
document.getElementById("result").textContent = JSON.stringify(out);
</script></body></html>"""

_CHROME = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)


@pytest.mark.skipif(_CHROME is None, reason="no Chrome or Chromium on this machine for the page test")
def test_the_page_shows_an_overlay_from_its_eye_and_hides_it(tmp_path):
    scene = Scene()
    scene.add_object(sf.recipe_class("RRLens")(scene, **starters.EXAMPLES["RRLens"].args, name="lens"))
    editor = SceneEditor(scene, width=800, height=520, quick_max_rays=200)
    editor.handle({"type": "view", "fit": True})
    page = (_PAGE % {"css": _CSS}).encode()

    class Handler(http.server.BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def _send(self, body, kind):
            self.send_response(200)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.path == "/esm.js":
                self._send(_ESM.encode(), "text/javascript")
            elif self.path == "/state":
                self._send(json.dumps(editor.state()).encode(), "application/json")
            else:
                self._send(page, "text/html")

        def do_POST(self):
            message = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            self._send(json.dumps(editor.handle(message)).encode(), "application/json")

    server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    try:
        url = f"http://127.0.0.1:{server.server_address[1]}/"
        run = subprocess.run([_CHROME, "--headless=new", "--disable-gpu", "--no-sandbox", f"--user-data-dir={tmp_path}",
                              "--window-size=1200,900", "--virtual-time-budget=30000", "--dump-dom", url],
                             capture_output=True, text=True, timeout=120)
    finally:
        server.shutdown()
    found = re.search(r'<pre id="result">(.*?)</pre>', run.stdout, re.S)
    assert found, run.stderr[-2000:]
    out = json.loads(found.group(1).replace("&quot;", '"').replace("&amp;", "&"))
    assert "error" not in out, out.get("error")
    assert out["eyes"] == len(editor._obj("lens").parameter_overlays()) and out["before"] == 0
    assert out["loci"] >= 2 and {"N", "X", "E1", "R1"} <= set(out["labels"])
    assert out["faded"] and out["pressed"] == "true" and out["caption"].startswith("Etendue U = 1")
    assert out["after"] == 0
