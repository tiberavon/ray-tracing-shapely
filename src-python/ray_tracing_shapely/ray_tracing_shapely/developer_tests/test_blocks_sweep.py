"""
Python-specific module: test blocks sweep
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
One input tried at many values (`sweep`)
===============================================================================
- by hand, of a formula: the values, the best, the failures, the warnings;
- in a graph: each result is that of the graph with the value written in, what
  stands on the changed element following it, in the runner, the compiled
  script, an executor's job and an agent's calls alike;
- what cannot be swept is refused when the graph is checked;
- one that would take too long is not started.
===============================================================================
"""

import copy

import pytest

pytest.importorskip("pint")

from ray_tracing_shapely.blocks import BlockTypeError, BlockWarning, call_block, run_block  # noqa: E402
from ray_tracing_shapely.blocks.agentic import block_graph, block_run, clear_values  # noqa: E402
from ray_tracing_shapely.blocks.sweep import values_between  # noqa: E402
from ray_tracing_shapely.graph import GraphEditor, GraphError, GraphRunner, RunnerError, check_graph, compile_script  # noqa: E402


# --- by hand ---------------------------------------------------------------------------------------------------

def _by_hand(formula, first="0 mm", last="4 mm", steps=5, **more):
    from ray_tracing_shapely.blocks.types import amount_parts
    return call_block("sweep", {"change": "a.x", "first": first, "last": last, "steps": steps, "number": 0.0, **more},
                      again=lambda v: {"number": formula(amount_parts(v)[0])})


def test_the_values_are_even_and_written_as_the_ends_are():
    assert values_between("0 mm", "1 mm", 5) == ["0 mm", "0.25 mm", "0.5 mm", "0.75 mm", "1 mm"]
    assert values_between("2deg", "-2 deg", 3) == ["2 deg", "0 deg", "-2 deg"]
    assert values_between(1, 4, 4) == [1, 2, 3, 4] and values_between(1, 2, 3) == [1, 1.5, 2]
    for ends in (("0 mm", "1 deg", 3), ("0 mm", "1", 3), (1, 1, 3), (0, 1, 1), (0, 1, 101)):
        with pytest.raises(BlockTypeError):
            values_between(*ends)


@pytest.mark.parametrize("best_is, at, best", [("most", "3 mm", 9.0), ("least", "1 mm", 5.0)])
def test_the_best_is_the_most_or_the_least(best_is, at, best):
    got = _by_hand({0: 6, 1: 5, 2: 7, 3: 9, 4: 8}.__getitem__, best_is=best_is)
    assert (got["best_at"], got["best"]) == (at, best)
    assert [r["result"] for r in got["runs"]] == [6, 5, 7, 9, 8]
    assert got["picture"].svg.count("<circle") == 5


def test_a_value_that_fails_is_left_out_and_told():
    with pytest.warns(BlockWarning, match="1 of the 5 values of a.x could not be worked out; at 0 mm: float division"):
        got = _by_hand(lambda x: -abs(1 / x - 0.5))
    assert got["best_at"] == "2 mm" and got["runs"][0]["result"] is None
    with pytest.raises(BlockTypeError, match="no value of a.x could be worked out; at 0 mm: "):
        _by_hand(lambda x: 1 / 0)


@pytest.mark.parametrize("formula, says", [(lambda x: x, "at the end of what was tried, 4 mm"), (lambda x: 7.0, "makes no difference")])
def test_a_doubtful_best_is_warned_of(formula, says):
    with pytest.warns(BlockWarning, match=says):
        _by_hand(formula)


def test_it_needs_something_to_watch_and_a_way_to_run():
    given = {"change": "a.x", "first": 0, "last": 1}
    with pytest.raises(BlockTypeError, match="one of them"):
        call_block("sweep", given, again=lambda v: {})
    with pytest.raises(BlockTypeError, match="runs in one"):
        run_block("sweep", {**given, "number": 1.0})
    with pytest.raises(BlockTypeError, match="with its unit"):
        call_block("sweep", {**given, "first": "ten"}, again=lambda v: {})


# --- in a graph ------------------------------------------------------------------------------------------------

def _w(end):
    return {"from": end}


def _graph(**sweep):
    """A CPC lit through its opening over 60 degrees: the share that arrives is its whole angle over that, up to one."""
    axis, entry = _w("axis.axis"), _w("cpc.entry")
    return {"graph_version": 1, "nodes": [
        {"id": "axis", "block": "axis", "inputs": {"direction": [0, -1]}},
        {"id": "cpc", "block": "CPC", "inputs": {"axis": axis, "place": "receiver", "receiver_width": "2 mm",
                                                 "half_angle_deg": "20 deg"}},
        {"id": "light", "block": "Beam", "inputs": {"axis": axis, "from_element": entry, "from_place": "opening",
                                                    "along": "0.01 mm", "emisAngle": "80 deg"}},
        {"id": "cell", "block": "Photodetector", "inputs": {"axis": axis, "from_element": entry, "from_place": "receiver",
                                                            "along": "0.001 mm", "absorbs": True, "name": "cell"}},
        {"id": "setup", "block": "assemble", "inputs": {"entries": [entry, _w("light.entry"), _w("cell.entry")],
                                                        "ray_density": 1}},
        {"id": "traced", "block": "trace", "inputs": {"scene": _w("setup.scene"), "max_rays": 20000}},
        {"id": "reading", "block": "detector_reading", "inputs": {"trace": _w("traced.trace"), "detector": "cell"}},
        {"id": "tried", "block": "sweep", "inputs": {"reading": _w("reading.reading"), "change": "cpc.half_angle_deg",
                                                     "first": "20 deg", "last": "40 deg", "steps": 3, **sweep}}]}


def _node(doc, nid):
    return next(n for n in doc["nodes"] if n["id"] == nid)


def _results(runs):
    return [r["result"] for r in runs]


@pytest.mark.validation
def test_each_run_is_the_graph_with_the_value_written_in():
    doc = _graph()
    runner = GraphRunner(inline_limit_s=None)
    runner.run(doc)
    got = runner.outputs("tried")
    shares = []
    for value in ("20 deg", "30 deg", "40 deg"):
        one = copy.deepcopy(doc)
        _node(one, "cpc")["inputs"]["half_angle_deg"] = value
        one["nodes"].pop()
        fresh = GraphRunner(inline_limit_s=None)
        fresh.run(one)
        shares.append(fresh.outputs("reading")["reading"]["share"])
    assert _results(got["runs"]) == shares
    assert shares == pytest.approx([0.5, 0.75, 1.0], abs=0.04)        # the light stays at the opening, which narrows
    assert got["best_at"] == "40 deg"
    assert runner.outputs("reading")["reading"]["share"] == shares[0]  # what it changed is as it was
    assert "at the end" in runner.warnings["tried"][0]


def test_the_compiled_script_gives_the_same_and_shows_the_runs():
    doc = _graph()
    script = compile_script(doc)
    assert "def _again_tried(value):" in script and "'half_angle_deg': value," in script
    inside = script.split("def _again_tried")[1].split("return")[0]
    assert "call_block('CPC'" in inside and "call_block('axis'" not in inside     # only what the change reaches
    space = {}
    with pytest.warns(BlockWarning, match="at the end"):
        exec(script, space)
    runner = GraphRunner(inline_limit_s=None)
    runner.run(doc)
    assert space["tried"]["runs"] == runner.outputs("tried")["runs"]


def test_an_agent_s_calls_give_the_same():
    doc = _graph()
    clear_values()
    refs = {}
    for node in doc["nodes"][:-1]:
        inputs = {k: ([{"ref": refs[w["from"]]} for w in v] if k == "entries" else
                      {"ref": refs[v["from"]]} if isinstance(v, dict) else v) for k, v in node["inputs"].items()}
        for port, kept in block_run(node["block"], inputs)["data"]["outputs"].items():
            refs[f"{node['id']}.{port}"] = kept["ref"]
    cpc, reading = refs["cpc.entry"], refs["reading.reading"]
    answer = block_run("sweep", {**doc["nodes"][-1]["inputs"], "reading": {"ref": reading}, "change": f"{cpc}.half_angle_deg"})
    assert answer["status"] == "ok" and any("at the end" in w for w in answer["data"]["warnings"])
    runner = GraphRunner(inline_limit_s=None)
    runner.run(doc)
    from ray_tracing_shapely.blocks import agentic
    assert agentic._STORE[answer["data"]["outputs"]["runs"]["ref"]]["live"] == runner.outputs("tried")["runs"]
    again = block_run("sweep", {"change": "nothing.x", "first": 0, "last": 1, "reading": {"ref": reading}})
    assert again["status"] == "error" and "no node 'nothing'" in again["message"]
    clear_values()


def test_the_agent_s_sweep_is_written_as_a_graph(tmp_path):
    clear_values()
    v = block_run("SingletLens", {"radius_front": "50 mm", "radius_back": "-50 mm", "thickness": "5 mm", "semi_diameter": "8 mm",
                                  "name": "lens"})["data"]["outputs"]["entry"]["ref"]
    n = block_run("number_of", {"entry": {"ref": v}, "which": "nothing"})
    assert n["status"] == "error"
    m = block_run("CPC", {"receiver_width": "2 mm", "half_angle_deg": "20 deg", "name": "cpc"})["data"]["outputs"]["entry"]["ref"]
    c = block_run("number_of", {"entry": {"ref": m}, "which": "concentration"})["data"]["outputs"]["number"]["ref"]
    got = block_run("sweep", {"number": {"ref": c}, "change": f"{m}.half_angle_deg", "first": "30 deg", "last": "90 deg", "steps": 2})
    assert got["status"] == "ok", got
    written = block_graph(str(tmp_path / "g.graph.json"), [got["data"]["outputs"]["best"]["ref"]])
    assert written["status"] == "ok"
    assert '"change": "cpc.half_angle_deg"' in (tmp_path / "g.graph.json").read_text()
    clear_values()


@pytest.mark.parametrize("change, says", [
    ({"change": "lens.x"}, "no node 'lens'; write it node.input"), ({"change": "cpc"}, "has no input ''"),
    ({"change": "cpc.width"}, "CPC has no input 'width'"), ({"change": "cpc.axis"}, "is wired"),
    ({"first": "20"}, "tried.first"), ({"last": "2 mm"}, "tried.last"), ({"change": {"from": "reading.reading"}}, "cannot feed"),
])
def test_what_cannot_be_swept_is_refused_before_it_runs(change, says):
    with pytest.raises(GraphError, match=says):
        check_graph(_graph(**change))


def test_a_change_that_leads_nowhere_and_a_sweep_of_a_sweep_are_refused():
    doc = _graph()
    doc["nodes"].append({"id": "other", "block": "CPC", "inputs": {"receiver_width": "2 mm", "half_angle_deg": "20 deg"}})
    _node(doc, "tried")["inputs"]["change"] = "other.half_angle_deg"
    with pytest.raises(GraphError, match="other does not lead to what tried watches"):
        check_graph(doc)
    doc = _graph()
    doc["nodes"].append({"id": "outer", "block": "sweep", "inputs": {"number": _w("tried.best"), "change": "cpc.receiver_width",
                                                                     "first": "1 mm", "last": "2 mm"}})
    with pytest.raises(GraphError, match="works things out again itself"):
        check_graph(doc)


def test_one_that_would_take_too_long_is_not_started_or_goes_to_a_worker():
    from ray_tracing_shapely.flows.executors import InProcessExecutor
    doc = _graph(steps=100)
    runner = GraphRunner(inline_limit_s=60.0)
    runner.seconds = {n["id"]: 0.0 for n in doc["nodes"]}
    runner.run({**doc, "nodes": doc["nodes"][:-1]})
    runner.seconds["traced"] = 1.0
    with pytest.raises(RunnerError, match="sweep would take about"):
        runner.run(doc)
    doc = _graph()
    runner = GraphRunner(executor=InProcessExecutor(), inline_limit_s=30.0)
    runner.run({**doc, "nodes": doc["nodes"][:-1]})
    runner.seconds["traced"] = 100.0
    report = runner.run(doc)
    assert report.nodes["tried"].where != "kernel"
    here = GraphRunner(inline_limit_s=None)
    here.run(doc)
    assert runner.outputs("tried")["runs"] == here.outputs("tried")["runs"]


def test_on_the_canvas_a_node_renamed_is_still_swept_and_a_wrong_one_is_told():
    editor = GraphEditor(_graph())
    editor.handle({"type": "rename", "id": "cpc", "to": "mirror"})
    assert _node(editor.doc, "tried")["inputs"]["change"] == "mirror.half_angle_deg"
    state = editor.handle({"type": "set", "id": "tried", "input": "change", "value": "gone.x"})
    assert any("no node 'gone'" in m for m in state["missing"])
