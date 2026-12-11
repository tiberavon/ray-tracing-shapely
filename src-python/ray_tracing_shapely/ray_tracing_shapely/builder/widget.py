"""
Python-specific module: scene builder widget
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
The scene builder in a notebook cell
===============================================================================
``scene_builder(scene=None, path=None)`` shows a `SceneEditor` as an
``anywidget`` widget (the ``widgets`` extra). The page only draws: the SVG
the editor renders, the selection's handles, a palette and a property form.
It sends what the person does as the editor's own messages, and the editor's
new state comes back as ``state``. Hovering and the drag preview are the
page's; the drag itself is applied in Python, on release.

The editor is ``widget.editor``; its scene ``widget.scene``. ``handle(msg)``
applies a message as the page would, so the widget is tested with no browser.
===============================================================================
"""

from __future__ import annotations

from typing import Any, Dict, Optional

from .editor import SceneEditor

_BUILDER_CLASS: Optional[type] = None


def _builder_class() -> type:
    """The widget class, made on first use, so importing this module needs no anywidget."""
    global _BUILDER_CLASS
    if _BUILDER_CLASS is not None:
        return _BUILDER_CLASS
    import anywidget  # noqa: PLC0415
    import traitlets  # noqa: PLC0415

    class SceneBuilder(anywidget.AnyWidget):
        """The scene builder. ``state`` is what the page draws."""

        _esm = _ESM
        _css = _CSS
        state = traitlets.Dict().tag(sync=True)

        def __init__(self, editor: SceneEditor, **kwargs: Any) -> None:
            super().__init__(**kwargs)
            self.editor = editor
            self.on_msg(self._on_msg)
            self.refresh()

        @property
        def scene(self) -> Any:
            return self.editor.scene

        def _on_msg(self, _widget: Any, content: Any, _buffers: Any = None) -> None:
            self.handle(content)

        def handle(self, message: Dict[str, Any]) -> Dict[str, Any]:
            """Apply one message, as the page sends it (`SceneEditor.handle`); the new state."""
            if (message or {}).get("type") == "refresh":
                self.refresh()
                return self.state
            try:
                self.editor.handle(message or {})
            except Exception as exc:                 # noqa: BLE001 -- a fault shown, not a page left frozen
                self.editor.error = f"internal error on {(message or {}).get('type')!r}: {type(exc).__name__}: {exc}"
            self.refresh()
            return self.state

        def refresh(self) -> None:
            from ..flows.widget import find_files  # noqa: PLC0415 -- the server serves this page without flows
            state = self.editor.state()
            state["files"] = find_files("*.scene.json")
            self.state = state

    _BUILDER_CLASS = SceneBuilder
    return SceneBuilder


def scene_builder(scene: Any = None, path: Optional[str] = None, **kwargs: Any) -> Any:
    """A scene builder widget over `scene`, or over the scene file at `path`.

    Keyword arguments go to `SceneEditor` (``width``, ``height``,
    ``quick_max_rays``). Needs the ``widgets`` extra.
    """
    return _builder_class()(SceneEditor(scene, path=path, **kwargs))


_ESM = r"""
const el = (tag, attrs = {}, ...kids) => {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (v !== undefined && v !== null && v !== false) e.setAttribute(k, v === true ? "" : v);
  }
  for (const k of kids.flat(Infinity)) if (k !== null && k !== undefined && k !== false)
    e.append(k instanceof Node ? k : document.createTextNode(String(k)));
  return e;
};
const SVGNS = "http://www.w3.org/2000/svg";
const svgEl = (tag, attrs = {}) => {
  const e = document.createElementNS(SVGNS, tag);
  for (const [k, v] of Object.entries(attrs)) e.setAttribute(k, v);
  return e;
};

// A number as shown: 12 significant digits, so 1e-15 of noise reads as 0.
const shown = (v) => (typeof v === "number" && Number.isFinite(v)) ? Number(v.toPrecision(12)) : v;

// The choices a text parameter's help names, quoted ("spline" or "polyline"); none if fewer than two.
const choicesOf = (spec) => {
  if (spec.type || kindOf(spec.annotation) !== "text" || typeof spec.default !== "string") return null;
  const found = [...new Set([...String(spec.help || "").matchAll(/["']([a-z_]+)["']/g)].map((m) => m[1]))];
  return found.length >= 2 && found.includes(spec.default) ? found : null;
};

// A form field for a property (schema entry) or a recipe parameter; calls done(value).
function field(spec, value, done) {
  const t = spec.type || kindOf(spec.annotation);
  const choices = choicesOf(spec);
  if (choices) {
    const s = el("select", {}, choices.map((c) => el("option", { value: c, selected: c === value }, c)));
    s.addEventListener("change", () => done(s.value)); return s;
  }
  if (t === "boolean") {
    const c = el("input", {type: "checkbox"}); c.checked = !!value;
    c.addEventListener("change", () => done(c.checked)); return c;
  }
  if (t === "dropdown") {
    const s = el("select", {});
    for (const [v, label] of Object.entries(spec.options || {})) {
      const o = el("option", {value: v}, label); if (String(value) === v) o.selected = true; s.append(o);
    }
    s.addEventListener("change", () => { const n = Number(s.value); done(Number.isNaN(n) ? s.value : n); });
    return s;
  }
  if (t === "point") {
    // An unset optional point shows empty, not (0, 0); a pair that is not a position (a range of
    // indices) is labelled from/to.
    const v = value ?? null, isList = Array.isArray(v) || (v === null && !!spec.annotation);
    const at = (i) => v === null ? "" : shown(Array.isArray(v) ? v[i] : (i ? v.y : v.x));
    const xi = el("input", {type: "number", step: "any", value: at(0)});
    const yi = el("input", {type: "number", step: "any", value: at(1)});
    const go = () => { if (xi.value === "" || yi.value === "") return;
      done(isList ? [Number(xi.value), Number(yi.value)] : {x: Number(xi.value), y: Number(yi.value)}); };
    xi.addEventListener("change", go); yi.addEventListener("change", go);
    const [a, b] = /range/.test(spec.name || "") ? ["from", "to"] : ["x", "y"];
    return el("span", {class: "rsb-point"}, a, xi, b, yi);
  }
  if (t === "number") {
    const i = el("input", {type: "number", step: "any", value: shown(value) ?? ""});
    i.addEventListener("change", () => done(i.value === "" ? null : Number(i.value))); return i;
  }
  const i = el("input", {type: "text", value: value === undefined || value === null ? "" :
                         (typeof value === "string" ? value : JSON.stringify(value))});
  i.addEventListener("change", () => { let v = i.value; try { v = JSON.parse(v); } catch (e) {} done(v); });
  return i;
}
function kindOf(annotation) {
  const a = String(annotation || "");
  if (/^(Optional\[)?(float|int)\]?$/.test(a)) return "number";
  if (/^(Optional\[)?bool\]?$/.test(a)) return "boolean";
  if (/Point|Tuple\[float, float\]/.test(a)) return "point";
  return "text";
}

function render({ model, el: root }) {
  const send = (m) => model.send(m);
  const memo = { recipe: null, args: {}, path: null };
  let drag = null;            // the page's own drag: start, current, the svg, the preview element

  const keys = (evt) => ({ ctrl: evt.ctrlKey || evt.metaKey, shift: evt.shiftKey, alt: evt.altKey });

  // The canvas is one element for the widget's life: its listeners and the pointer capture
  // survive every redraw, and during a drag only its drawing is replaced (paint).
  let canvasBox = null, svgHost = null, readout = null, explainBox = null;
  const cur = () => model.get("state");
  const svgOf = () => svgHost && svgHost.querySelector("svg");
  const toSceneWith = (m, evt) => { const svg = svgOf(); const pt = svg.createSVGPoint();
    pt.x = evt.clientX; pt.y = evt.clientY; const p = pt.matrixTransform(m); return { x: p.x, y: -p.y }; };
  const toSceneNow = (evt) => toSceneWith(svgOf().getScreenCTM().inverse(), evt);
  const byUuid = () => Object.fromEntries((cur().objects || []).map((o) => [o.uuid, o]));
  // The point object nearest the pointer within the click extent (10 screen pixels, as Python's
  // hit test): its drawn dot is too small, and the rays leaving it, to be hit by the drawing alone.
  const PICK_PX = 10;
  const SYMMETRY_ROWS = 12;   // the panel's rows, worst first (the state carries more)
  const pickPoint = (s, p) => {
    let best = null, bestD = PICK_PX / s.view.scale;
    for (const o of s.objects || []) {
      if (!o.at) continue;
      const d = Math.hypot(o.at[0] - p.x, o.at[1] - p.y);
      if (d <= bestD) { best = o; bestD = d; }
    }
    return best;
  };
  // In the sculpt mode: the handle nearest the pointer within the click extent.
  const pickHandle = (s, p) => {
    let best = null, bestD = PICK_PX / s.view.scale;
    for (const h of (s.sculpt && s.sculpt.handles) || []) {
      const d = Math.hypot(h.x - p.x, h.y - p.y);
      if (d <= bestD) { best = h; bestD = d; }
    }
    return best;
  };
  // A sculpt drag's move: the pointer's travel along the handle's normal (a point moved), or
  // across it over the shorter chord, in degrees (a tangent turned), scaled down by the fine-drag
  // factor: at full scale one screen pixel is already past the first-order range.
  const sculptDelta = (d, fine) => {
    const h = d.sculpt, tx = d.now.x - d.start.x, ty = d.now.y - d.start.y;
    const [nx, ny] = h.normal;
    if (d.kind === "position") return (tx * nx + ty * ny) * fine;
    return (tx * -ny + ty * nx) / h.chord * (180 / Math.PI) * fine;
  };
  const fmt = (v, n = 3) => (typeof v === "number" && Number.isFinite(v)) ? Number(v.toPrecision(n)) : "—";

  // The scene as a tree: each top-level object, and each designed element with its parts.
  const groups = (s) => {
    const out = [], byName = {};
    for (const o of s.objects || []) {
      const key = o.owner || o.name;
      if (!byName[key]) out.push(byName[key] = { name: key, recipe: o.recipe, type: o.type, parts: [] });
      if (o.owner) byName[key].parts.push(o);
      else Object.assign(byName[key], { recipe: o.recipe, type: o.type });     // the element itself, wherever it comes
    }
    return out;
  };
  const hoverOn = (names) => {
    const svg = svgOf(); if (!svg) return;
    for (const n of svg.querySelectorAll(".rsb-hover")) n.classList.remove("rsb-hover");
    for (const o of cur().objects || [])
      if (names.includes(o.name) || names.includes(o.owner))
        for (const n of svg.querySelectorAll(`[data-uuid="${o.uuid}"]`)) n.classList.add("rsb-hover");
  };

  // A round step (1, 2 or 5 times a power of ten) at least `raw` long.
  const niceStep = (raw) => { const p = 10 ** Math.floor(Math.log10(raw));
    for (const m of [1, 2, 5, 10]) if (m * p >= raw * (1 - 1e-9)) return m * p; return 10 * p; };
  // The drawn grid's spacings: labelled lines about 90 px apart, and four or five finer lines between.
  const spacing = (px) => { const major = niceStep(90 * px), m = Math.round(major / 10 ** Math.floor(Math.log10(major)));
    return { major, minor: major / (m === 2 ? 4 : 5) }; };
  const label = (v) => String(Number(v.toPrecision(10)));
  // Scene units per screen pixel, as the canvas is drawn now (its width, not the editor's nominal one).
  const pixel = (s) => { const svg = svgOf(), w = svg && svg.getBoundingClientRect().width;
    return w ? s.view.viewbox[2] / w : 1 / s.view.scale; };
  const decimals = (px) => Math.max(0, Math.min(12, -Math.floor(Math.log10(px))));

  // The guides, under the scene: a grid at a round spacing (about 90 px between labelled lines), the
  // axes through the origin, the coordinates of the labelled lines along the bottom and left edges,
  // and a scale bar. With snapping on, the snap grid as dots, when they are far enough apart to see.
  function guides(svg, s) {
    if (memo.guides === false) return;
    const [vx, vy, vw, vh] = s.view.viewbox, px = pixel(s);
    const { major, minor } = spacing(px);
    const g = svgEl("g", { class: "rsb-guides" }), lines = svgEl("g", { transform: "scale(1, -1)" });
    const line = (x1, y1, x2, y2, cls) => lines.append(svgEl("line", { x1, y1, x2, y2, class: cls }));
    for (const [step, cls] of [[minor, "rsb-grid-minor"], [major, "rsb-grid-major"]]) {
      if (step / px < 6) continue;
      for (let x = Math.ceil(vx / step) * step; x <= vx + vw; x += step) line(x, vy, x, vy + vh, cls);
      for (let y = Math.ceil(vy / step) * step; y <= vy + vh; y += step) line(vx, y, vx + vw, y, cls);
    }
    if (vx <= 0 && 0 <= vx + vw) line(0, vy, 0, vy + vh, "rsb-axis");
    if (vy <= 0 && 0 <= vy + vh) line(vx, 0, vx + vw, 0, "rsb-axis");
    const gs = s.settings.grid_size;
    if (s.settings.snap_to_grid && gs / px >= 8 && (vw / gs) * (vh / gs) < 4000)
      for (let x = Math.ceil(vx / gs) * gs; x <= vx + vw; x += gs)
        for (let y = Math.ceil(vy / gs) * gs; y <= vy + vh; y += gs)
          lines.append(svgEl("circle", { cx: x, cy: y, r: 1.2 * px, class: "rsb-snap" }));
    g.append(lines);
    const text = (x, y, t, anchor, cls = "rsb-guide-label") => {
      const n = svgEl("text", { x, y, "text-anchor": anchor, "font-size": 10 * px, class: cls }); n.textContent = t; g.append(n); };
    for (let x = Math.ceil(vx / major) * major; x <= vx + vw; x += major)       // svg y is the scene's -y
      if (x - vx > 30 * px && vx + vw - x > 14 * px) text(x, -vy - 4 * px, label(x), "middle");
    for (let y = Math.ceil(vy / major) * major; y <= vy + vh; y += major)
      if (y - vy > 16 * px) text(vx + 4 * px, -y - 3 * px, label(y), "start");
    // the scale bar, bottom right: one labelled spacing
    const bx = vx + vw - 16 * px - major, by = -vy - 22 * px, tick = 4 * px;
    const bar = svgEl("path", { d: `M ${bx} ${by - tick} V ${by} H ${bx + major} V ${by - tick}`, class: "rsb-scalebar" });
    g.append(bar);
    text(bx + major / 2, by - 4 * px, `${label(major)} unit${major === 1 ? "" : "s"}`, "middle", "rsb-guide-label rsb-scalebar-label");
    const bg = svg.querySelector(":scope > rect");
    if (bg) bg.after(g); else svg.prepend(g);
  }

  // An argument's overlay (optical_elements.overlays): lines and points in scene coordinates,
  // y up, each drawn in its style; context first, what the argument sets on top.
  const OVERLAY_ORDER = ["faint", "locus", "guide", "normal", "ray", "key"];
  function drawOverlay(ov, px) {
    const g = svgEl("g", { class: "rsb-explain" });
    const P = ([x, y]) => `${x} ${-y}`;
    const text = ([x, y], t, cls) => {
      const e = svgEl("text", { x: x + 5 * px, y: -y - 5 * px, "font-size": 11 * px, class: `rsb-ex-label ${cls}` });
      e.textContent = t; g.append(e);
    };
    const shapes = [...ov.shapes].sort((a, b) => OVERLAY_ORDER.indexOf(a.style) - OVERLAY_ORDER.indexOf(b.style));
    for (const sh of shapes) {
      const cls = `rsb-ex-${sh.style}`;
      if (sh.kind === "line" && sh.points.length > 1) {
        const pts = sh.points;
        g.append(svgEl("path", { d: "M " + pts.map(P).join(" L "), class: `rsb-ex-line ${cls}` }));
        if (sh.arrow) {
          const [x1, y1] = pts[pts.length - 2], [x2, y2] = pts[pts.length - 1];
          const a = Math.atan2(y2 - y1, x2 - x1), h = 9 * px, w = 0.4;
          const side = (t) => [x2 - h * Math.cos(a + t), y2 - h * Math.sin(a + t)];
          g.append(svgEl("path", { d: `M ${P(side(-w))} L ${P([x2, y2])} L ${P(side(w))} Z`, class: `rsb-ex-head ${cls}` }));
        }
        if (sh.label) {
          const a = pts[0], b = pts[pts.length - 1];
          text(sh.arrow && pts.length > 2 ? a : [(a[0] + b[0]) / 2, (a[1] + b[1]) / 2], sh.label, cls);
        }
      } else if (sh.kind === "point") {
        g.append(svgEl("circle", { cx: sh.at[0], cy: -sh.at[1], r: (sh.style === "faint" ? 2.5 : 3.5) * px,
                                   class: `rsb-ex-point ${cls}` }));
        if (sh.label) text(sh.at, sh.label, cls);
      }
    }
    return g;
  }
  const eyeIcon = (on) => {
    const i = svgEl("svg", { viewBox: "0 0 24 24", width: 16, height: 16, "aria-hidden": "true" });
    i.append(svgEl("path", { d: "M1 12s4-7 11-7 11 7 11 7-4 7-11 7S1 12 1 12z", fill: "none", stroke: "currentColor", "stroke-width": 2 }));
    i.append(svgEl("circle", { cx: 12, cy: 12, r: 3.2, fill: on ? "currentColor" : "none", stroke: "currentColor", "stroke-width": 2 }));
    return i;
  };

  // The pointer's position, and the view's size, in scene units, in the canvas's corner.
  const showPointer = (evt) => {
    const s = cur(); if (!readout || !s || !svgOf()) return;
    const px = pixel(s), d = decimals(px), [, , vw, vh] = s.view.viewbox;
    const view = `view ${label(Number(vw.toPrecision(3)))} × ${label(Number(vh.toPrecision(3)))}`;
    if (!evt) { readout.textContent = view; return; }
    const p = toSceneNow(evt);
    readout.textContent = `x ${p.x.toFixed(d)}  y ${p.y.toFixed(d)} · ${view}`;
  };

  function paint(s) {
    svgHost.innerHTML = s.svg;
    const svg = svgOf();
    if (!svg) return;
    svg.removeAttribute("width"); svg.removeAttribute("height");
    guides(svg, s);
    if (readout && !readout.textContent.startsWith("x ")) showPointer(null);
    // Each object's grip: an invisible copy of what is drawn, its stroke the click extent wide
    // (10 screen pixels each side), above the rays and the labels, so a press near an object
    // takes it rather than panning; a 2 px line or a label over it is no longer a near miss.
    const hits = svgEl("g", { class: "rsb-hits" });
    svg.append(hits);
    const known = byUuid(), toHits = hits.getCTM && hits.getCTM();
    for (const n of svg.querySelectorAll("[data-uuid]")) {
      if (!known[n.getAttribute("data-uuid")] || n.closest(".rsb-hits") || n.parentNode.closest("[data-uuid]")) continue;
      const m = toHits && n.parentNode.getCTM ? toHits.inverse().multiply(n.parentNode.getCTM()) : null;
      const c = n.cloneNode(true);
      c.classList.add("rsb-grip");
      if (m) c.setAttribute("transform", `matrix(${m.a} ${m.b} ${m.c} ${m.d} ${m.e} ${m.f}) ${n.getAttribute("transform") || ""}`);
      hits.append(c);
    }
    const overlay = svgEl("g", { transform: "scale(1, -1)", class: "rsb-overlay" });
    svg.append(overlay);
    const sel = s.selected;
    if (sel) {
      for (const n of svg.querySelectorAll(`[data-uuid="${sel.uuid}"]`)) n.classList.add("rsb-selected");
      for (const h of sel.handles || [])
        overlay.append(svgEl("circle", { cx: h.x, cy: h.y, r: 4 / s.view.scale, class: "rsb-handle" }));
      // a designed element's defining points, marked and named, so its form's numbers have a place
      const explaining = memo.explain && memo.explain.name === sel.name && (sel.overlays || {})[memo.explain.key];
      if ((sel.points || []).length && !explaining) {     // an overlay marks its own points
        const px = pixel(s), marks = svgEl("g", { class: "rsb-defpoints" });
        for (const q of sel.points) {
          const a = 4 * px;
          marks.append(svgEl("path", { d: `M ${q.x - a} ${-q.y - a} L ${q.x + a} ${-q.y + a} M ${q.x - a} ${-q.y + a} L ${q.x + a} ${-q.y - a}`,
                                       class: "rsb-defpoint" }));
          const t = svgEl("text", { x: q.x + 5 * px, y: -q.y - 5 * px, "font-size": 10 * px, class: "rsb-defpoint-label" });
          t.textContent = q.name.toUpperCase(); marks.append(t);
        }
        svg.append(marks);
      }
    }
    // one argument's overlay, asked for by its eye button: what that argument did, on the element
    const ex = sel && memo.explain && memo.explain.name === sel.name && (sel.overlays || {})[memo.explain.key];
    if (explainBox) { explainBox.textContent = ex ? `Showing ${memo.explain.key} (Esc hides it)` : ""; explainBox.hidden = !ex; }
    svg.classList.toggle("rsb-explaining", !!ex);         // the rays faded under it
    if (ex) svg.append(drawOverlay(ex, pixel(s)));
    if (s.sculpt) {
      // the handle dragged (or under the pointer), and its mirror partner, which a drag moves with it
      // unless the drag is a declared break (alt held)
      const active = (drag && drag.sculpt && drag.sculpt.handle_id) || memo.hoverHandle;
      const one = s.sculpt.handles.find((h) => h.handle_id === active);
      const broken = drag && drag.sculpt && !drag.symmetric;
      const partner = one && one.partner && one.partner !== one.handle_id && !broken ? one.partner : null;
      const mate = partner && s.sculpt.handles.find((h) => h.handle_id === partner);
      if (one && mate)
        overlay.append(svgEl("line", { x1: one.x, y1: one.y, x2: mate.x, y2: mate.y, class: "rsb-sculpt-pair-link" }));
      for (const h of s.sculpt.handles) {
        const on = h.handle_id === active, paired = h.handle_id === partner;
        overlay.append(svgEl("circle", { cx: h.x, cy: h.y, r: (on || paired ? 5 : 3) / s.view.scale,
          class: "rsb-handle rsb-sculpt-handle" + (on ? " rsb-sculpt-active" : "") + (paired ? " rsb-sculpt-partner" : ""),
          "data-handle-id": h.handle_id }));
      }
    }
    if (drag && !drag.pan && !drag.sculpt) preview(svg, overlay, s);
  }

  // While an object is built its own rule draws it: the pointer's moves go to Python one at a
  // time, the newest kept, also between the clicks of a polygon.
  let moveBusy = false, moveNext = null;
  const building = () => { const st = cur(); return st && (st.constructing || (drag && st.tool && st.tool.kind === "primitive")); };
  const pushMove = (m) => { moveNext = m; if (!moveBusy) { moveBusy = true; const m2 = moveNext; moveNext = null; send(m2); } };
  model.on("change:state", () => {
    if (!moveBusy) return;
    if (moveNext) { const m2 = moveNext; moveNext = null; send(m2); } else moveBusy = false;
  });

  function canvas() {
    if (canvasBox) return canvasBox;
    const box = canvasBox = el("div", { class: "rsb-canvas" });
    svgHost = el("div", { class: "rsb-svg" });
    readout = el("div", { class: "rsb-readout" });
    explainBox = el("div", { class: "rsb-explain-caption", hidden: true });
    box.append(svgHost, readout, explainBox);
    box.addEventListener("pointerleave", () => { readout.textContent = ""; showPointer(null); });
    box.addEventListener("pointermove", (evt) => {
      if (!svgOf()) return;
      if (!(drag && drag.pan)) showPointer(evt);
      if (drag && drag.pan) {
        const p = toSceneWith(drag.m0, evt), vb = drag.vb;
        drag.dx = p.x - drag.start.x; drag.dy = p.y - drag.start.y;
        svgOf().setAttribute("viewBox", `${vb[0] - drag.dx} ${-(vb[1] + vb[3]) + drag.dy} ${vb[2]} ${vb[3]}`);
        return;
      }
      if (drag && drag.sculpt) {
        drag.now = toSceneNow(evt);
        drag.delta = sculptDelta(drag, cur().sculpt.fine);
        pushMove({ type: "sculpt_preview", handle_id: drag.sculpt.handle_id, kind: drag.kind, delta: drag.delta,
                   symmetric: drag.symmetric });
        return;
      }
      if (cur().sculpt && !drag && !memo.panMode) {     // sculpting: the handle under the pointer, and its partner
        const h = pickHandle(cur(), toSceneNow(evt)), id = h ? h.handle_id : null;
        if (id !== memo.hoverHandle) { memo.hoverHandle = id; redraw(); }
        return;
      }
      if (building()) pushMove({ type: "move", ...toSceneNow(evt), ...keys(evt) });
      if (drag) {
        drag.now = toSceneNow(evt);
        const svg = svgOf(); preview(svg, svg.querySelector(".rsb-overlay"), cur());
        return;
      }
      const hit = !memo.panMode && evt.target.closest && evt.target.closest("[data-uuid]");
      const o = hit && byUuid()[hit.getAttribute("data-uuid")];
      hoverOn(o ? [o.name] : []);
    });
    box.addEventListener("pointerdown", (evt) => {
      if (evt.button !== 0 || !svgOf()) return;
      try { box.setPointerCapture(evt.pointerId); } catch (e) { /* a pointer the browser does not track */ }
      const s = cur(), p = toSceneNow(evt);
      if (s.sculpt && !memo.panMode) {                    // sculpting: a handle, or the view panned
        const h = pickHandle(s, p);
        if (h) { drag = { start: p, now: p, sculpt: h, kind: evt.shiftKey ? "normal" : "position", delta: 0,
                          symmetric: !evt.altKey }; redraw(); return; }
        drag = { start: p, now: p, pan: true, m0: svgOf().getScreenCTM().inverse(), vb: s.view.viewbox, dx: 0, dy: 0 };
        return;
      }
      const axisHit = !memo.panMode && !s.tool && !s.constructing && evt.target.closest
        && evt.target.closest("[data-axis]");
      if (axisHit) { drag = { start: p, now: p, axis: axisHit.getAttribute("data-axis") }; return; }   // a symmetry axis
      const hit = evt.target.closest && evt.target.closest("[data-uuid]");
      let uuid = hit ? hit.getAttribute("data-uuid") : null, o = uuid && byUuid()[uuid];
      if (!o && !s.tool && !s.constructing) {              // a point source is a dot: picked within the click extent
        const near = pickPoint(s, p);
        if (near) { o = near; uuid = near.uuid; }
      }
      drag = { start: p, now: p, uuid };
      if (memo.panMode || (!o && !s.tool && !s.constructing)) {   // the Pan button, or empty canvas: pan the view
        if (memo.panMode) box.classList.add("rsb-grabbing");
        Object.assign(drag, { pan: true, m0: svgOf().getScreenCTM().inverse(), vb: s.view.viewbox, dx: 0, dy: 0 });
        return;
      }
      send({ type: "press", ...p, ...keys(evt), target: o ? o.name : undefined });
    });
    box.addEventListener("pointerup", (evt) => {
      if (!drag || !svgOf()) return;
      const s = cur();
      if (drag.sculpt) {                                // release applies: the edit recorded, the light re-traced
        const d = drag; drag = null; moveNext = null;
        if (d.delta) send({ type: "sculpt_apply", handle_id: d.sculpt.handle_id, kind: d.kind, delta: d.delta,
                            symmetric: d.symmetric });
        else send({ type: "sculpt_preview", clear: true });
        return;
      }
      if (drag.pan) {
        const d = drag; drag = null;
        box.classList.remove("rsb-grabbing");
        if (Math.hypot(d.dx, d.dy) * s.view.scale < 3) { if (!memo.panMode && !s.sculpt) send({ type: "select", name: null }); }
        else send({ type: "view", pan: [-d.dx, -d.dy] });
        return;
      }
      if (drag.axis) {                                  // a symmetry axis dragged: moved on release
        const p = toSceneNow(evt), d = drag; drag = null;
        const dx = p.x - d.start.x, dy = p.y - d.start.y;
        if (Math.hypot(dx, dy) * s.view.scale >= 3) send({ type: "axis_move", name: d.axis, dx, dy });
        return;
      }
      const p = toSceneNow(evt), d = drag; drag = null;
      send({ type: "release", ...p, ...keys(evt) });
      const still = Math.hypot(p.x - d.start.x, p.y - d.start.y) * s.view.scale < 3;
      const o = d.uuid && byUuid()[d.uuid];
      if (still && o && !s.tool && (!s.selected || s.selected.name !== (o.owner || o.name)))
        send({ type: "select", name: o.name });
    });
    box.tabIndex = 0;                                   // Esc leaves the Pan mode
    box.addEventListener("keydown", (evt) => {
      if (evt.key !== "Escape") return;
      if (memo.panMode) { memo.panMode = false; redraw(); } else if (memo.explain) { memo.explain = null; redraw(); }
    });
    box.addEventListener("wheel", (evt) => {
      if (!svgOf()) return;
      evt.preventDefault();
      const p = toSceneNow(evt);
      send({ type: "view", zoom: evt.deltaY < 0 ? 1.15 : 1 / 1.15, x: p.x, y: p.y });
    }, { passive: false });
    return box;
  }

  // The drag preview: the whole object translated, or the handle following the pointer.
  function preview(svg, overlay, s) {
    const st = model.get("state"), info = st.drag;
    for (const n of overlay.querySelectorAll(".rsb-preview")) n.remove();
    if (!drag) return;
    const dx = drag.now.x - drag.start.x, dy = drag.now.y - drag.start.y;
    if (drag.axis) {                                    // the axis's group, translated (it is drawn y up)
      for (const g of svg.querySelectorAll("[data-axis]")) {
        if (g.getAttribute("data-axis") !== drag.axis) continue;
        if (g.dataset.t0 === undefined) g.dataset.t0 = g.getAttribute("transform") || "";
        g.setAttribute("transform", `translate(${dx} ${dy}) ${g.dataset.t0}`);
      }
      return;
    }
    if (st.tool || st.constructing) {
      overlay.append(svgEl("line", { x1: drag.start.x, y1: drag.start.y, x2: drag.now.x, y2: drag.now.y,
                                     class: "rsb-preview rsb-rubber" }));
      return;
    }
    if (!info) return;
    const o = st.objects.find((x) => x.name === info.name);
    if (info.whole && o) {
      const owner = o.owner ? st.objects.filter((x) => x.owner === o.owner || x.name === o.owner) : [o];
      for (const part of owner)
        for (const n of svg.querySelectorAll(`[data-uuid="${part.uuid}"]`)) {
          if (n.dataset.t0 === undefined) n.dataset.t0 = n.getAttribute("transform") || "";
          n.setAttribute("transform", `translate(${dx} ${dy}) ${n.dataset.t0}`);
        }
    } else if (info.point) {
      overlay.append(svgEl("line", { x1: info.point.x, y1: info.point.y, x2: drag.now.x, y2: drag.now.y,
                                     class: "rsb-preview rsb-rubber" }));
      overlay.append(svgEl("circle", { cx: drag.now.x, cy: drag.now.y, r: 5 / s.view.scale,
                                       class: "rsb-preview rsb-handle" }));
    }
  }

  // How each primitive is drawn, for its button's tooltip.
  const HOW = { PointSource: "click where it goes", Beam: "press at one end of the beam, drag to the other",
    SingleRay: "press where the ray starts, drag towards where it goes",
    AngleSource: "press at the source, drag towards its direction", Glass: "click each corner; click the first to close",
    SphericalLens: "press at one end of its axis, drag to the other",
    RoundDetector: "press at its centre, drag to its edge",
    RoundLamp: "press at its centre, drag to its edge" };
  function palette(s) {
    const cur = s.tool && s.tool.name;
    const prims = s.palette.primitives.map((n) =>
      el("button", { class: "rsb-tool" + (cur === n ? " rsb-on" : ""), title: `${n}: ${HOW[n] || "press at one end, drag to the other"}`,
                     onclick: () => { memo.recipe = null; send({ type: "tool", name: cur === n ? null : n }); } }, n));
    const select = el("select", { title: "a designed element: its form opens on the right",
      onchange: (e) => { memo.recipe = e.target.value || null; memo.args = {}; if (memo.recipe && s.tool) send({ type: "tool", name: null }); else redraw(); } },
      el("option", { value: "" }, "Designed element…"),
      s.palette.recipes.map((r) => el("option", { value: r.name, selected: memo.recipe === r.name }, r.name)));
    return [el("div", { class: "rsb-title" }, "Draw"),
      el("div", { class: "rsb-palette" },
        el("button", { class: "rsb-tool" + (!cur ? " rsb-on" : ""), title: "select and move objects",
                       onclick: () => send({ type: "tool", name: null }) }, "Select"), prims),
      el("div", { class: "rsb-title" }, "Add"), select];
  }

  // A designed element's form: its example scaled into the view, each parameter with its unit and
  // help, the ones a design is usually changed by first, the rest under "More".
  function recipeForm(s, r) {
    const value = (p) => memo.args[p.name] !== undefined ? memo.args[p.name] : (p.suggested ?? p.default);
    const row = (p) => el("label", { class: "rsb-param" + (p.required ? " rsb-required" : "") },
      el("span", {}, p.name.replace(/_deg$/, ""), p.unit ? el("span", { class: "rsb-unit" }, ` (${p.unit})`) : null,
         memo.args[p.name] !== undefined ? el("span", { class: "rsb-edited", title: "changed from the suggestion" }, " ●") : null),
      field(p, value(p), (v) => { memo.args[p.name] = v; redraw(); }),
      p.help ? el("span", { class: "rsb-help" }, p.help) : null);
    const hasPosition = r.parameters.some((p) => p.name === "position");
    const main = r.parameters.filter((p) => p.name !== "position" && (p.required || p.suggested !== null && p.suggested !== undefined));
    const more = r.parameters.filter((p) => p.name !== "position" && !main.includes(p));
    const args = () => Object.fromEntries(r.parameters.map((p) => [p.name, value(p)])
      .filter(([, v]) => v !== null && v !== undefined));
    // Placing can take seconds (an SMS design is computed): the buttons say so until the answer.
    const place = (at, evt) => { memo.placing = true;
      const buttons = evt && evt.target.closest(".rsb-row"); if (buttons) buttons.replaceChildren(el("span", { class: "rsb-note" }, "Building…"));
      send({ type: "place", name: r.name, args: args(), at }); };
    const center = () => { const [vx, vy, vw, vh] = s.view.viewbox; return [vx + vw / 2, vy + vh / 2]; };
    return el("div", { class: "rsb-form" },
      el("div", { class: "rsb-title" }, `New ${r.name}`),
      r.summary ? el("div", { class: "rsb-hint" }, r.summary) : null,
      el("div", { class: "rsb-hint rsb-small-note" }, "Starts from a working design scaled to the view. The values you " +
         "have not changed (no ●) follow the view as you zoom and pan."),
      main.map(row),
      more.length ? el("details", {}, el("summary", {}, `More (${more.length})`), more.map(row)) : null,
      el("div", { class: "rsb-row" },
        hasPosition ? [el("button", { class: "rsb-primary", onclick: (e) => place(center(), e) }, "Place in view"),
                       el("button", { title: "then click on the canvas where it goes",
                                      onclick: () => { memo.awaitClick = true; send({ type: "tool", name: r.name, args: args() }); } },
                          "Place by clicking")]
                    : el("button", { class: "rsb-primary", onclick: (e) => place(undefined, e) }, "Place"),
        el("button", { title: "back to the suggestion, scaled to the view as it is now",
                       onclick: () => { memo.args = {}; redraw(); } }, "Reset"),
        el("button", { onclick: () => { memo.recipe = null; memo.args = {}; if (s.tool) send({ type: "tool", name: null }); else redraw(); } }, "Cancel")));
  }

  function tree(s) {
    const open = memo.open || (memo.open = new Set());
    const selected = s.selected && s.selected.name;
    const row = (label, type, name, depth, toggle) => el("div", {
        class: "rsb-node" + (name === selected ? " rsb-on" : ""), style: `padding-left: ${4 + depth * 14}px`,
        title: name, onclick: () => send({ type: "select", name }),
        onmouseenter: () => hoverOn([name]), onmouseleave: () => hoverOn([]) },
      toggle || el("span", { class: "rsb-twisty" }), label, el("span", { class: "rsb-type" }, ` ${type}`));
    const items = groups(s).map((g) => {
      if (!g.parts.length) return row(g.name, g.type, g.name, 0);
      const isOpen = open.has(g.name);
      const twisty = el("span", { class: "rsb-twisty", title: isOpen ? "hide its parts" : "show its parts",
        onclick: (e) => { e.stopPropagation(); isOpen ? open.delete(g.name) : open.add(g.name); redraw(); } },
        isOpen ? "▾" : "▸");
      return [row(g.name, g.recipe || "designed", g.name, 0, twisty),
              isOpen && g.parts.map((p) => row(p.name, p.type, g.name, 1))];
    });
    return el("div", { class: "rsb-tree" }, el("div", { class: "rsb-title" }, "Scene"),
      items.length ? items : el("div", { class: "rsb-hint" }, "No objects yet"));
  }

  function inspector(s) {
    const sel = s.selected;
    if (!sel) {
      if (s.tool) return el("div", { class: "rsb-hint" }, `Placing ${s.tool.name}: ` +
        (s.tool.kind === "recipe" ? "click on the canvas where it goes." : `${HOW[s.tool.name] || "press at one end, drag to the other"}.`),
        el("div", {}, el("button", { onclick: () => send({ type: "tool", name: null }) }, "Cancel")));
      return el("div", { class: "rsb-hint" },
        el("p", {}, "Add an object from the left: a primitive is drawn on the canvas, a designed element has a form."),
        el("p", {}, "Click an object to select it; drag it, or one of its handles, to change it. Shift snaps to directions, " +
                    "ctrl mirrors or copies, alt toggles the snapping."),
        el("p", {}, "Drag the empty canvas to pan; the wheel zooms about the pointer. The pointer's coordinates are in the canvas's corner."),
        axesPanel(s, null));
    }
    const overlays = sel.overlays || {};
    const rows = (sel.properties || sel.parameters || []).map((p) => {
      const key = p.key ?? p.name;
      const ov = overlays[key], on = !!ov && !!memo.explain && memo.explain.name === sel.name && memo.explain.key === key;
      const eye = ov ? el("button", { class: "rsb-eye" + (on ? " rsb-on" : ""), type: "button",
          title: on ? "hide it (Esc)" : "show on the element what this does",
          "aria-pressed": on ? "true" : "false", "aria-label": `show ${key} on the element`,
          onclick: (e) => { e.preventDefault(); memo.explain = on ? null : { name: sel.name, key }; redraw(); } }, eyeIcon(on)) : null;
      return el("label", { class: "rsb-param" + (on ? " rsb-explaining" : "") },
        el("span", { class: "rsb-param-head" },
          el("span", {}, p.label || String(key).replace(/_deg$/, ""), p.unit ? el("span", { class: "rsb-unit" }, ` (${p.unit})`) : null),
          eye),
        field(p, p.value, (v) => send({ type: "set", name: sel.name, key, value: v })),
        on ? el("span", { class: "rsb-help rsb-explain-text" }, ov.caption) : p.help ? el("span", { class: "rsb-help" }, p.help) : null);
    });
    const anyEye = Object.keys(overlays).length > 0;
    const density = s.settings.ray_density;
    const emits = sel.emits === undefined ? null : el("div", { class: "rsb-emits" + (sel.emits ? "" : " rsb-error") },
      sel.emits ? `Emits ${sel.emits} ray${sel.emits === 1 ? "" : "s"} at ray density ${density}.`
                : `Emits no rays at ray density ${density}: a beam emits one per ${Number((1 / density).toPrecision(3))} units of its width.`,
      el("div", { class: "rsb-row" }, "Ray density (all sources):",
        el("button", { title: "halve the ray density", onclick: () => send({ type: "settings", ray_density: density / 2 }) }, "÷2"),
        el("button", { title: "double the ray density", onclick: () => send({ type: "settings", ray_density: density * 2 }) }, "×2"),
        sel.emits ? null : el("button", { title: "ten times the ray density", onclick: () => send({ type: "settings", ray_density: density * 10 }) }, "×10")));
    return el("div", {},
      el("div", { class: "rsb-title" }, `${sel.name}`, el("span", { class: "rsb-type" }, ` ${sel.recipe || sel.type}`)),
      emits,
      anyEye ? el("div", { class: "rsb-hint" }, "The eye by a parameter shows on the element what it does.") : null,
      rows,
      sel.generator_offers ? generatorRow(sel) : null,
      el("button", { class: "rsb-danger", onclick: () => send({ type: "delete", name: sel.name }) }, "Delete"),
      axesPanel(s, sel));
  }

  // The scene's symmetry axes: placed, bound to, and each bound element's decenter and tilt.
  function axesPanel(s, sel) {
    const ax = s.axes, vb = s.view.viewbox;
    const names = ax ? ax.axes.map((a) => a.name) : [];
    let fresh = "axis";
    for (let k = 2; names.includes(fresh); k++) fresh = `axis${k}`;
    const add = el("button", { title: "a vertical symmetry axis through the view's centre: drag it to place it",
      onclick: () => send({ type: "axis_set", name: fresh, point: [vb[0] + vb[2] / 2, vb[1] + vb[3] / 2],
                            direction: [0, 1], generator: "revolve" }) }, "Add axis");
    const bindable = sel && sel.kind === "recipe" && names.length;
    const att = sel && ax && (ax.attached || []).find((a) => a.element === sel.name);
    const offset = (key, label, unit) => el("label", { class: "rsb-param" }, `${label} (${unit})`,
      el("input", { type: "number", step: "any", class: "rsb-small", value: fmt(att[key], 6),
                    onchange: (e) => send({ type: "axis_offsets", element: sel.name, [key]: Number(e.target.value) }) }));
    const attachedRow = att ? el("div", { class: "rsb-axis-attached" },
      el("div", { class: "rsb-hint" }, `${sel.name} is attached to ${att.axis}: dragging it changes its offsets; moving the axis moves it.`),
      offset("along", "along the axis", "scene units"), offset("decenter", "decenter", "scene units"),
      offset("tilt_deg", "tilt", "°"),
      el("button", { title: "leave it where it is, still measured", onclick: () => send({ type: "axis_detach", element: sel.name }) }, "Detach")) : null;
    return el("div", { class: "rsb-axes" },
      el("div", { class: "rsb-title" }, "Symmetry axes"),
      ax ? ax.axes.map((a) => el("div", { class: "rsb-axis-row", "data-axis-name": a.name },
        `${a.name} (${a.generator}) through (${fmt(a.point[0], 3)}, ${fmt(a.point[1], 3)})`,
        el("button", { class: "rsb-small", title: "remove the axis", onclick: () => send({ type: "axis_delete", name: a.name }) }, "×")))
        : el("div", { class: "rsb-hint" }, "None. An axis is reference geometry: elements are bound to it and measured against it; it is not traced."),
      ax && ax.misalignment.length ? ax.misalignment.map((r) => el("div", { class: "rsb-symmetry-row", "data-status": r.status,
          title: r.detail || "" },
        el("span", { class: "rsb-symmetry-dot", style: `background:${r.status === "holds" ? "#2f855a" : r.status === "broken" ? "#c53030" : "#a0aec0"}` }),
        `${r.element} on ${r.axis}: ` + (r.decenter === null ? "unresolved" : `decenter ${fmt(r.decenter, 3)}, tilt ${fmt(r.tilt_deg, 3)}°`))) : null,
      attachedRow,
      el("div", { class: "rsb-row" }, add,
        bindable && !att ? names.map((n) => [
          el("button", { title: `measure ${sel.name} against ${n} where it is (a coaxial constraint)`,
                         onclick: () => send({ type: "axis_bind", element: sel.name, axis: n }) }, `Bind to ${n}`),
          el("button", { title: `place ${sel.name} on ${n}: it follows the axis, and its offsets are numbers`,
                         onclick: () => send({ type: "axis_attach", element: sel.name, axis: n }) }, `Attach to ${n}`)]) : null));
  }

  // How the element's section becomes a solid: declared by the user from what its design offers.
  function generatorRow(sel) {
    const g = sel.generator, offers = sel.generator_offers;
    const label = (o) => o.kind === "revolve" ? `revolve ${o.why || ""}`.trim() : o.kind === "extrude" ? "extrude" : "free";
    const current = g ? offers.findIndex((o) => o.kind === g.kind &&
      (o.kind !== "revolve" || JSON.stringify(o.axis) === JSON.stringify(g.axis))) : -1;
    const declareOffer = (i, length) => {
      if (i < 0) { send({ type: "generator_declare", name: sel.name, generator: null }); return; }
      const o = offers[i];
      if (o.kind === "extrude") send({ type: "generator_declare", name: sel.name, generator: {
        kind: "extrude", plane_axes: o.plane_axes, extrude_axis: o.extrude_axis, length: length || (g && g.length) || 1 } });
      else if (o.kind === "revolve") send({ type: "generator_declare", name: sel.name, generator: { kind: "revolve", axis: o.axis } });
      else send({ type: "generator_declare", name: sel.name, generator: { kind: "free" } });
    };
    const pick = el("select", { title: "how the section becomes a 3D solid (saved with the scene; the profile export reads it)",
                                onchange: (e) => declareOffer(Number(e.target.value)) },
      el("option", { value: -1, selected: current < 0 }, "not declared"),
      offers.map((o, i) => el("option", { value: i, selected: i === current }, label(o))));
    const length = g && g.kind === "extrude" ? el("input", { type: "number", step: "any", class: "rsb-small", value: g.length,
      title: "the extrusion's length (scene units)", onchange: (e) => declareOffer(current, Number(e.target.value)) }) : null;
    return el("label", { class: "rsb-param rsb-generator" }, el("span", { class: "rsb-param-head" }, "3D solid"), pick, length);
  }

  // A folder's subfolders and scene files, for a host with no file dialog: a folder opens, a file
  // fills the path (a double click opens it).
  function browser(s) {
    const b = s.browse; if (!b) return null;
    const sep = b.dir.includes("\\") && !b.dir.includes("/") ? "\\" : "/";
    const join = (name) => b.dir.replace(/[\\/]$/, "") + sep + name;
    const pick = (path) => { memo.path = path; redraw(); };
    return el("div", { class: "rsb-browse" },
      el("div", { class: "rsb-row" }, el("b", {}, b.dir),
        b.parent ? el("button", { onclick: () => send({ type: "browse", dir: b.parent }) }, "↑ Up") : null,
        el("button", { onclick: () => send({ type: "browse", close: true }) }, "Close")),
      el("div", { class: "rsb-browse-list" },
        b.entries.length ? b.entries.map((e) => el("div", {
            class: "rsb-browse-entry" + (e.dir ? " rsb-dir" : e.scene ? " rsb-scene" : "") + (memo.path === join(e.name) ? " rsb-on" : ""),
            title: e.dir ? "open this folder" : "click to choose, double-click to open",
            onclick: () => e.dir ? send({ type: "browse", dir: join(e.name) }) : pick(join(e.name)),
            ondblclick: () => { if (!e.dir) send({ type: "open", path: join(e.name) }); } },
          e.dir ? `${e.name}/` : e.name))
          : el("div", { class: "rsb-hint" }, "No folders or .json files here")));
  }

  // The constraints, worst first, each coloured by its residual over its tolerance (as the drawing).
  const residualColour = (r, tol, atol) => {
    if (r.distance === null || r.angle_deg === null) return "#a0aec0";
    const k = Math.max(r.distance / tol, r.angle_deg / atol);
    const mix = (a, b, t) => "#" + a.map((v, i) => Math.round(v + (b[i] - v) * Math.min(Math.max(t, 0), 1))
      .toString(16).padStart(2, "0")).join("");
    return k <= 1 ? mix([56, 161, 105], [214, 158, 46], k) : mix([214, 158, 46], [197, 48, 48], (k - 1) / 9);
  };
  function symmetryPanel(sy) {
    const shown = sy.entries.slice(0, SYMMETRY_ROWS);
    return el("div", { class: "rsb-symmetry" },
      el("div", { class: "rsb-title" }, `Symmetry: ${sy.holds} hold, ${sy.broken} broken` +
                                        (sy.unresolved ? `, ${sy.unresolved} unresolved` : "")),
      shown.map((r) => el("div", { class: "rsb-symmetry-row", "data-constraint-id": r.id, "data-status": r.status,
                                   title: r.detail || r.id },
        el("span", { class: "rsb-symmetry-dot", style: `background:${residualColour(r, sy.tol, sy.angle_tol_deg)}` }),
        `${r.id.replace(/^[a-z_]+:/, "")}: ${r.status === "unresolved" ? "unresolved" : fmt(r.distance, 2)}` +
        (r.angle_deg ? `, ${fmt(r.angle_deg, 2)}°` : ""))),
      sy.total > shown.length ? el("div", { class: "rsb-hint" }, `${sy.total - shown.length} more hold or are nearer holding`) : null);
  }

  function sculptPanel(s) {
    const sc = s.sculpt, p = sc.preview;
    const num = (value, title, done) => el("input", { type: "number", step: "any", class: "rsb-small", value: fmt(value), title,
                                                       onchange: (e) => done(Number(e.target.value)) });
    const rows = [];
    if (p) rows.push(el("div", { class: "rsb-sculpt-preview" + (p.trusted ? "" : " rsb-error") },
      `${p.handle_id}${p.partner ? " and " + p.partner : ""} ${p.kind === "normal" ? "turned" : "moved"} ${fmt(p.delta)}${p.kind === "normal" ? "°" : ""}: ` +
      `${fmt(p.ratio, 2)} of its span (limit ${fmt(p.limit, 2)})`,
      p.trusted ? null : el("div", {}, "past the first-order range: release to re-trace")));
    if (sc.bundles) rows.push(el("div", { class: "rsb-title" }, "Map A: S spread per bundle"),
      sc.bundles.map((b) => el("div", { class: "rsb-sculpt-row", "data-bundle-id": b.bundle_id },
        `${b.bundle_id}: ${fmt(b.spread)}`,
        p && p.bundles && p.bundles[b.bundle_id] ? ` → ${fmt(p.bundles[b.bundle_id].spread_after)}` : "",
        `, miss ≤ ${fmt(b.max_miss, 2)}`)));
    if (sc.tubes) rows.push(el("div", { class: "rsb-title" }, "Map B: delivered per tube"),
      el("div", { class: "rsb-sculpt-row" }, sc.tubes.map((t) => `${t.tube_id.split("/").pop()} ${fmt(t.delivered_fraction, 3)}`).join(" · ")));
    if (sc.events && sc.events.length) rows.push(el("div", { class: "rsb-title" }, "Events"),
      sc.events.map((e) => el("div", { class: "rsb-sculpt-event", "data-kind": e.kind },
        `${e.kind.replace(/_/g, " ")}${e.tube_id ? " " + e.tube_id : e.bundle_id ? " " + e.bundle_id : ""}: ${e.detail}`)));
    if (s.symmetry) rows.push(symmetryPanel(s.symmetry));
    return el("div", { class: "rsb-sculpt" },
      el("div", { class: "rsb-title" }, `Sculpting ${sc.glass}`),
      el("div", { class: "rsb-hint" }, "Drag a handle along its normal to move its point; shift-drag to turn its tangent. " +
                                        "A handle with a mirror partner moves it too; alt-drag moves it alone (a declared break). " +
                                        "The drag previews at first order; release records the edit and traces again."),
      el("label", { class: "rsb-param" }, "Show",
        (() => { const m = el("select", { onchange: (e) => send({ type: "sculpt_settings", map: e.target.value }) },
          [["A", "Map A (bundles)"], ["B", "Map B (tubes)"], ["both", "both"]].map(([v, t]) => el("option", { value: v, selected: sc.map === v }, t)));
          return m; })()),
      el("label", { class: "rsb-param" }, "Fine drag (move per unit of pointer travel)",
        num(sc.fine, "fine-drag scale", (v) => send({ type: "sculpt_settings", fine: v }))),
      sc.opl_scale ? el("label", { class: "rsb-param" }, "Map A scale (± S)",
        num(sc.opl_scale, "Map A colour scale, kept for the session", (v) => send({ type: "sculpt_settings", opl_scale: v }))) : null,
      rows,
      el("div", { class: "rsb-row" },
        el("button", { disabled: !s.can_undo, onclick: () => send({ type: "sculpt_undo" }) }, "Undo edit"),
        sc.tubes ? el("button", { title: "cut the tubes again on the scene as it is", onclick: () => send({ type: "sculpt_repartition" }) }, "Re-cut tubes") : null,
        el("button", { onclick: () => send({ type: "sculpt_stop" }) }, "Stop sculpting")));
  }

  function toolbar(s) {
    const hosted = s.host === "vscode";              // the host saves and opens the file itself
    const path = hosted ? null : el("input", { type: "text", list: "rsb-files", value: memo.path ?? s.path ?? "scene.scene.json",
                               oninput: (e) => { memo.path = e.target.value; } });
    const sep = () => el("span", { class: "rsb-sep" });
    const checkbox = (checked, title, onchange, text) => { const c = el("input", { type: "checkbox" }); c.checked = checked;
      c.addEventListener("change", () => onchange(c.checked)); return el("label", { title }, c, text); };
    // Snapping turned on with a grid that is too fine or too coarse to see: the grid set to the
    // drawn grid's finer spacing, so what is drawn is what is snapped to.
    const snap = (on) => {
      const px = pixel(s), gs = s.settings.grid_size, [, , vw] = s.view.viewbox, m = { type: "settings", snap_to_grid: on };
      if (on && (gs / px < 8 || gs > vw / 4)) m.grid_size = spacing(px).minor;
      send(m);
    };
    return el("div", { class: "rsb-row rsb-bar" },
      el("button", { disabled: !s.can_undo, onclick: () => send({ type: "undo" }) }, "Undo"),
      el("button", { disabled: !s.can_redo, onclick: () => send({ type: "redo" }) }, "Redo"),
      sep(),
      el("button", { title: "zoom to show every object", onclick: () => send({ type: "view", fit: true }) }, "Fit"),
      el("button", { title: "zoom in", onclick: () => send({ type: "view", zoom: 1.25 }) }, "+"),
      el("button", { title: "zoom out", onclick: () => send({ type: "view", zoom: 0.8 }) }, "−"),
      el("button", { class: memo.panMode ? "rsb-on" : "", title: "drag anywhere on the canvas to move the view (Esc leaves)",
                     onclick: () => { memo.panMode = !memo.panMode; redraw(); } }, "Pan"),
      checkbox(memo.guides !== false, "the grid, the axes, their coordinates and a scale bar", (v) => { memo.guides = v; redraw(); }, " guides"),
      sep(),
      el("label", { title: "how many rays each source emits: a point source 500 × this around it, a beam one per 1/this " +
                           "units of its width (none if it is narrower). It applies to every source." }, "ray density ",
        el("input", { type: "number", step: "any", min: "0", class: "rsb-small", value: s.settings.ray_density,
                      onchange: (e) => { const v = Number(e.target.value); if (v > 0) send({ type: "settings", ray_density: v }); else redraw(); } })),
      checkbox(s.settings.snap_to_grid, "snap points to the grid (alt while dragging does the opposite)", snap, " snap"),
      el("input", { type: "number", step: "any", class: "rsb-small", value: s.settings.grid_size, title: "the snap grid's spacing, in scene units",
                    onchange: (e) => send({ type: "settings", grid_size: Number(e.target.value) }) }),
      sep(),
      s.sculpt ? el("button", { class: "rsb-on", onclick: () => send({ type: "sculpt_stop" }) }, "Sculpting")
        : el("button", { disabled: !(s.selected && s.selected.kind === "recipe"),
                         title: "edit the selected designed glass by its handles, its light in view",
                         onclick: () => send({ type: "sculpt_start", glass: s.selected.name }) }, "Sculpt"),
      !hosted && [sep(), path, el("datalist", { id: "rsb-files" }, (s.files || []).map((f) => el("option", { value: f }))),
        el("button", { class: s.browse ? "rsb-on" : "", title: "choose a file or a folder",
                       onclick: () => send(s.browse ? { type: "browse", close: true } : { type: "browse" }) }, "Browse…"),
        el("button", { title: "open the scene file in the box", onclick: () => send({ type: "open", path: path.value }) }, "Open"),
        el("button", { title: "save the scene to the file in the box", onclick: () => send({ type: "save", path: path.value }) }, "Save"),
        el("button", { title: "Write the scene in the web simulator's format (phydemo.app/ray-optics)",
                       onclick: () => send({ type: "export_web", path: path.value.replace(/(\.scene)?\.json$/, "") + ".web.json" }) },
           "Export (web)")]);
  }

  function redraw() {
    const s = model.get("state");
    if (!s || !s.svg) { root.replaceChildren(el("div", {}, "…")); return; }
    canvas();
    canvasBox.classList.toggle("rsb-panmode", !!memo.panMode);
    paint(s);
    if (drag) {                                        // mid-drag: only the drawing changes,
      const right = drag.sculpt && root.querySelector(".rsb-right");   // and a sculpt drag's numbers
      if (right && s.sculpt) right.replaceChildren(sculptPanel(s));
      return;
    }
    if (memo.placing) {                                // the answer to a place: the form closes unless refused
      memo.placing = false;
      if (!s.error) { memo.recipe = null; memo.args = {}; }
    }
    if (memo.awaitClick && !s.tool) { memo.awaitClick = false; if (!s.error) { memo.recipe = null; memo.args = {}; } }
    const selName = s.selected ? s.selected.name : null;   // an object selected: its properties, not the form
    if (selName !== memo.lastSelected) { if (selName) memo.recipe = null; memo.lastSelected = selName; }
    const status = [s.error && el("span", { class: "rsb-error" }, s.error),
                    el("span", {}, `${s.objects.length} objects · ${s.trace.segments} ray segments`),
                    s.trace.note && el("span", { class: "rsb-note" + (/no rays/.test(s.trace.note) ? " rsb-warn" : "") }, s.trace.note),
                    s.notice && el("span", { class: "rsb-note" }, s.notice),
                    s.path && el("span", { class: "rsb-note" }, s.path)];
    const recipe = !s.sculpt && memo.recipe && s.palette.recipes.find((x) => x.name === memo.recipe);
    root.replaceChildren(el("div", { class: "rsb" + (s.host === "vscode" ? " rsb-vscode" : "") },
      toolbar(s),
      browser(s),
      el("div", { class: "rsb-main" },
        el("div", { class: "rsb-left" }, palette(s), tree(s)),
        canvasBox,
        el("div", { class: "rsb-right" }, s.sculpt ? sculptPanel(s) : recipe ? recipeForm(s, recipe) : inspector(s))),
      el("div", { class: "rsb-status" }, status)));
  }
  model.on("change:state", redraw);
  redraw();
}
export default { render };
export { field, kindOf };
"""

_CSS = r"""
.rsb { font: 13px system-ui, sans-serif; color: #222; display: flex; flex-direction: column; gap: 6px; }
.rsb-row { display: flex; flex-wrap: wrap; gap: 4px; align-items: center; }
.rsb-bar input[type=text] { width: 12em; }
.rsb-bar { font-size: 12px; }
.rsb-bar button { padding: 1px 6px; }
.rsb-small { width: 4.5em; }
.rsb-main { display: grid; grid-template-columns: 13em 1fr 18em; gap: 8px; align-items: start; }
.rsb-left select { width: 100%; }
.rsb-palette { display: grid; grid-template-columns: 1fr 1fr; gap: 3px; margin-bottom: 6px; }
.rsb-tool { text-align: left; font-size: 12px; padding: 2px 4px; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.rsb-on { background: #2b6cb0; color: white; border-color: #2b6cb0; }
.rsb-primary { background: #2b6cb0; color: white; border: 1px solid #2b6cb0; }
.rsb-sep { width: 1px; align-self: stretch; background: #ccc; margin: 0 4px; }
.rsb-canvas { border: 1px solid #ccc; background: white; min-height: 300px; position: relative; }
.rsb-canvas svg { width: 100%; height: auto; display: block; touch-action: none; cursor: crosshair; }
.rsb-readout { position: absolute; right: 4px; top: 3px; font: 11px ui-monospace, monospace; color: #444;
  background: rgba(255, 255, 255, 0.85); padding: 0 4px; pointer-events: none; white-space: pre; }
.rsb-canvas .rsb-guides { pointer-events: none; }
.rsb-grid-minor { stroke: #f0f0f0; stroke-width: 1px; vector-effect: non-scaling-stroke; }
.rsb-grid-major { stroke: #dcdcdc; stroke-width: 1px; vector-effect: non-scaling-stroke; }
.rsb-axis { stroke: #9a9a9a; stroke-width: 1px; vector-effect: non-scaling-stroke; }
.rsb-snap { fill: #90a4c0; }
.rsb-guide-label { fill: #777; font-family: system-ui, sans-serif; }
.rsb-canvas .rsb-defpoints { pointer-events: none; }
.rsb-defpoint { stroke: #c05621; stroke-width: 1.5px; vector-effect: non-scaling-stroke; fill: none; }
.rsb-defpoint-label { fill: #c05621; font-family: system-ui, sans-serif; }
.rsb-scalebar { fill: none; stroke: #333; stroke-width: 1.5px; vector-effect: non-scaling-stroke; }
.rsb-scalebar-label { fill: #333; }
.rsb-form .rsb-param { margin: 6px 0; }
.rsb-unit { font-weight: 400; color: #666; }
.rsb-edited { color: #d69e2e; }
.rsb-help { font-size: 11px; color: #666; font-weight: 400; line-height: 1.3; }
.rsb-small-note { font-size: 11px; margin: 4px 0; }
.rsb-form details { margin: 6px 0; }
.rsb-form summary { cursor: pointer; color: #2b6cb0; }
.rsb-emits { margin: 4px 0 8px; font-size: 12px; }
.rsb-warn { color: #b7791f; }
.rsb-browse { border: 1px solid #ccc; padding: 4px 6px; background: #fafafa; }
.rsb-browse-list { max-height: 12em; overflow-y: auto; column-width: 16em; }
.rsb-browse-entry { cursor: pointer; padding: 1px 4px; border-radius: 3px; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rsb-browse-entry:hover { background: #ebf4ff; }
.rsb-browse-entry.rsb-dir { color: #2b6cb0; }
.rsb-browse-entry.rsb-scene { font-weight: 600; }
.rsb-status .rsb-note.rsb-warn { color: #b7791f; }
.rsb-hint p { margin: 0 0 6px; }
.rsb-canvas.rsb-panmode svg { cursor: grab; }
.rsb-canvas.rsb-panmode.rsb-grabbing svg { cursor: grabbing; }
.rsb-canvas.rsb-panmode .rsb-hover { filter: none; }
.rsb-canvas:focus { outline: none; }
.rsb-canvas .rsb-overlay { pointer-events: none; }   /* handles show where to grab; Python finds the part */
.rsb-canvas .rsb-grip, .rsb-canvas .rsb-grip * { fill: none !important; stroke: transparent !important;
  stroke-width: 20px !important; vector-effect: non-scaling-stroke; pointer-events: stroke; filter: none !important; }
.rsb-canvas .rsb-grip text { pointer-events: none; }
.rsb-canvas #layer-rays, .rsb-canvas #layer-graphic-symb, .rsb-canvas #layer-sculpt { pointer-events: none; }
.rsb-canvas .sculpt-untrusted { opacity: 0.35; }
.rsb-sculpt-handle { fill: white; stroke: #2d3748; }
.rsb-sculpt-active { fill: #d69e2e; }
.rsb-sculpt-partner { fill: #ebf4ff; stroke: #3182ce; }
.rsb-sculpt-pair-link { stroke: #3182ce; stroke-width: 1; stroke-dasharray: 4 3; vector-effect: non-scaling-stroke; }
.rsb-symmetry-row { font-size: 12px; margin: 1px 0; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.rsb-symmetry-dot { display: inline-block; width: 8px; height: 8px; border-radius: 4px; margin-right: 4px; }
.rsb-sculpt-row, .rsb-sculpt-event { font-size: 12px; margin: 2px 0; }
.rsb-sculpt-event { color: #9c4221; }
.rsb-sculpt-preview { margin: 4px 0; }
.rsb-tree { border-top: 1px solid #ddd; margin-top: 8px; padding-top: 4px; max-height: 24em; overflow-y: auto; }
.rsb-node { cursor: pointer; padding: 2px 4px; border-radius: 3px; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; }
.rsb-node:hover { background: #ebf4ff; }
.rsb-twisty { display: inline-block; width: 1em; color: #666; }
.rsb-node.rsb-on .rsb-type, .rsb-node.rsb-on .rsb-twisty { color: inherit; opacity: 0.8; }
.rsb-vscode .rsb-node:hover { background: var(--vscode-list-hoverBackground); }
.rsb-vscode .rsb-node.rsb-on { background: var(--vscode-list-activeSelectionBackground);
  color: var(--vscode-list-activeSelectionForeground); }
.rsb-canvas .rsb-hover { filter: drop-shadow(0 0 2px #2b6cb0); }
.rsb-canvas .rsb-selected { filter: drop-shadow(0 0 3px #d69e2e); }
.rsb-handle { fill: white; stroke: #d69e2e; stroke-width: 0.4; vector-effect: non-scaling-stroke; }
.rsb-rubber { stroke: #2b6cb0; stroke-dasharray: 2 2; fill: none; vector-effect: non-scaling-stroke; }
.rsb-param { display: grid; grid-template-columns: 1fr; gap: 2px; margin: 4px 0; }
.rsb-param-head { display: flex; align-items: center; justify-content: space-between; gap: 4px; }
.rsb-eye { padding: 0 3px; line-height: 0; border: 1px solid transparent; background: none; color: #718096; cursor: pointer; }
.rsb-eye:hover { color: #2b6cb0; border-color: #cbd5e0; }
.rsb-eye.rsb-on { color: #b83280; border-color: #b83280; background: #fff5f7; }
.rsb-param.rsb-explaining { background: #fff5f7; outline: 1px solid #fbb6ce; padding: 2px 4px; }
.rsb-explain-text { color: #702459; }
.rsb-explain-caption { position: absolute; left: 4px; top: 3px; max-width: 70%; padding: 2px 6px;
  font: 12px system-ui, sans-serif; color: #521b41; background: rgba(255, 245, 247, 0.94);
  border: 1px solid #fbb6ce; border-radius: 3px; pointer-events: none; }
.rsb-explain-caption[hidden] { display: none; }
.rsb-canvas .rsb-explain { pointer-events: none; }
.rsb-explaining #layer-rays { opacity: 0.15; }
.rsb-ex-line { fill: none; stroke-width: 1.5px; vector-effect: non-scaling-stroke; }
.rsb-explain path.rsb-ex-head { stroke: none; }
.rsb-ex-point { stroke: #fff; stroke-width: 1px; vector-effect: non-scaling-stroke; }
.rsb-ex-label { font-family: system-ui, sans-serif; font-weight: 600; paint-order: stroke;
  stroke: #fff; stroke-width: 3px; stroke-linejoin: round; vector-effect: non-scaling-stroke; }
.rsb-ex-key { stroke: #b83280; fill: #b83280; } .rsb-ex-line.rsb-ex-key { stroke-width: 2.5px; fill: none; }
.rsb-ex-ray { stroke: #dd6b20; fill: #dd6b20; } .rsb-ex-line.rsb-ex-ray { fill: none; }
.rsb-ex-normal { stroke: #2f855a; fill: #2f855a; } .rsb-ex-line.rsb-ex-normal { fill: none; stroke-dasharray: 4 3; }
.rsb-ex-locus { stroke: #6b46c1; fill: #6b46c1; } .rsb-ex-line.rsb-ex-locus { fill: none; stroke-width: 1.5px; }
.rsb-ex-guide { stroke: #4a5568; fill: #4a5568; } .rsb-ex-line.rsb-ex-guide { fill: none; stroke-dasharray: 5 4; stroke-width: 1px; }
.rsb-ex-faint { stroke: #a0aec0; fill: #a0aec0; } .rsb-ex-line.rsb-ex-faint { fill: none; stroke-width: 0.8px; }
.rsb-ex-point.rsb-ex-faint { stroke: none; fill: #718096; }
.rsb-ex-label.rsb-ex-key, .rsb-ex-label.rsb-ex-ray, .rsb-ex-label.rsb-ex-guide, .rsb-ex-label.rsb-ex-locus,
.rsb-ex-label.rsb-ex-normal, .rsb-ex-label.rsb-ex-faint { stroke: #fff; }
.rsb-param input[type=number], .rsb-param input[type=text] { width: 100%; box-sizing: border-box; }
.rsb-point { display: flex; gap: 3px; align-items: center; }
.rsb-point input { width: 6em !important; }
.rsb-required { font-weight: 600; }
.rsb-recipe { border-top: 1px solid #ddd; padding-top: 4px; }
.rsb-title { font-weight: 600; margin-bottom: 4px; }
.rsb-type { font-weight: 400; color: #666; }
.rsb-hint { color: #555; }
.rsb-danger { color: #a00; margin-top: 6px; }
.rsb-status { display: flex; gap: 12px; color: #555; font-size: 12px; }
.rsb-error { color: #a00; }
.rsb-note { color: #777; }
.rsb-vscode { color: var(--vscode-foreground); }
.rsb-vscode .rsb-hint, .rsb-vscode .rsb-status, .rsb-vscode .rsb-type { color: var(--vscode-descriptionForeground); }
.rsb-vscode .rsb-error { color: var(--vscode-errorForeground); }
.rsb-vscode input, .rsb-vscode select { background: var(--vscode-input-background); color: var(--vscode-input-foreground);
  border: 1px solid var(--vscode-input-border, transparent); }
.rsb-vscode button { background: var(--vscode-button-secondaryBackground); color: var(--vscode-button-secondaryForeground);
  border: none; padding: 3px 8px; }
.rsb-vscode .rsb-on { background: var(--vscode-button-background); color: var(--vscode-button-foreground); }
"""

__all__ = ["scene_builder"]
