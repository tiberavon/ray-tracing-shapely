"""
Python-specific module: lens_bricks -- a lens fragment with the property it guarantees, as a block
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
A lens brick as a block
===============================================================================
`brick` makes one brick of the catalogue (`optical_elements.imaging.bricks`):
a lens fragment, the property it guarantees, and that property checked when
it is made. Its arguments are the kind's own, given as one JSON object; the
block refuses an argument the kind does not take, and a brick whose checks do
not all hold, so a brick on a wire always has the property it states. The
catalogue, with each kind's arguments, is `bricks.brick_catalogue()`.

Two generators of lenses whose every curvature follows a surface rule
(`optical_elements.imaging.rule_lenses`):

- `rule_lens`: one layout ("CC S AC AA") with its distances and indices, as
  a lens; each surface's rule checked by its Seidel sums.
- `rule_lens_search`: layouts optimised (distances and indices only), best
  first, the best as a lens. For thousands of layouts, the sweep
  (`rule_search`) sends them in chunks instead.
===============================================================================
"""
from __future__ import annotations

import math
from typing import Any, Dict, List, Optional

from ..optical_elements.imaging import rule_lenses as rl
from ..optical_elements.imaging.bricks import BRICKS, BrickError, lens_terms
from ..optical_elements.imaging.bricks import brick as make_brick
from .registry import block
from .types import INTEGER, JSON, LENS_BRICK, LENS_PRESCRIPTION, TEXT, BlockTypeError, Choice, Optional_


@block(inputs={"kind": (Choice(list(BRICKS)), "which brick: a surface rule placed in a beam (concentric_surface, "
                                              "aplanatic_surface, aplanatic_meniscus, buried_surface, field_lens), "
                                              "an element standing alone (thin_lens, achromat, flattening_meniscus), "
                                              "first-order groups (telephoto, retrofocus, petzval_group) or a whole "
                                              "system (symmetric_pair, cooke_triplet, schmidt_camera, paraboloid, "
                                              "two_mirror)"),
               "arguments": (JSON, "the kind's arguments by name, as bricks.brick_catalogue() lists them: lengths in "
                                   "mm, glasses as model glasses {n, v}, a beam as {y, u, ybar, ubar, medium}")},
       outputs={"brick": (LENS_BRICK, "the fragment, the property it guarantees and that property checked"),
                "lens": (Optional_(LENS_PRESCRIPTION), "the brick as a lens of its own; none for a surface rule, "
                                                       "which needs a beam"),
                "check": (JSON, "what it guarantees, each check (quantity, value, target, tolerance, holds), and "
                                "what it leaves (notes)")})
def brick(kind: str, arguments: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """A lens brick: a fragment with a stated property, the property checked when it is made.

    Raises:
        BlockTypeError: an unknown kind or argument, arguments that make no such brick, or a check that does not
            hold, with the reason.
    """
    try:
        made = make_brick(kind, **dict(arguments or {}))
    except BrickError as exc:
        raise BlockTypeError(f"brick: {exc}") from None
    failed = [c.quantity for c in made.checks if not c.holds]
    if failed:
        raise BlockTypeError(f"brick: the {kind} made from these arguments fails its own checks: {', '.join(failed)}")
    return {"brick": made, "lens": made.lens,
            "check": {"guarantees": made.guarantees, "checks": [c.to_dict() for c in made.checks],
                      "holds": made.holds, "notes": dict(made.notes)}}


#: The Seidel sums each rule leaves at zero.
RULE_ZEROS = {"C": ("S_II", "S_III", "S_V"), "A": ("S_I", "S_II", "S_III")}

_TARGET_TEXT = ("what the lens is for and its limits, as rule_lenses.RuleTarget takes them: focal_length, f_number, "
                "field_angle_deg (mm, degrees), optional primary_um, max_distortion_percent, max_length, "
                "min_back_focus, min_center, min_edge, min_air (mm), index_range [low, high], focus (common, each)")


def _target(target: Dict[str, Any]) -> rl.RuleTarget:
    try:
        return rl.RuleTarget.from_dict(dict(target))
    except (rl.RuleError, TypeError) as exc:
        raise BlockTypeError(f"target: {exc}") from None


def rule_check(text: str, distances: List[float], indices: List[float], target: rl.RuleTarget) -> Dict[str, Any]:
    """Each surface's rule and the Seidel sums it should leave at zero, as a share of the lens's largest sum."""
    lens = rl.rule_lens(text, distances, indices, target)
    terms = lens_terms(lens)
    big = max(abs(v) for t in terms for v in t.as_tuple()) or 1.0
    rules = [r for r in rl._surfaces(text, distances, indices).rules]
    surfaces, worst = [], 0.0
    for k, (t, r) in enumerate(zip(terms, rules), start=1):
        if r in RULE_ZEROS:
            share = max(abs(getattr(t, q)) for q in RULE_ZEROS[r]) / big
            worst = max(worst, share)
            surfaces.append({"surface": k, "rule": r, "zero": list(RULE_ZEROS[r]), "largest_share": share})
    return {"surfaces": surfaces, "worst_share": worst, "holds": worst <= 1e-9}


@block(inputs={"layout": (TEXT, "each element's two rules (CC, CA, AC, AA) and the stop S where it sits, e.g. "
                                "'CC S AC AA'"),
               "distances": (JSON, "each glass's centre thickness, then each air space between two of the layout's "
                                   "tokens, mm, in the layout's order; the lens is then scaled to the focal length"),
               "indices": (JSON, "each element's index (a model glass of one colour)"),
               "target": (JSON, _TARGET_TEXT)},
       outputs={"lens": (LENS_PRESCRIPTION, "the lens, each curvature by its rule, scaled to the focal length, the "
                                            "image at the paraxial focus"),
                "check": (JSON, "each surface's rule and the sums it leaves at zero (as a share of the largest), the "
                                "real-ray RMS spot per field at the best focus and the limits' misses")})
def rule_lens(layout: str, distances: List[float], indices: List[float], target: Dict[str, Any]) -> Dict[str, Any]:
    """A lens whose every curvature follows a surface rule: C concentric about the chief ray, A aplanatic.

    Raises:
        BlockTypeError: a layout that cannot be read, distances or indices not one per place, or rules that give no
            lens, with the reason.
    """
    t = _target(target)
    try:
        lens = rl.rule_lens(layout, distances, indices, t)
        check = rule_check(layout, distances, indices, t)
        built = rl._build(layout, distances, indices, t)
        sp = rl._spot_of(built, t, 6)
    except rl.RuleError as exc:
        raise BlockTypeError(f"rule_lens: {exc}") from None
    check["rms_um"] = [1000.0 * r if math.isfinite(r) else None for r in sp.rms_mm]
    check["misses"] = rl.limit_misses(built, sp, t) if sp.passed else None
    check["rays_pass"] = sp.passed
    return {"lens": lens, "check": check}


@block(inputs={"target": (JSON, _TARGET_TEXT),
               "layouts": (Optional_(JSON), "the layouts to try, e.g. ['S AC', 'CC S AC']; none: every layout of "
                                            "the numbers of elements given"),
               "elements": (Optional_(JSON), "the numbers of elements whose every layout is tried, e.g. [1, 2]"),
               "starts": (INTEGER, "descents per layout, each from one of the best random draws"),
               "draws": (INTEGER, "random draws per layout, the best of which start the descents"),
               "seed": (INTEGER, "the random draws' seed (each layout adds its place in the list)"),
               "focus": (Optional_(Choice(list(rl.FOCUS))), "overrides the target's focus")},
       outputs={"designs": (JSON, "every layout's best lens, best first (those holding every limit first): layout, "
                                  "distances, indices, RMS spot per field, misses"),
                "best": (Optional_(LENS_PRESCRIPTION), "the best lens; none when no layout gave one")})
def rule_lens_search(target: Dict[str, Any], layouts: Optional[List[str]] = None,
                     elements: Optional[List[int]] = None, starts: int = 4, draws: int = 300, seed: int = 0,
                     focus: Optional[str] = None) -> Dict[str, Any]:
    """Layouts of rule lenses, each optimised (distances and indices only; no curvature is a variable), best first.

    Raises:
        BlockTypeError: neither layouts nor elements, or both; a layout that cannot be read; a bad target.
    """
    if (layouts is None) == (elements is None):
        raise BlockTypeError("rule_lens_search: give layouts or elements, not both")
    t = _target(target if focus is None else {**dict(target), "focus": focus})
    try:
        texts = list(layouts) if layouts is not None else [x for n in elements for x in rl.layouts(int(n))]
        for x in texts:
            rl.parse_layout(x)
        found = rl.search(t, layouts_to_try=texts, starts=int(starts), draws=int(draws), seed=int(seed))
    except rl.RuleError as exc:
        raise BlockTypeError(f"rule_lens_search: {exc}") from None
    best = next((d for d in found if d.distances), None)
    return {"designs": [d.to_dict() for d in found], "best": best.lens() if best is not None else None}

