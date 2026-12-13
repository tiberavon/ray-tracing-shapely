"""
Python-specific module: tests of the read-only tools over sweep stores (C-FLOW-03)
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
"""

from __future__ import annotations

import math
import sys

import numpy as np
import pytest

from ray_tracing_shapely.analysis import tool_registry
from ray_tracing_shapely.analysis.agentic_tools import clear_context
from ray_tracing_shapely.analysis.tool_registry import get_agentic_tools
from ray_tracing_shapely.flows import sweep_tools as st
from ray_tracing_shapely.flows.sweep import SweepStore

X = np.arange(0.0, 60.5, 0.5)


def _beam(hw: float) -> list:
    """A beam whose half-width at half maximum is ``hw`` degrees: exp(-ln2 (x/hw)^2)."""
    return [[float(x), float(math.exp(-math.log(2) * (x / hw) ** 2))] for x in X]


@pytest.fixture
def stores(tmp_path):
    path = tmp_path / "zoom.sqlite"
    widths = {0.0: 10.0, 1.0: 10.2, 2.0: 15.0, 3.0: 20.0}       # a flat first step: dead travel
    with SweepStore(path) as s:
        for src in ("disc", "dome"):
            for travel, hw in widths.items():
                s.put({"travel": travel, "source": src},
                      {"metrics": {"fwhm_deg": 2 * hw + (1.0 if src == "dome" else 0.0), "within_w": 0.9 - 0.01 * travel},
                       "curves": {st.DEFAULT_CURVE: _beam(hw + (0.5 if src == "dome" else 0.0))}})
        s.put_target("spec_15", X.tolist(), [r[1] for r in _beam(15.0)])
    st.set_sweep_context({"zoom": path}, targets={"fig_20": (X.tolist(), [r[1] for r in _beam(20.0)])},
                         notes={"zoom": "a test zoom"}, context_name="sweeps_test")
    yield path
    clear_context("sweeps_test")


@pytest.mark.validation
def test_half_width_and_shape_rms_are_exact_on_simple_curves():
    assert st.half_width([0, 10, 20], [1.0, 1.0, 0.0], 0.5) == pytest.approx(15.0)
    assert st.half_width([r[0] for r in _beam(12.0)], [r[1] for r in _beam(12.0)], 0.5) == pytest.approx(12.0, abs=0.02)
    assert math.isnan(st.half_width([0, 1], [0.0, 0.0]))
    xs, ys = [r[0] for r in _beam(12.0)], [r[1] for r in _beam(12.0)]
    assert st.shape_rms(xs, ys, xs, [2 * y for y in ys]) == pytest.approx(0.0)     # each over its own peak


def test_the_tools_read_the_store_and_never_write(stores):
    d = st.sweep_describe()
    assert d["status"] == "ok"
    z = d["data"]["stores"]["zoom"]
    assert z["configurations"] == 8 and z["note"] == "a test zoom"
    assert z["parameters"] == {"source": ["disc", "dome"], "travel": [0.0, 1.0, 2.0, 3.0]}
    assert "fwhm_deg" in z["metrics"] and z["targets_in_store"] == ["spec_15"] and d["data"]["targets"] == ["fig_20"]

    assert st.sweep_query("zoom", "DELETE FROM configs")["status"] == "error"
    q = st.sweep_query("zoom", "SELECT COUNT(*) AS n FROM configs")
    assert q["data"]["rows"] == [{"n": 8}]
    with pytest.raises(Exception):                                    # the connection itself is read-only
        st._store("zoom").conn.execute("DELETE FROM configs")
    assert st.sweep_query("nope", "SELECT 1")["status"] == "error"

    t = st.sweep_table("zoom", ["travel"], ["fwhm_deg"], fixed={"source": "disc"}, sort_by="fwhm_deg")["data"]
    assert t["total"] == 4 and [r["travel"] for r in t["rows"]] == [0.0, 1.0, 2.0, 3.0]


def test_a_trend_names_its_flattest_step(stores):
    tr = st.sweep_trend("zoom", "fwhm_deg", "travel", fixed={"source": "disc"})["data"]
    assert [p["fwhm_deg"] for p in tr["points"]] == [20.0, 20.4, 30.0, 40.0]
    assert tr["flattest_steps"][0]["from"] == 0.0 and tr["flattest_steps"][0]["change"] == pytest.approx(0.4)
    assert tr["span"] == pytest.approx(20.0)
    assert st.sweep_trend("zoom", "nope", "travel")["status"] == "error"


@pytest.mark.validation
def test_compare_and_closest_find_the_matching_configuration(stores):
    best = st.sweep_closest("zoom", "fig_20", fixed={"source": "disc"})["data"]
    assert best["closest"][0]["params"] == {"travel": 3.0, "source": "disc"}
    assert best["closest"][0]["shape_rms"] == pytest.approx(0.0, abs=1e-9)
    assert best["target_half_width_50"] == pytest.approx(20.0, abs=0.02)
    by_w = st.sweep_closest("zoom", "spec_15", by="width_50")["data"]          # the store's own target
    assert by_w["closest"][0]["params"]["travel"] == 2.0 and by_w["candidates"] == 8
    cid = best["closest"][0]["config_id"]
    c = st.sweep_compare("zoom", cid, "spec_15")["data"]
    assert c["ours"]["half_width_50"] == pytest.approx(20.0, abs=0.02)
    assert c["theirs"]["half_width_50"] == pytest.approx(15.0, abs=0.02)
    assert c["shape_rms"] > 0.05 and c["ours_over_peak"][0] == 1.0 and len(c["x"]) == len(c["theirs_over_peak"])
    assert st.sweep_closest("zoom", "fig_20", by="nope")["status"] == "error"
    assert st.sweep_compare("zoom", cid, "nope")["status"] == "error"


def test_closest_compare_and_the_curves_exactly(stores):
    """The exact parts of the curve and matching tests (half-widths read from sampled beams are theirs): a
    half-width by its linear interpolation, the shape of a curve against its double, the matching configuration
    and the comparison's form, and the refusals."""
    assert st.half_width([0, 10, 20], [1.0, 1.0, 0.0], 0.5) == pytest.approx(15.0, abs=1e-12)
    assert math.isnan(st.half_width([0, 1], [0.0, 0.0]))
    xs, ys = [r[0] for r in _beam(12.0)], [r[1] for r in _beam(12.0)]
    assert st.shape_rms(xs, ys, xs, [2 * y for y in ys]) == pytest.approx(0.0, abs=1e-12)
    best = st.sweep_closest("zoom", "fig_20", fixed={"source": "disc"})["data"]
    assert best["closest"][0]["params"] == {"travel": 3.0, "source": "disc"}
    assert best["closest"][0]["shape_rms"] == pytest.approx(0.0, abs=1e-9)
    by_w = st.sweep_closest("zoom", "spec_15", by="width_50")["data"]
    assert by_w["closest"][0]["params"]["travel"] == 2.0 and by_w["candidates"] == 8
    c = st.sweep_compare("zoom", best["closest"][0]["config_id"], "spec_15")["data"]
    assert c["ours_over_peak"][0] == 1.0 and len(c["x"]) == len(c["theirs_over_peak"])
    assert st.sweep_closest("zoom", "fig_20", by="nope")["status"] == "error"
    assert st.sweep_compare("zoom", best["closest"][0]["config_id"], "nope")["status"] == "error"


def test_register_adds_the_six_tools_once(monkeypatch):
    monkeypatch.setattr(tool_registry, "_REGISTRY", list(tool_registry._REGISTRY))     # undone after the test
    monkeypatch.setattr(tool_registry, "_EXTERNAL_TOOLS", list(tool_registry._EXTERNAL_TOOLS))
    # a server an earlier test loaded would be given the tools too
    monkeypatch.delitem(sys.modules, "ray_tracing_shapely.analysis.mcp_server", raising=False)
    st.register()
    names = {t["name"] for t in get_agentic_tools()}
    assert {fn.__name__ for fn, _, _ in st.TOOLS} <= names
    assert st.register() is False


def test_without_a_store_the_tools_say_what_to_call():
    clear_context("sweeps_test")
    out = st.sweep_describe()
    assert out["status"] == "error" and "set_sweep_context" in out["message"]
