"""
Python-specific module: read-only tools an agent uses on sweep stores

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
PYTHON-SPECIFIC MODULE: sweep_tools (flows)
===============================================================================
Six tools over one or more `SweepStore` files, opened read-only, with named
target curves beside them (digitised plots, specifications):

    sweep_describe()                          the stores: parameters and their values, metrics, curves, targets
    sweep_query(store, sql)                   a read-only SELECT on a store's tables
    sweep_table(store, params, metrics, ...)  one row a configuration, filtered by parameter values
    sweep_trend(store, metric, vary, fixed)   one metric along one parameter, the others fixed
    sweep_compare(store, config_id, target)   one configuration's curve against a target, each over its peak
    sweep_closest(store, target, fixed)       the configurations closest to a target, by shape or by width

`set_sweep_context` opens the stores and keeps them, the targets and a note
for each store, in the agent registry under ``"flows.sweeps"``; `register()`
adds the tools to the core's lists, called explicitly before the MCP server
starts, never at import. Every tool answers ``{"status": "ok", "data": ...}``
or ``{"status": "error", "message": ...}`` and never raises.

A curve's half-width at a level is the largest angle at which the curve is
still at that fraction of its peak, interpolated between samples: on a beam
whose curve runs from the axis outwards, half its full width there.
===============================================================================
"""

from __future__ import annotations

import json
import math
import sqlite3
from pathlib import Path
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

import numpy as np

#: The registry key the stores are kept under.
KEY = "flows.sweeps"
#: Rows a query or table returns at most.
MAX_ROWS = 200
#: Values listed per parameter in the description.
MAX_VALUES = 40
#: The curve the tools read when none is named.
DEFAULT_CURVE = "irradiance_mw_cm2_1m"

_MISSING = "no sweep store is loaded: call set_sweep_context(stores) first (in the kernel)"


def _ok(data: Any) -> Dict[str, Any]:
    return {"status": "ok", "data": data}


def _error(message: str) -> Dict[str, str]:
    return {"status": "error", "message": message}


def _num(v: Any) -> Any:
    if isinstance(v, float):
        return None if math.isnan(v) else round(v, 6)
    return v


def half_width(xs: Sequence[float], ys: Sequence[float], level: float = 0.5) -> float:
    """The largest x at which the curve is still at ``level`` of its peak, interpolated (nan if none)."""
    x, y = np.asarray(xs, float), np.asarray(ys, float)
    ok = np.isfinite(y)
    x, y = x[ok], y[ok]
    if y.size == 0 or y.max() <= 0:
        return float("nan")
    lv = level * y.max()
    above = np.nonzero(y >= lv)[0]
    k = int(above[-1])
    if k == y.size - 1:
        return float(x[k])
    x0, x1, y0, y1 = x[k], x[k + 1], y[k], y[k + 1]
    return float(x0 + (x1 - x0) * (y0 - lv) / (y0 - y1)) if y0 != y1 else float(x0)


def shape_rms(xs: Sequence[float], ys: Sequence[float], ref_xs: Sequence[float], ref_ys: Sequence[float],
              to_x: Optional[float] = None) -> float:
    """The rms difference of two curves, each over its own peak, at the reference's x (within the first's range)."""
    x, y = np.asarray(xs, float), np.asarray(ys, float)
    rx, ry = np.asarray(ref_xs, float), np.asarray(ref_ys, float)
    keep = (rx >= x[0]) & (rx <= x[-1]) & np.isfinite(ry)
    if to_x is not None:
        keep &= rx <= to_x
    if not keep.any() or y.max() <= 0 or np.nanmax(ry) <= 0:
        return float("nan")
    ours = np.interp(rx[keep], x, y) / y.max()
    return float(np.sqrt(np.mean((ours - ry[keep] / np.nanmax(ry)) ** 2)))


class _Store:
    """One store, read-only."""

    def __init__(self, path: Path, note: str = "") -> None:
        self.path = Path(path)
        if not self.path.is_file():
            raise FileNotFoundError(f"no sweep store at {self.path}")
        self.conn = sqlite3.connect(f"file:{self.path.as_posix()}?mode=ro", uri=True, check_same_thread=False)
        self.note = note

    def rows(self, sql: str, params: tuple = ()) -> List[Dict[str, Any]]:
        cur = self.conn.execute(sql, params)
        names = [d[0] for d in cur.description]
        return [dict(zip(names, r, strict=True)) for r in cur.fetchall()]

    def ids(self) -> List[str]:
        return [r[0] for r in self.conn.execute("SELECT config_id FROM configs ORDER BY rowid")]

    def params(self, cid: str) -> Dict[str, Any]:
        row = self.conn.execute("SELECT params_json FROM configs WHERE config_id = ?", (cid,)).fetchone()
        return {} if row is None else json.loads(row[0])

    def metrics(self, cid: str) -> Dict[str, Any]:
        return {r[0]: r[1] for r in self.conn.execute("SELECT name, value FROM metrics WHERE config_id = ?", (cid,))}

    def curve(self, cid: str, name: str) -> Tuple[List[float], List[float]]:
        rows = self.conn.execute("SELECT x, y FROM curves WHERE config_id = ? AND curve = ? ORDER BY rowid",
                                 (cid, name)).fetchall()
        return [r[0] for r in rows], [r[1] for r in rows]

    def targets(self) -> Dict[str, Tuple[List[float], List[float]]]:
        out: Dict[str, Tuple[List[float], List[float]]] = {}
        for name, x, y in self.conn.execute("SELECT name, x, y FROM targets ORDER BY rowid"):
            out.setdefault(name, ([], []))
            out[name][0].append(x)
            out[name][1].append(y)
        return out

    def close(self) -> None:
        self.conn.close()


def set_sweep_context(stores: Mapping[str, Any], *, targets: Optional[Mapping[str, Tuple[Sequence[float],
                      Sequence[float]]]] = None, notes: Optional[Mapping[str, str]] = None,
                      context_name: Optional[str] = None) -> None:
    """Open the stores read-only and keep them for the tools.

    Args:
        stores: ``{name: path}``; the tools take the name.
        targets: Named curves ``{name: (xs, ys)}`` (x from the axis outwards), beside each store's own.
        notes: What each store holds, in a sentence or two, for `sweep_describe`.
        context_name: The agent context to keep them in, made active; None: the active one.
    """
    from ..analysis.agentic_tools import set_active_context, set_extension_context

    opened = {name: _Store(Path(p), (notes or {}).get(name, "")) for name, p in stores.items()}
    tg = {k: ([float(x) for x in v[0]], [float(y) for y in v[1]]) for k, v in (targets or {}).items()}
    set_extension_context(KEY, {"stores": opened, "targets": tg}, context_name=context_name)
    if context_name is not None:
        set_active_context(context_name)


def _ctx() -> Dict[str, Any]:
    from ..analysis.agentic_tools import get_extension_context

    return get_extension_context(KEY, _MISSING)


def _store(name: str) -> _Store:
    stores = _ctx()["stores"]
    if name not in stores:
        raise KeyError(f"no store {name!r}; loaded: {sorted(stores)}")
    return stores[name]


def _target(st: _Store, name: str) -> Tuple[List[float], List[float]]:
    tg = _ctx()["targets"]
    if name in tg:
        return tg[name]
    own = st.targets()
    if name in own:
        return own[name]
    raise KeyError(f"no target {name!r}; known: {sorted(tg) + sorted(own)}")


def _matches(p: Mapping[str, Any], fixed: Optional[Mapping[str, Any]]) -> bool:
    for k, v in (fixed or {}).items():
        pv = p.get(k)
        if isinstance(v, (int, float)) and isinstance(pv, (int, float)):
            if abs(float(pv) - float(v)) > 1e-9 * max(1.0, abs(float(v))):
                return False
        elif pv != v:
            return False
    return True


def sweep_describe() -> Dict[str, Any]:
    """The loaded stores and targets."""
    try:
        ctx = _ctx()
        out = {}
        for name, st in ctx["stores"].items():
            values: Dict[str, set] = {}
            for cid in st.ids():
                for k, v in st.params(cid).items():
                    values.setdefault(k, set()).add(json.dumps(v) if isinstance(v, (list, dict)) else v)
            params = {k: sorted(v, key=lambda x: (isinstance(x, str), x))[:MAX_VALUES] for k, v in values.items()}
            out[name] = {
                "note": st.note, "configurations": len(st.ids()), "parameters": params,
                "metrics": [r[0] for r in st.conn.execute("SELECT DISTINCT name FROM metrics ORDER BY name")],
                "curves": [r[0] for r in st.conn.execute("SELECT DISTINCT curve FROM curves ORDER BY curve")],
                "targets_in_store": sorted(st.targets()),
                "tables": {"configs": "config_id, params_json, run_id, run_dir, executor, chunks, cost_usd_est, "
                                      "wall_s, commits, stored_at",
                           "params": "config_id, name, value", "metrics": "config_id, name, value",
                           "curves": "config_id, curve, x, y", "targets": "name, x, y"}}
        return _ok({"stores": out, "targets": sorted(ctx["targets"])})
    except Exception as e:  # noqa: BLE001 -- the envelope carries it
        return _error(str(e))


def sweep_query(store: str, sql: str, max_rows: int = MAX_ROWS) -> Dict[str, Any]:
    """A read-only SELECT (or WITH ... SELECT) on one store."""
    try:
        if not sql.lstrip().lower().startswith(("select", "with")):
            return _error("only SELECT queries are run")
        rows = _store(store).rows(sql)
        n = max(1, min(int(max_rows), MAX_ROWS))
        return _ok({"rows": [{k: _num(v) for k, v in r.items()} for r in rows[:n]], "total": len(rows),
                    "truncated": len(rows) > n})
    except Exception as e:  # noqa: BLE001
        return _error(str(e))


def sweep_table(store: str, params: Sequence[str] = (), metrics: Sequence[str] = (),
                fixed: Optional[Mapping[str, Any]] = None, sort_by: Optional[str] = None,
                max_rows: int = MAX_ROWS) -> Dict[str, Any]:
    """One row a configuration whose parameters equal ``fixed``: its id, the named parameters and metrics."""
    try:
        st = _store(store)
        rows = []
        for cid in st.ids():
            p = st.params(cid)
            if not _matches(p, fixed):
                continue
            m = st.metrics(cid)
            rows.append({"config_id": cid, **{k: p.get(k) for k in params}, **{k: _num(m.get(k)) for k in metrics}})
        if sort_by:
            rows.sort(key=lambda r: (r.get(sort_by) is None, r.get(sort_by) if r.get(sort_by) is not None else 0))
        n = max(1, min(int(max_rows), MAX_ROWS))
        return _ok({"rows": rows[:n], "total": len(rows), "truncated": len(rows) > n})
    except Exception as e:  # noqa: BLE001
        return _error(str(e))


def sweep_trend(store: str, metric: str, vary: str, fixed: Optional[Mapping[str, Any]] = None) -> Dict[str, Any]:
    """``metric`` along parameter ``vary``, over the configurations whose other parameters equal ``fixed``;
    with each step's change, and the steps in which the metric moves least."""
    try:
        st = _store(store)
        pts = []
        for cid in st.ids():
            p = st.params(cid)
            if vary not in p or not _matches(p, fixed):
                continue
            v = st.metrics(cid).get(metric)
            if v is not None:
                pts.append((float(p[vary]), float(v), cid))
        if not pts:
            return _error(f"no configuration has {vary!r} and {metric!r} with {dict(fixed or {})}")
        pts.sort()
        steps = [{"from": a[0], "to": b[0], "change": b[1] - a[1],
                  "per_unit": (b[1] - a[1]) / (b[0] - a[0]) if b[0] != a[0] else None}
                 for a, b in zip(pts, pts[1:], strict=False)]
        span = pts[-1][1] - pts[0][1]
        return _ok({"points": [{vary: x, metric: _num(y), "config_id": c} for x, y, c in pts],
                    "steps": [{k: _num(v) for k, v in s.items()} for s in steps],
                    "range": [_num(pts[0][1]), _num(pts[-1][1])], "span": _num(span),
                    "flattest_steps": sorted(({k: _num(v) for k, v in s.items()} for s in steps),
                                             key=lambda s: abs(s["change"]))[:3]})
    except Exception as e:  # noqa: BLE001
        return _error(str(e))


def _widths(xs: Sequence[float], ys: Sequence[float]) -> Dict[str, float]:
    return {"half_width_50": _num(half_width(xs, ys, 0.5)), "half_width_10": _num(half_width(xs, ys, 0.1))}


def sweep_compare(store: str, config_id: str, target: str, curve: str = DEFAULT_CURVE,
                  to_x: Optional[float] = None, step: float = 1.0) -> Dict[str, Any]:
    """One configuration's curve against a target: the shape rms (each over its own peak, at the target's x),
    both half-widths at 50 % and 10 % of the peak, both peaks, and both curves over their peaks every ``step``."""
    try:
        st = _store(store)
        xs, ys = st.curve(config_id, curve)
        if not xs:
            return _error(f"configuration {config_id!r} has no curve {curve!r} in {store!r}")
        tx, ty = _target(st, target)
        hi = min(xs[-1], tx[-1]) if to_x is None else min(to_x, xs[-1], tx[-1])
        grid = np.arange(0.0, hi + 1e-9, float(step))
        ym, tm = max(ys), np.nanmax(ty)
        return _ok({"config_id": config_id, "params": st.params(config_id), "target": target,
                    "shape_rms": _num(shape_rms(xs, ys, tx, ty, to_x)),
                    "ours": {**_widths(xs, ys), "peak": _num(ym)}, "theirs": {**_widths(tx, ty), "peak": _num(float(tm))},
                    "x": [round(float(g), 4) for g in grid],
                    "ours_over_peak": [round(float(v), 4) for v in np.interp(grid, xs, ys) / ym],
                    "theirs_over_peak": [round(float(v), 4) for v in np.interp(grid, tx, ty) / tm]})
    except Exception as e:  # noqa: BLE001
        return _error(str(e))


def sweep_closest(store: str, target: str, fixed: Optional[Mapping[str, Any]] = None, by: str = "shape_rms",
                  curve: str = DEFAULT_CURVE, top_n: int = 5, to_x: Optional[float] = None) -> Dict[str, Any]:
    """The configurations closest to a target, among those whose parameters equal ``fixed``: by the shape rms,
    or by the error of the half-width at 50 % (``"width_50"``) or at 10 % (``"width_10"``)."""
    try:
        if by not in ("shape_rms", "width_50", "width_10"):
            return _error("by is one of shape_rms, width_50, width_10")
        st = _store(store)
        tx, ty = _target(st, target)
        tw = {"width_50": half_width(tx, ty, 0.5), "width_10": half_width(tx, ty, 0.1)}
        rows = []
        for cid in st.ids():
            p = st.params(cid)
            if not _matches(p, fixed):
                continue
            xs, ys = st.curve(cid, curve)
            if not xs:
                continue
            w50, w10 = half_width(xs, ys, 0.5), half_width(xs, ys, 0.1)
            rows.append({"config_id": cid, "params": p, "shape_rms": shape_rms(xs, ys, tx, ty, to_x),
                         "half_width_50": w50, "half_width_10": w10,
                         "width_50": abs(w50 - tw["width_50"]), "width_10": abs(w10 - tw["width_10"])})
        rows = [r for r in rows if not math.isnan(r[by])]
        rows.sort(key=lambda r: r[by])
        return _ok({"target": target, "target_half_width_50": _num(tw["width_50"]),
                    "target_half_width_10": _num(tw["width_10"]), "by": by, "candidates": len(rows),
                    "closest": [{k: (_num(v) if k != "params" else v) for k, v in r.items()}
                                for r in rows[:max(1, int(top_n))]]})
    except Exception as e:  # noqa: BLE001
        return _error(str(e))


_STORE = {"type": "string", "description": "The store's name, as sweep_describe lists it."}
_FIXED = {"type": "object", "description": "Parameter values the configurations must have, e.g. {'source': 'disc'}."}

TOOLS = [
    (sweep_describe, ("Start here. The loaded sweep stores: what each holds, its parameters and their values, its "
                      "metrics, curves and tables; and the named target curves."),
     {"type": "object", "properties": {}, "required": []}),
    (sweep_query, ("A read-only SQL SELECT on one store (tables configs, params, metrics, curves, targets; "
                   "sweep_describe gives their columns). Rows capped at 200."),
     {"type": "object", "properties": {"store": _STORE, "sql": {"type": "string"},
                                       "max_rows": {"type": "integer", "default": MAX_ROWS}},
      "required": ["store", "sql"]}),
    (sweep_table, ("One row a configuration whose parameters equal 'fixed': its id, the named parameters and "
                   "metrics, optionally sorted by one of them."),
     {"type": "object", "properties": {"store": _STORE, "params": {"type": "array", "items": {"type": "string"}},
                                       "metrics": {"type": "array", "items": {"type": "string"}}, "fixed": _FIXED,
                                       "sort_by": {"type": "string"},
                                       "max_rows": {"type": "integer", "default": MAX_ROWS}},
      "required": ["store"]}),
    (sweep_trend, ("One metric along one parameter (e.g. fwhm_deg along travel), the other parameters fixed: the "
                   "points, each step's change, and the flattest steps (where the metric hardly moves)."),
     {"type": "object", "properties": {"store": _STORE, "metric": {"type": "string"}, "vary": {"type": "string"},
                                       "fixed": _FIXED}, "required": ["store", "metric", "vary"]}),
    (sweep_compare, ("One configuration's curve against a named target: the shape rms with each curve over its "
                     "own peak, both half-widths at 50 % and 10 % of the peak, both peaks, and both curves over "
                     "their peaks every 'step'."),
     {"type": "object", "properties": {"store": _STORE, "config_id": {"type": "string"},
                                       "target": {"type": "string"}, "curve": {"type": "string"},
                                       "to_x": {"type": "number"}, "step": {"type": "number", "default": 1.0}},
      "required": ["store", "config_id", "target"]}),
    (sweep_closest, ("The configurations closest to a named target, among those whose parameters equal 'fixed': "
                     "by shape rms, or by the error of the half-width at 50 % ('width_50') or 10 % ('width_10')."),
     {"type": "object", "properties": {"store": _STORE, "target": {"type": "string"}, "fixed": _FIXED,
                                       "by": {"type": "string", "enum": ["shape_rms", "width_50", "width_10"]},
                                       "curve": {"type": "string"}, "top_n": {"type": "integer", "default": 5},
                                       "to_x": {"type": "number"}}, "required": ["store", "target"]}),
]


def register() -> bool:
    """Add the six tools to the core's tool lists, once; before the MCP server starts. True if added now."""
    from ..analysis.tool_registry import get_agentic_tools, register_tool

    present = {t["name"] for t in get_agentic_tools()}
    if all(fn.__name__ in present for fn, _, _ in TOOLS):
        return False
    for fn, description, schema in TOOLS:
        if fn.__name__ not in present:
            register_tool(fn, description, schema, module="ray_tracing_shapely.flows.sweep_tools")
    return True


__all__ = ["KEY", "TOOLS", "half_width", "register", "set_sweep_context", "shape_rms", "sweep_closest",
           "sweep_compare", "sweep_describe", "sweep_query", "sweep_table", "sweep_trend"]
