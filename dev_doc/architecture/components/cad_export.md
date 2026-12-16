# `cad_export`

A part's drawing spec (`drawing.json`, from `manufacturability`) turned into
what a toolmaker works from: the exact solid and its STEP file, and the
FreeCAD document and drawing built from the same spec.

Shipped as its own distribution, `ray-tracing-shapely-cad` (import
`ray_tracing_shapely_cad`). It depends on the core, which it uses to read and
check the spec and the profile, and on OCP (`cadquery-ocp-novtk`), the
OpenCASCADE bindings. The `novtk` build is used so that it does not pin a VTK
that conflicts with the scene bridge's. FreeCAD is not imported: its scripts
run under FreeCAD's own interpreter.

## What it is for, and what it is not

A moulded optical part whose faces are the profile's curves, revolved or
extruded, built exactly and measured against those curves before anything is
written.

It does not:
- **judge whether the part can be moulded:** that is the review in
  `manufacturability` (`C-DRW-04`), which travels with the spec;
- **make the STEP in FreeCAD:** OCP builds and checks the solid and writes
  the STEP; the FreeCAD document is a reference, and the STEP and the drawing
  govern;
- **build parts at an azimuth, or free generators other than two height-field
  faces and their outline:** these are refused. A free-form part has no
  FreeCAD document or drawing yet: its STEP is its CAD model.

## Concepts this component realises

- **`KD1`** — the part goes to the moulder with its tolerances, the sources
  of its numbers, and the measurements that show the solid is the design.
- **`KC2`** — the solid keeps what it was built from: `part.check.json`
  names the drawing's SHA-256, and the STEP's.

## Modules

- **`solid`**:
  - `build_solid(drawing, profile)` builds the solid from the profile's spans
    (`C-DRW-01`): segments, arcs, a spline span's own Bézier pieces, rational
    quadratic pieces for a conic, and an interpolated curve for an asphere.
    A revolve profile is closed along the axis and revolved; an extrude
    profile is closed and swept along z.
  - `check_solid` measures each span against the solid's faces, at three
    azimuths or three positions along the extrusion.
  - `write_step` writes AP242.
  - `build_part(drawing_path, out_dir)` does all three and writes
    `part.check.json` beside `part.step`.
  - `sketch_of(build)` writes the section's edges as plain data: each edge
    as OpenCascade built it.
- **`blocks`**: the graph block `step_file`, found by the core through the
  entry point `ray_tracing_shapely.blocks` (the core never names this
  package, `C-DRW-08`). It takes a scene and a glass's name, extrudes the
  glass by a length or revolves it about its axis, builds the solid with
  `build_solid`, checks it with `check_solid` (`C-DRW-01`: a solid that
  misses its section is refused, no file written) and writes the STEP. It
  outputs the file, the volume and the worst distance. It needs no
  drawing spec, so it also writes a glass whose material the spec does
  not know yet (an optical glass, stream 43).
- **`freeform`**: a free-form part (the core's `freeform_profile`).
  `build_freeform_solid` makes each face's NURBS net an exact B-spline
  surface, sweeps the outline along z and cuts it by both faces.
  `check_freeform` measures `C-DRW-01` in 3D, on a grid inside the outline.
  `build_part` uses them for such a part.
- **`document`**:
  - `build_document(drawing_path)` runs FreeCAD's own interpreter on
    `freecad/make_document.py`, which makes a PartDesign Body. FreeCAD's
    solid is read back and checked against the STEP's (`C-DRW-09`).
    `part.FCStd` is written only when that check holds.
  - `freecad_command` finds FreeCAD (`RTS_FREECAD`, or `freecadcmd` on the
    PATH).
- **`drawing`**:
  - `build_drawing(drawing_path, page=)` runs `freecad/make_drawing.py` on
    the checked document. The script adds a TechDraw page with the views, the
    dimensions found from the design (`dimensions`), the datums (`datums`,
    default A per D5), the surface table, the notes and the title block.
  - Each dimension is read back and must equal the design's (`C-DRW-10`).
  - It writes the PDF and SVG (through FreeCAD's GUI, offscreen) and the
    DXF.
- **`iso10110`** (route A, optional): a plain singlet's ISO 10110 element
  drawing by Optiland's `optiland.iso10110`. `sequential_singlet` makes the
  Optiland system from `drawing.json`; `check_singlet` compares Optiland's
  sag, thickness and diameter with the design's (`C-DRW-11`);
  `build_iso10110` draws it (PDF, PNG, the DXF with `ezdxf`). Detected at
  import (`HAVE_ISO10110`); other parts are refused and pointed at
  `drawing`.
- **`freecad/make_drawing.py`**: data, like `make_document.py`.
- **`freecad/make_document.py`**: data, not imported. It runs under
  FreeCAD's Python 3.11 with the standard library and FreeCAD only.

## What it produces

- `part.step` (AP242) and `part.check.json`, beside the drawing spec.
- `part.FCStd` (a reference, D7) and `part.freecad.json`.
- `part.drawing.pdf`, `.svg`, `.dxf` and `part.drawing.json`; the drawing's
  page is kept in `part.FCStd`.
- Route A: `part.iso10110.pdf`, `.png` (`.dxf` with `ezdxf`) and
  `part.iso10110.json`.

## What it needs from elsewhere

- **`P-PROFILE`** and the drawing spec from `manufacturability`
  (`C-DRW-02`, `C-DRW-03`): read by `read_drawing`, which refuses a changed
  file.
- **OCP 8** (`cadquery-ocp-novtk`).
- **FreeCAD 1.1.4** for the document (D1), found at run time; not a
  dependency.
- **Optiland's `iso10110`** for route A (D6, amended): on Optiland's master
  branch, not yet released; installed by hand at the pinned commit
  (`OPTILAND_PIN`), not a dependency.

## Promises this component makes and relies on

| Contract | This component's part |
|---|---|
| `C-DRW-01` | **Makes** it: the solid is the profile's own curves, measured; a miss is refused, with its measurements kept. |
| `C-DRW-10` | **Makes** it: the drawing's dimensions are the design's, as FreeCAD measures them; otherwise nothing is written. |
| `C-DRW-11` | **Makes** it: route A's Optiland singlet is the drawing's (sag, thickness, diameter); otherwise nothing is written. |
| `C-DRW-09` | **Makes** it: the FreeCAD document is the STEP's solid, measured; a miss is refused. |
| `C-DRW-03` | **Relies** on it: the files the spec names are unchanged. |
| `C-DRW-08` | **Relies** on it: the core's spec imports no CAD; CAD lives here. |
| `C-PROFILE-01` | **Relies** on it: exact samples, normals and curves. |

## How it is shipped

The `ray-tracing-shapely-cad` distribution, with its tests (a singlet of
circles and lines, the TIR collimator's conic and splines, an asphere, an
extrusion, and the refusals; the FreeCAD document on a singlet, an ellipse and
an extrusion, and its refusal). The CI job `cad` in `satellites.yml` runs
them; the FreeCAD tests are skipped there, where FreeCAD is not installed,
and so are route A's, which need Optiland. The job `iso10110` (not
blocking) installs Optiland at the pinned commit and runs route A's tests.
