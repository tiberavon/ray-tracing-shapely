"""
Python-specific module: test builder forms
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
The scene builder's forms, files, sources and guides
===============================================================================
- every designed element in the palette has an example that builds, whose
  recorded extent is the built one; scaled into a large and a small view it
  builds there, centred and about `VIEW_SHARE` of the view;
- every parameter has its help and its unit;
- ``place`` puts an element in at once, at a point if it has a position;
  one missing a required argument is refused;
- a designed element's selection carries its help and the points it is
  defined by;
- open with no path, a folder or a missing file is refused, the scene kept;
  browse lists a folder's subfolders and JSON files;
- each source's rays are counted; a beam narrower than one ray spacing is
  said to emit none, and does once the ray density is raised;
- Fit frames a curved mirror and a glass's curved edges, not only vertices;
- the page draws the guides, the pointer's coordinates, the form from the
  suggestion, and places from it.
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
from ray_tracing_shapely.builder import SceneEditor
from ray_tracing_shapely.builder import starters
from ray_tracing_shapely.builder.widget import _CSS, _ESM
from ray_tracing_shapely.core.scene import Scene
from ray_tracing_shapely.core.scene_objs.light_source.beam import Beam
from ray_tracing_shapely.core.scene_objs.light_source.point_source import PointSource
from ray_tracing_shapely.optical_elements.prisms.rr_lens import RRLens

SLOW = "RXIOpticDirect"                                     # seconds to build: once, not per view


def _palette_recipes():
    return [r for r in sf.list_recipes() if r not in starters.NOT_IN_PALETTE]


def _placed(recipe, args):
    e = SceneEditor(quick_max_rays=0)
    state = e.handle({"type": "place", "name": recipe, "args": args})
    assert state["error"] is None, state["error"]
    return e


def test_every_palette_recipe_has_an_example_whose_extent_is_recorded():
    assert set(_palette_recipes()) == set(starters.EXAMPLES)
    for recipe, example in starters.EXAMPLES.items():
        e = _placed(recipe, example.args)
        got = starters.example_extent(e.scene, example.args, example)
        size = max(example.extent[2] - example.extent[0], example.extent[3] - example.extent[1])
        assert got == pytest.approx(example.extent, abs=1e-4 * size), recipe


@pytest.mark.validation
@pytest.mark.parametrize("viewbox", [[-100.0, -65.0, 200.0, 130.0], [-3.0, -2.0, 6.0, 4.0]])
def test_a_suggestion_builds_in_the_view_centred_and_sized_to_it(viewbox):
    want = starters.VIEW_SHARE * min(viewbox[2], viewbox[3])
    cx, cy = viewbox[0] + viewbox[2] / 2, viewbox[1] + viewbox[3] / 2
    for recipe in _palette_recipes():
        if recipe == SLOW and viewbox[2] > 10:
            continue
        args = starters.suggested_args(recipe, viewbox)
        example = starters.EXAMPLES[recipe]
        x0, y0, x1, y1 = starters.example_extent(_placed(recipe, args).scene, args, example)
        assert 0.7 * want <= max(x1 - x0, y1 - y0) <= 1.1 * want, recipe
        assert abs((x0 + x1) / 2 - cx) < 0.05 * want and abs((y0 + y1) / 2 - cy) < 0.05 * want, recipe
        assert viewbox[0] <= x0 and x1 <= viewbox[0] + viewbox[2], recipe


def test_every_parameter_has_its_help_and_unit():
    for recipe in _palette_recipes():
        for name, info in starters.parameter_info(recipe).items():
            if name in ("name", "role"):
                continue
            assert info["help"], f"{recipe}.{name} has no help"
    assert starters.parameter_info("RRLens")["e1"]["unit"] == "scene units"
    assert starters.parameter_info("RRLens")["seed_n_angle_deg"]["unit"] == "°"
    assert starters.parameter_info("RRLens")["n"]["unit"] == ""
    assert starters.parameter_info("ConicMirror")["axis"]["unit"] == ""          # a direction, not a place


def test_the_palette_carries_the_suggestion_scaled_to_the_view():
    e = SceneEditor(quick_max_rays=0)
    e.handle({"type": "view", "zoom": 50.0})                      # a view a few units across
    rr = next(r for r in e.state()["palette"]["recipes"] if r["name"] == "RRLens")
    assert rr["summary"] and "SculptedGlass" not in [r["name"] for r in e.state()["palette"]["recipes"]]
    p = {q["name"]: q for q in rr["parameters"]}
    vb = e.viewbox()
    assert p["e1"]["suggested"] == starters.suggested_args("RRLens", vb)["e1"]
    assert abs(p["e2"]["suggested"][0] - p["e1"]["suggested"][0]) < vb[2] / 2
    assert p["seed_n_angle_deg"]["suggested"] == 303.3 and p["n"]["suggested"] is None


def test_place_puts_an_element_in_at_once_or_says_what_it_needs():
    e = SceneEditor(quick_max_rays=0)
    s = e.handle({"type": "place", "name": "RightAnglePrism", "args": {"leg_length": 10.0}, "at": [30.0, -5.0]})
    assert s["error"] is None and s["selected"]["name"] == "RightAnglePrism1" and s["tool"] is None
    assert list(e._obj("RightAnglePrism1")._construction_args["position"]) == [30.0, -5.0]
    s = e.handle({"type": "place", "name": "RRLens", "args": {"e1": [-1, 2]}})
    assert "RRLens needs e2, r1, r2, seed_n_angle_deg, seed_x_angle_deg" in s["error"]
    assert len(e.scene.objs) == 1
    assert "no designed element 'Nope'" in e.handle({"type": "place", "name": "Nope"})["error"]


def test_a_designed_elements_selection_carries_its_help_and_its_points():
    scene = Scene()
    scene.add_object(RRLens(scene, (-1.0, 2.0), (1.0, 2.0), (-0.5, -2.0), (0.5, -2.0),
                            seed_n_angle_deg=303.3, seed_x_angle_deg=42.7, name="lens"))
    sel = SceneEditor(scene, quick_max_rays=0).handle({"type": "select", "name": "lens"})["selected"]
    params = {p["name"]: p for p in sel["parameters"]}
    assert params["e1"]["help"] and params["e1"]["unit"] == "scene units"
    assert [(q["name"], q["x"], q["y"]) for q in sel["points"]] == [
        ("e1", -1.0, 2.0), ("e2", 1.0, 2.0), ("r1", -0.5, -2.0), ("r2", 0.5, -2.0)]


def test_open_without_a_readable_file_is_refused_and_the_scene_kept(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    scene = Scene()
    scene.add_object(PointSource(scene, {"x": 0.0, "y": 0.0}))
    e = SceneEditor(scene, quick_max_rays=0)
    for message, words in [({"type": "open"}, "open needs a path"),
                           ({"type": "open", "path": ""}, "open needs a path"),
                           ({"type": "open", "path": str(tmp_path)}, "is a folder"),
                           ({"type": "open", "path": "nope.scene.json"}, "no file nope.scene.json")]:
        state = e.handle(message)                                   # never raises
        assert words in state["error"], state["error"]
        assert len(e.scene.objs) == 1
    (tmp_path / "bad.scene.json").write_text("not json")
    assert "not JSON" in e.handle({"type": "open", "path": "bad.scene.json"})["error"]
    (tmp_path / "a_file").write_text("")
    assert "a_file" in e.handle({"type": "save", "path": str(tmp_path / "a_file" / "x.scene.json")})["error"]


def test_browse_lists_a_folders_subfolders_and_json_files(tmp_path):
    (tmp_path / "sub").mkdir()
    (tmp_path / ".hidden").mkdir()
    (tmp_path / "a.scene.json").write_text("{}")
    (tmp_path / "b.web.json").write_text("{}")
    (tmp_path / "notes.txt").write_text("")
    e = SceneEditor(quick_max_rays=0)
    b = e.handle({"type": "browse", "dir": str(tmp_path)})["browse"]
    assert b["dir"] == str(tmp_path.resolve()) and b["parent"] == str(tmp_path.resolve().parent)
    assert b["entries"] == [{"name": "sub", "dir": True},
                            {"name": "a.scene.json", "dir": False, "scene": True},
                            {"name": "b.web.json", "dir": False, "scene": False}]
    assert "is not a folder" in e.handle({"type": "browse", "dir": str(tmp_path / "a.scene.json")})["error"]
    assert e.handle({"type": "browse", "close": True})["browse"] is None


def test_a_beam_narrower_than_one_ray_spacing_is_said_to_emit_none():
    scene = Scene()
    beam = Beam(scene, {"p1": {"x": 0.0, "y": 0.0}, "p2": {"x": 0.0, "y": 2.0}})
    beam.name = "B"
    scene.add_object(beam)
    scene.add_object(PointSource(scene, {"x": 5.0, "y": 0.0}))
    e = SceneEditor(scene)
    s = e.state()
    assert s["sources"]["B"] == 0 and s["sources"]["PointSource1"] > 0
    assert "B emits no rays at ray density 0.1" in s["trace"]["note"] and "Raise the ray density" in s["trace"]["note"]
    assert e.handle({"type": "select", "name": "B"})["selected"]["emits"] == 0
    s = e.handle({"type": "settings", "ray_density": 2.0})
    assert s["sources"]["B"] == 4 and s["selected"]["emits"] == 4 and s["trace"]["note"] is None
    assert s["sources"]["PointSource1"] == 1000                     # 500 per unit of ray density


def test_fit_frames_curved_mirrors_and_curved_edges():
    e = SceneEditor(quick_max_rays=0)
    e.handle({"type": "place", "name": "CircularArcMirror",
              "args": {"vertex": [100.0, 50.0], "axis": [1.0, 0.0], "radius": 10.0, "semi_diameter": 8.0}})
    e.handle({"type": "view", "fit": True})
    x, y, w, h = e.viewbox()
    assert x < 100.0 < x + w and y < 42.0 and 58.0 < y + h and h < 40.0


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
const until = async (test) => { for (let i = 0; i < 400; i++) { if (test(state)) return true;
  await new Promise((r) => setTimeout(r, 25)); } return false; };
try {
  out.major = document.querySelectorAll(".rsb-grid-major").length;
  out.axes = document.querySelectorAll(".rsb-axis").length;
  out.labels = [...document.querySelectorAll(".rsb-guide-label")].map((t) => t.textContent);
  const canvas = document.querySelector(".rsb-canvas"), svg = canvas.querySelector("svg");
  const p = svg.createSVGPoint(); p.x = 1.5; p.y = 0.5;                   // svg y is the scene's -y
  const q = p.matrixTransform(svg.getScreenCTM());
  canvas.dispatchEvent(new PointerEvent("pointermove", { bubbles: true, clientX: q.x, clientY: q.y }));
  out.readout = document.querySelector(".rsb-readout").textContent;
  const sel = document.querySelector(".rsb-left select");
  sel.value = "RRLens"; sel.dispatchEvent(new Event("change"));
  await new Promise((r) => setTimeout(r, 50));
  out.form = [...document.querySelectorAll(".rsb-form .rsb-point input")].slice(0, 2).map((i) => Number(i.value));
  out.help = document.querySelectorAll(".rsb-form .rsb-help").length;
  [...document.querySelectorAll("button")].find((b) => b.textContent === "Place").click();
  out.placed = await until((s) => s.selected && s.selected.name === "RRLens1");
  out.form_closed = !document.querySelector(".rsb-form");
  out.defpoints = document.querySelectorAll(".rsb-defpoint").length;
} catch (err) { out.error = String(err && err.stack || err); }
document.getElementById("result").textContent = JSON.stringify(out);
</script></body></html>"""

_CHROME = next((c for c in ("google-chrome", "chromium", "chromium-browser") if shutil.which(c)), None)


@pytest.mark.validation
@pytest.mark.skipif(_CHROME is None, reason="no Chrome or Chromium on this machine for the page test")
def test_the_page_draws_the_guides_and_places_from_the_form(tmp_path):
    scene = Scene()
    scene.add_object(PointSource(scene, {"x": -2.0, "y": 1.0}))
    scene.add_object(PointSource(scene, {"x": 2.0, "y": -1.0}))
    editor = SceneEditor(scene, width=800, height=520, quick_max_rays=200)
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

    suggested = starters.suggested_args("RRLens", editor.viewbox())["e1"]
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
    assert out["major"] > 4 and out["axes"] == 2
    assert any(re.fullmatch(r"\d+(\.\d+)? units?", t) for t in out["labels"])          # the scale bar
    x, y = (float(v) for v in re.match(r"x (\S+)\s+y (\S+)", out["readout"]).groups())
    assert math.isclose(x, 1.5, abs_tol=0.05) and math.isclose(y, -0.5, abs_tol=0.05)
    assert out["form"] == pytest.approx(suggested) and out["help"] > 4
    assert out["placed"] and out["form_closed"] and out["defpoints"] == 4
    assert editor._obj("RRLens1")._construction_args["e1"] == pytest.approx(suggested)
