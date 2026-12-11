"""
Python-specific module: block sweep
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
One input tried at many values, as a block
===============================================================================
    optic --> ... --> trace --> detector_reading --> sweep

`sweep` changes one input of one node, such as ``optic.truncation_deg``, from a
first value to a last, works everything after it out again at each, and tells
where what it watches is best, with a plot of it.

- **What follows the change is followed:** a lamp placed at an element's opening
  stays at it. So a sweep is of the graph, not of the scene it makes.
- **It must be told how to work the graph out again:** ``again``, a function of
  the changed value. A compiled graph's cell has it written out, from the nodes
  between the change and the sweep (`graph.compile`); by hand, it is given to
  `call_block`.
- **A value that cannot be worked out is left out,** and its reason kept.
===============================================================================
"""

from __future__ import annotations

from typing import Any, Callable, Dict, List, Optional, Tuple, Union
from xml.sax.saxutils import escape

from .registry import block
from .types import (AMOUNT, DETECTOR_READING, INTEGER, JSON, NUMBER, PICTURE, TEXT, BlockTypeError, BlockWarning, Choice,
                    Optional_, Picture, amount_parts, block_warnings)

#: The most values one sweep tries.
MOST_STEPS = 100
#: What of a reading is watched, and how a plot says it.
WATCHED = {"share": "share of the scene's light", "arrives": "share of what came in", "power": "power"}

Amount = Union[int, float, str]


def _warn(message: str) -> None:
    import warnings  # noqa: PLC0415
    warnings.warn(f"sweep: {message}", BlockWarning, stacklevel=3)


def values_between(first: Amount, last: Amount, steps: int) -> List[Amount]:
    """The values tried: ``steps`` of them, evenly spaced, both ends included, written as the ends are.

    Raises:
        BlockTypeError: Ends in different units, the same, or too few or too many steps.
    """
    (a, unit), (b, other) = amount_parts(first), amount_parts(last)
    if unit != other:
        raise BlockTypeError(f"sweep: first and last must be in the same unit, got {first!r} and {last!r}")
    if a == b:
        raise BlockTypeError(f"sweep: first and last are both {first!r}: there is nothing between")
    if not 2 <= steps <= MOST_STEPS:
        raise BlockTypeError(f"sweep: steps is from 2 to {MOST_STEPS}, got {steps}")
    out: List[Amount] = []
    for k in range(steps):
        text = f"{a + (b - a) * k / (steps - 1):.10g}"
        out.append(f"{text} {unit}" if unit else int(text) if text.lstrip("-").isdigit() else float(text))
    return out


def _result(got: Dict[str, Any], watch: str) -> float:
    """What is watched, of one run."""
    if got.get("number") is not None:
        return float(got["number"])
    value = got["reading"].get(watch)
    if value is None:
        raise BlockTypeError("no entrance is given to detector_reading, so nothing tells what came in"
                             if watch == "arrives" and "arrives" not in got["reading"] else "there is no light")
    return float(value)


def _plot(points: List[Tuple[float, Optional[float]]], best: int, across: str, up: str) -> Picture:
    """What was found, by the value tried; the best marked, and what failed a cross at the foot."""
    left, top, wide, high = 64, 34, 430, 190
    xs, ys = [x for x, _ in points], [y for _, y in points if y is not None]
    low, most = min(ys), max(ys)
    if most == low:
        low, most = low - 0.5 * (abs(low) or 1.0), most + 0.5 * (abs(most) or 1.0)
    low, most = low - 0.06 * (most - low), most + 0.1 * (most - low)

    def at(x: float, y: float) -> Tuple[float, float]:
        return left + (x - xs[0]) / (xs[-1] - xs[0]) * wide, top + (most - y) / (most - low) * high
    out = []
    for k in range(5):
        y = low + (most - low) * k / 4
        _, v = at(xs[0], y)
        out.append(f'<line x1="{left}" y1="{v:.1f}" x2="{left + wide}" y2="{v:.1f}" stroke="#e4e4e4"/>'
                   f'<text x="{left - 7}" y="{v + 4:.1f}" text-anchor="end">{y:.3g}</text>')
        x = xs[0] + (xs[-1] - xs[0]) * k / 4
        h, _ = at(x, low)
        out.append(f'<text x="{h:.1f}" y="{top + high + 17}" text-anchor="middle">{x:.4g}</text>')
    run: List[str] = []
    for x, y in [*points, (xs[-1], None)]:                # the line breaks where a value failed
        if y is not None:
            run.append("{:.1f},{:.1f}".format(*at(x, y)))
        else:
            if len(run) > 1:
                out.append(f'<polyline points="{" ".join(run)}" fill="none" stroke="#4a7fb5" stroke-width="2"/>')
            run = []
    for k, (x, y) in enumerate(points):
        if y is None:
            h, _ = at(x, low)
            out.append(f'<text x="{h:.1f}" y="{top + high - 3}" text-anchor="middle" fill="#a33">×</text>')
        elif k != best:
            h, v = at(x, y)
            out.append(f'<circle cx="{h:.1f}" cy="{v:.1f}" r="3" fill="#4a7fb5"/>')
    h, v = at(*points[best])
    out.append(f'<circle cx="{h:.1f}" cy="{v:.1f}" r="5.5" fill="#d9731a"/>')
    title = f"best {points[best][1]:.4g}, at {points[best][0]:.6g}"
    return Picture(
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {left + wide + 24} {top + high + 46}" '
        f'width="{left + wide + 24}" height="{top + high + 46}" font-family="sans-serif" font-size="12" fill="#333">'
        f'<rect width="100%" height="100%" fill="white"/><text x="{left}" y="18" font-size="13">{escape(up)}: {title}</text>'
        f'<line x1="{left}" y1="{top + high}" x2="{left + wide}" y2="{top + high}" stroke="#666"/>' + "".join(out)
        + f'<text x="{left + wide / 2}" y="{top + high + 37}" text-anchor="middle">{escape(across)}</text></svg>')


@block(inputs={"change": (TEXT, "the input to change: the node's name, a dot, and the input's, e.g. optic.truncation_deg (an agent "
                                "gives the value's handle: v1.truncation_deg). It must be given there, not wired"),
               "first": (AMOUNT, "the value to start at, as that input is given: with its unit, if it has one"),
               "last": (AMOUNT, "the value to end at"),
               "reading": (Optional_(DETECTOR_READING), "what to watch: a detector's reading"),
               "number": (Optional_(NUMBER), "in place of reading, what to watch: a number, such as evenness's"),
               "steps": (INTEGER, f"how many values are tried, both ends included, up to {MOST_STEPS}; the scene is traced again for "
                                  "each"),
               "watch": (Choice(list(WATCHED)), "what of the reading: share, of all the light in the scene; arrives, of what came in at "
                                                "the reading's entrance; power"),
               "best_is": (Choice(["most", "least"]), "whether the most of it is best, or the least")},
       outputs={"best_at": (TEXT, "the value that is best, of those tried"),
                "best": (NUMBER, "what is watched, there"),
                "runs": (JSON, "each value tried (at), what was found (result), and the reason (error) if it could not be, or the "
                               "warnings"),
                "picture": (PICTURE, "what was found at each value; the best is orange")},
       either=[["reading"], ["number"]], reruns=True)
def sweep(change: str, first: Amount, last: Amount, reading: Optional[Dict[str, Any]] = None, number: Optional[float] = None,
          steps: int = 11, watch: str = "share", best_is: str = "most", *,
          again: Callable[[Amount], Dict[str, Any]]) -> Dict[str, Any]:
    """Try one input at many values, to see what it does and find the best.

    Warns (`BlockWarning`) when the best is at an end, when it makes no difference, and of what the runs warned of.

    Args:
        change: The input changed, ``node.input``; here its name only.
        first, last, steps: The values (`values_between`).
        reading, number: What is watched, as it stands; one of them.
        watch: What of a reading.
        best_is: ``most`` or ``least``.
        again: The watched ``{"reading": ...}`` or ``{"number": ...}`` with the input at a value.

    Returns:
        ``best_at``, ``best``, ``runs`` and ``picture``.

    Raises:
        BlockTypeError: Both or neither of reading and number; values that cannot be made; none that can be worked out.
    """
    if (reading is None) == (number is None):
        raise BlockTypeError("sweep: wire what to watch into reading or into number, one of them")
    tried = values_between(first, last, steps)
    runs: List[Dict[str, Any]] = []
    for value in tried:
        row: Dict[str, Any] = {"at": value, "result": None}
        with block_warnings() as warned:
            try:
                row["result"] = _result(again(value), watch)
            except Exception as exc:  # noqa: BLE001 -- this value's failure, kept; the next is tried
                row["error"] = str(exc)
        if warned:
            row["warnings"] = list(warned)
        runs.append(row)
    found = [k for k, r in enumerate(runs) if r["result"] is not None]
    if not found:
        raise BlockTypeError(f"sweep: no value of {change} could be worked out; at {runs[0]['at']}: {runs[0]['error']}")
    results = [runs[k]["result"] for k in found]
    best = (max if best_is == "most" else min)(found, key=lambda k: runs[k]["result"])
    failed = [r for r in runs if "error" in r]
    if failed:
        _warn(f"{len(failed)} of the {steps} values of {change} could not be worked out; at {failed[0]['at']}: {failed[0]['error']}")
    doubted = [r for r in runs if r.get("warnings")]
    if doubted:
        _warn(f"{len(doubted)} of the {steps} runs warned; at {doubted[0]['at']}: {doubted[0]['warnings'][0]}")
    if max(results) - min(results) <= 1e-9 * max(abs(r) for r in results):
        if len(found) > 1:
            _warn(f"{change} makes no difference to what is watched")
    elif best in (0, len(runs) - 1):
        _warn(f"the best is at the end of what was tried, {runs[best]['at']}: beyond it may be better")
    unit = amount_parts(first)[1]
    picture = _plot([(amount_parts(r["at"])[0], r["result"]) for r in runs], best, f"{change} ({unit})" if unit else change,
                    "what is watched" if number is not None else WATCHED[watch])
    return {"best_at": str(runs[best]["at"]), "best": runs[best]["result"], "runs": runs, "picture": picture}


__all__ = ["MOST_STEPS", "WATCHED", "sweep", "values_between"]
