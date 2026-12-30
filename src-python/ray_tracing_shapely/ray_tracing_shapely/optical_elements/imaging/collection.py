"""
Python-specific module: collection -- published lens designs from open data, each a lens record with its origin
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
A lens collection: published designs as lens records, each with its origin
===============================================================================
The designs come from **os-optics-lens** (https://github.com/JunLin615/os-optics-lens, MIT, with a notice
for some records): about 2,800 lenses, most transcribed from patents' numerical examples. This module ships
none of them. The user installs that package (the bridge's ``collection`` extra pins its release), and
`build_collection` converts its records on the user's machine into a cache folder:

- ``designs.jsonl``: one `CollectionEntry` per line, its lens a `LensPrescription` carrying a ``citation``;
- ``refused.jsonl``: every record not converted, with a code and the reason (`ConversionRefused`);
- ``manifest.json``: the source, its version, the counts;
- ``licenses/``: upstream's licence and notice files, copied as they are;
- ``index.sqlite``: the SQLite index the search reads (`build_index`, `open_index`): the designs with their stated
  numbers and checks, their glasses, the converter's notes and the refusals (`INDEX_TABLES`).

**Searching.** `find` answers the usual question with parameters (a focal-length range, an F-number or faster,
at most so many elements, ...), from the designs in the default search: checked within 1 %, with no blank glass
and a known licence. `entry` gives one entry back by its id. An agent writes its own SELECT over the same index
(the bridge's ``query_collection``).

**What the converter does, and does not.** It reads upstream's native project (components placed along one
axis; lenses made of surface sequences and an aperture stop) into the record's surfaces, the stop, the image
distance, the fields and the wavelengths. It never corrects a value. What it had to decide is written in the
entry's ``notes``; upstream's own approximations are kept by their codes in ``approximations``.

- **Glasses.** A glass the source gives only by n_d and V_d is written as the record's model glass
  ``{"n": n_d, "v": V_d}``, the printed numbers, not upstream's fitted Sellmeier (which it scales to an
  absolute index). Where the printed numbers are not in the text, they are recovered from upstream's model at
  the d, F and C lines and the note says so. A catalogue formula given in air and relative to air is kept as a
  formula medium. A formula whose reference is not stated is read as a catalogue's (air), and noted.
- **Aspheres.** Upstream's terms start at r⁴; the record's start at r², so a zero is put first.
- **The aperture** is the stop's diameter, as the project models it.
- **Fields.** An angle field is kept. A field printed as a real image height has no angle in the record: the
  paraxial angle of that height at the record's focal length is used, noted, and distortion makes the real
  field differ. A record with no field is on axis only.

**Refused, by code**: ``several_configurations``, ``image_at_infinity``, ``conjugate_not_stated``,
``finite_object_angle_field``, ``no_stop``, ``several_stops``, ``off_axis``, ``overlap``, ``field_beyond_90``,
``observation``, ``unsupported_material``, ``unsupported_surface``, ``no_record`` and ``invalid`` (the record
does not make a valid lens). A refusal is a record, never a silent drop.

**Checked, not verified.** The bridge's checks (the focal length recomputed in Optiland against the record's)
show that the conversion works. They cannot show that the transcription matches the patent.
A design a second source or the patent agrees with is marked in the index (``confirmed_by``, from
`collection_reference`).
===============================================================================
"""

from __future__ import annotations

import json
import math
import os
import re
import shutil
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any, Dict, Iterator, List, Mapping, Optional, Sequence, Tuple

from .prescription import LensPrescription, Medium, PrescriptionError, PrescriptionSurface, formula_index

#: The designs source and the release this module was written against (the bridge's ``collection`` extra).
SOURCE = "os-optics-lens"
PINNED_VERSION = "0.4.0"

#: The entry's JSON format tag.
ENTRY_FORMAT = "lens_collection_entry/1"

#: The air index upstream's engine uses at the d line (20 °C, 101325 Pa), by which it scales its model glasses.
UPSTREAM_AIR_D = 1.0002772

#: The blank model glass some source files carry in place of a real one (Zemax's ``___BLANK`` at its defaults).
PLACEHOLDER = (1.5, 40.0)

#: Fraunhofer lines in air, µm, and the factor to vacuum at them (upstream's model glasses are fitted in vacuum).
_D, _F, _C = 0.5875618, 0.4861327, 0.6562725
_AIR = 1.000277

_PATENT = re.compile(r"\b(US|JP|WO|DE|EP|GB|CN|FR|KR|CH|TW|SU|AT)\s?([0-9][0-9,/\-]{3,}[0-9])(\s?[A-Z][0-9]?)?\b")
_ND_VD = re.compile(r"\bnd\s*=?\s*([0-9]+\.[0-9]+)\s*,?\s*v[d]?\s*=?\s*([0-9]+(?:\.[0-9]+)?)", re.IGNORECASE)
_M_NAME = re.compile(r"-([0-9]\.[0-9]{3,6})-([0-9]{1,3}(?:\.[0-9]+)?)$")      # M-1.5168-64.17, SIG-1.49700-81.61

#: Upstream's codes for a record whose model glasses are absolute indices, scaled by its air index.
_ABSOLUTE = ("ABSOLUTE_INDEX_CONVENTION", "INDEX_ABSOLUTE_FROM_AIR_REFERENCE")
_CREDIT = re.compile(r"Prepared and converted by ([^\n]+?)\.?[ \t]*$", re.MULTILINE)


class ConversionRefused(ValueError):
    """A record the converter does not turn into a lens: ``code`` (see the module docstring) and the reason."""

    def __init__(self, code: str, detail: str) -> None:
        super().__init__(f"{code}: {detail}")
        self.code = code
        self.detail = detail


@dataclass(frozen=True)
class CollectionEntry:
    """One lens of the collection: its record and where it came from.

    ``id`` is upstream's record id; ``kind`` upstream's lens type (``camera_lens``, ``eyepiece``, ...);
    ``citation`` the sentence that cites it (also on the lens); ``licence`` the terms in short (``MIT``, or
    ``MIT (site default)`` for lens-designs.com, whose files' own notes may say otherwise) and ``terms``
    upstream's statement; ``notices`` the notice files that apply; ``credit`` a person credited for the file;
    ``patents`` the patent numbers the citation names; ``origin`` the source, version, record and revision;
    ``approximations`` upstream's codes; ``notes`` what the converter decided; ``stated`` what the record states
    (focal length, F-number, field, element counts); ``checks`` what the bridge computed (empty until checked).
    """

    id: str
    lens: LensPrescription
    kind: str
    title: str
    citation: str
    licence: str
    terms: str
    notices: Tuple[str, ...] = ()
    credit: Optional[str] = None
    patents: Tuple[str, ...] = ()
    origin: str = ""
    approximations: Tuple[str, ...] = ()
    notes: Tuple[str, ...] = ()
    stated: Mapping[str, Any] = field(default_factory=dict)
    checks: Mapping[str, Any] = field(default_factory=dict)

    def to_dict(self) -> Dict[str, Any]:
        return {"format": ENTRY_FORMAT, "id": self.id, "kind": self.kind, "title": self.title,
                "citation": self.citation, "licence": self.licence, "terms": self.terms,
                "notices": list(self.notices), "credit": self.credit, "patents": list(self.patents),
                "origin": self.origin, "approximations": list(self.approximations), "notes": list(self.notes),
                "stated": dict(self.stated), "checks": dict(self.checks), "lens": self.lens.to_dict()}

    @classmethod
    def from_dict(cls, d: Mapping[str, Any]) -> "CollectionEntry":
        if d.get("format") != ENTRY_FORMAT:
            raise ValueError(f"not a {ENTRY_FORMAT} entry (format {d.get('format')!r})")
        return cls(id=str(d["id"]), lens=LensPrescription.from_dict(d["lens"]), kind=str(d["kind"]),
                   title=str(d["title"]), citation=str(d["citation"]), licence=str(d["licence"]),
                   terms=str(d["terms"]), notices=tuple(d.get("notices", ())), credit=d.get("credit"),
                   patents=tuple(d.get("patents", ())), origin=str(d.get("origin", "")),
                   approximations=tuple(d.get("approximations", ())), notes=tuple(d.get("notes", ())),
                   stated=dict(d.get("stated", {})), checks=dict(d.get("checks", {})))

    def with_checks(self, checks: Mapping[str, Any]) -> "CollectionEntry":
        return replace(self, checks=dict(checks))


# --- the source ------------------------------------------------------------------------------------------------

def corpus_root() -> Path:
    """The corpus folder of the installed os-optics-lens (``records/`` and ``licenses/`` in it).

    Raises:
        FileNotFoundError: the package is not installed (``pip install ray-tracing-shapely-optiland[collection]``).
    """
    import importlib.util  # noqa: PLC0415
    spec = importlib.util.find_spec("os_optics_lens")
    if spec is None or spec.origin is None:
        raise FileNotFoundError(f"{SOURCE} is not installed: pip install \"{SOURCE}=={PINNED_VERSION}\"")
    root = Path(spec.origin).parent / "_data" / "corpus"
    if not (root / "records").is_dir():
        raise FileNotFoundError(f"no records under {root}")
    return root


def installed_version() -> Optional[str]:
    """The installed os-optics-lens's version, or None."""
    from importlib import metadata  # noqa: PLC0415
    try:
        return metadata.version(SOURCE)
    except metadata.PackageNotFoundError:
        return None


def default_collection_dir(version: str = PINNED_VERSION) -> Path:
    """Where a built collection is kept: ``$XDG_CACHE_HOME`` (else ``~/.cache``)
    ``/ray_tracing_shapely/lens_collection/os-optics-lens-<version>``."""
    base = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache")
    return base / "ray_tracing_shapely" / "lens_collection" / f"{SOURCE}-{version}"


def read_corpus(root: Path) -> Iterator[Tuple[Path, Dict[str, Any], Optional[Dict[str, Any]]]]:
    """Each record folder of a corpus, with its record and project, in a stable order."""
    for rec in sorted(Path(root).glob("records/*/*/record.json")):
        project = rec.with_name("project.json")
        yield rec.parent, json.loads(rec.read_text(encoding="utf-8")), \
            json.loads(project.read_text(encoding="utf-8")) if project.exists() else None


def read_notices(root: Path) -> Tuple[Dict[str, Dict[str, Any]], Dict[str, str]]:
    """Upstream's per-record attributions and its notice texts (by file name)."""
    lic = Path(root) / "licenses"
    attributions = json.loads((lic / "attributions.json").read_text(encoding="utf-8"))
    texts = {p.name: p.read_text(encoding="utf-8") for p in sorted(lic.glob("notice-*.txt"))}
    return attributions, texts


# --- geometry ----------------------------------------------------------------------------------------------------

def _rotate(q: Sequence[Any], v: Tuple[float, float, float]) -> Tuple[float, float, float]:
    w, x, y, z = (float(a) for a in q)
    # v' = q v q*, written out.
    vx, vy, vz = v
    tx, ty, tz = 2 * (y * vz - z * vy), 2 * (z * vx - x * vz), 2 * (x * vy - y * vx)
    return (vx + w * tx + (y * tz - z * ty), vy + w * ty + (z * tx - x * tz), vz + w * tz + (x * ty - y * tx))


def _dot(a: Sequence[float], b: Sequence[float]) -> float:
    return sum(float(x) * float(y) for x, y in zip(a, b))


class _Axis:
    def __init__(self, pose: Mapping[str, Any]) -> None:
        self.origin = tuple(float(x) for x in pose["position_mm"])
        self.dir = _rotate(pose["quaternion_wxyz"], (0.0, 0.0, 1.0))

    def z(self, pose: Mapping[str, Any], what: str) -> float:
        d = tuple(float(a) - b for a, b in zip(pose["position_mm"], self.origin))
        along = _dot(d, self.dir)
        lateral = math.sqrt(max(0.0, _dot(d, d) - along * along))
        if lateral > 1e-6:
            raise ConversionRefused("off_axis", f"{what} is {lateral:.3g} mm off the axis")
        direction = _rotate(pose["quaternion_wxyz"], (0.0, 0.0, 1.0))
        if abs(_dot(direction, self.dir) - 1.0) > 1e-9:
            raise ConversionRefused("off_axis", f"{what} is tilted to the axis")
        return along


# --- materials -----------------------------------------------------------------------------------------------------

def _num(x: Any) -> float:
    return float(x)


def _law_index(d: Mapping[str, Any], wavelength_um: float) -> float:
    kind = d["kind"]
    if kind == "SELLMEIER":
        return formula_index("sellmeier", [_num(b) for b in d["b"]], [_num(c) for c in d["c_um2"]], wavelength_um)
    if kind == "POWER_SERIES":
        return formula_index("power_series", [_num(a) for a in d["coefficients"]], [int(e) for e in d["exponents"]],
                             wavelength_um)
    if kind == "CONSTANT_INDEX":
        return _num(d["refractive_index"])
    raise ConversionRefused("unsupported_material", f"a {kind} dispersion")


def _medium(mat: Mapping[str, Any], notes: List[str], absolute: bool = True) -> Medium:
    disp = mat.get("dispersion") or {}
    kind = disp.get("kind")
    name = str(mat.get("display_name") or mat.get("material_id"))
    basis = str(mat.get("basis") or "")
    ref = mat.get("index_reference") or {}
    printed = _ND_VD.search(basis) or _ND_VD.search(name)
    if kind == "CONSTANT_INDEX":
        n = _num(disp["refractive_index"])
        if printed:
            notes.append(f"{name}: a constant index in the source model; the printed V_d kept with it")
            return Medium(n=n, v=float(printed.group(2)))
        return Medium(n=n)
    if kind not in ("SELLMEIER", "POWER_SERIES"):
        raise ConversionRefused("unsupported_material", f"{name}: a {kind} dispersion")
    stated = ref.get("index") not in (None, "NOT_STATED")
    if stated and (ref.get("index") != "RELATIVE_TO_AIR" or ref.get("wavelength") != "AIR"):
        raise ConversionRefused("unsupported_material", f"{name}: an index {ref.get('index')} at {ref.get('wavelength')}"
                                                        " wavelengths")
    named = _M_NAME.search(name)
    model = not stated and bool(printed or named or "ND_VD" in basis or "Cauchy" in basis
                                or "solved to the vacuum" in basis)
    if model:
        if printed:
            nd, vd = float(printed.group(1)), float(printed.group(2))
            if (nd, vd) == PLACEHOLDER:
                notes.append(f"placeholder glass: {mat.get('material_id')} is the source file's blank model glass "
                             "(n_d 1.5, V_d 40), not the glass it names")
            return Medium(n=nd, v=vd)
        if not named:
            raise ConversionRefused("unsupported_material", f"{name}: a model glass whose n_d and V_d are not printed")
        # Upstream's model is absolute, in vacuum, scaled so that its ratio to air is n_d; its Sellmeier is fitted
        # to a Cauchy curve, so it gives n_d to about 1e-4 and V_d to about 0.2. The name carries the printed
        # numbers as upstream rounds them (n_d to 4 decimals, V_d to 2): those are kept, the model only checks them.
        nd, vd = float(named.group(1)), float(named.group(2))

        def agrees(scale: float) -> bool:
            m_nd = _law_index(disp, _D * _AIR) / scale
            m_vd = (m_nd - 1.0) / ((_law_index(disp, _F * _AIR) - _law_index(disp, _C * _AIR)) / scale)
            return abs(m_nd - nd) <= 2e-4 and abs(m_vd - vd) <= 0.3

        if not (agrees(UPSTREAM_AIR_D if absolute else 1.0) or agrees(1.0 if absolute else UPSTREAM_AIR_D)):
            m_nd = _law_index(disp, _D * _AIR)
            m_vd = (m_nd - 1.0) / (_law_index(disp, _F * _AIR) - _law_index(disp, _C * _AIR))
            raise ConversionRefused("unsupported_material", f"{name}: the model gives n_d {m_nd:.5f}, V_d {m_vd:.2f}, "
                                                            "not the numbers its name prints")
        notes.append(f"{name}: n_d and V_d as upstream's glass name prints them")
        return Medium(n=nd, v=vd)
    if not stated:
        notes.append(f"{name}: the formula's index reference is not stated; read as a catalogue's (air wavelengths, "
                     "relative to air)")
    band = mat.get("valid_band_nm") or {}
    rng = (float(band["min_nm"]) / 1000.0, float(band["max_nm"]) / 1000.0) if band.get("min_nm") else None
    if kind == "SELLMEIER":
        return Medium(glass=name, formula="sellmeier", coefficients=tuple(_num(b) for b in disp["b"]),
                      terms=tuple(_num(c) for c in disp["c_um2"]), range_um=rng, source=basis[:300] or None)
    return Medium(glass=name, formula="power_series", coefficients=tuple(_num(a) for a in disp["coefficients"]),
                  terms=tuple(float(int(e)) for e in disp["exponents"]), range_um=rng, source=basis[:300] or None)


# --- one record ----------------------------------------------------------------------------------------------------

def _value(x: Any) -> Optional[float]:
    if isinstance(x, Mapping):
        x = x.get("value")
    try:
        v = float(x)
    except (TypeError, ValueError):
        return None
    return v if math.isfinite(v) else None


def _licence(attr: Optional[Mapping[str, Any]]) -> Tuple[str, str, Tuple[str, ...]]:
    if attr is None:
        return "unknown", "no attribution entry", ()
    terms = str(attr.get("redistribution", ""))
    notices = tuple(Path(p).name for p in attr.get("notice_paths", ()) if p != "LICENSE")
    if "notice-02.txt" in notices and "MIT" not in terms:
        return "MIT (site default)", terms, notices
    return ("MIT" if ("MIT" in terms or "public" in terms.lower() or "patent" in terms.lower()) else "unknown"), \
        terms, notices


def convert(record: Mapping[str, Any], project: Optional[Mapping[str, Any]], *,
            attribution: Optional[Mapping[str, Any]] = None, notice_texts: Optional[Mapping[str, str]] = None,
            version: str = PINNED_VERSION) -> CollectionEntry:
    """One upstream record and its project as a `CollectionEntry`.

    Raises:
        ConversionRefused: a record this converter does not turn into a lens, with its code.
    """
    rid = str(record["record_id"])
    if project is None:
        raise ConversionRefused("no_record", "the record has no project")
    design = record.get("design") or {}
    conj = str(design.get("conjugate") or "").lower()
    if project.get("configurations") or int(design.get("configuration_count") or 1) > 1:
        raise ConversionRefused("several_configurations",
                                f"{design.get('configuration_count')} configurations (a zoom or a focus range)")
    if conj == "finite_to_infinite":
        raise ConversionRefused("image_at_infinity", "the image is at infinity (an eyepiece-like conjugate)")
    if conj not in ("infinite_to_finite", "finite_to_finite"):
        raise ConversionRefused("conjugate_not_stated", f"conjugate {design.get('conjugate')!r}")
    notes: List[str] = []

    models = {m["model_id"]: m["model"] for m in project["optical_models"]}
    parts = [c for c in project["components"] if c.get("optical_role") in ("lens", "aperture")]
    if not parts:
        raise ConversionRefused("invalid", "no lens component")
    axis = _Axis(parts[0]["nominal_pose"])

    # Events along the axis: ("surface", z, surface, medium id after) and ("stop", z, opening radius).
    events: List[Tuple[str, float, Any, Any]] = []
    glass_spans: List[Tuple[float, float, str]] = []

    def add(model: Mapping[str, Any], z0: float, label: str) -> None:
        kind = model["model_kind"]
        if kind == "COMPOUND":
            for mem in model["members"]:
                pose = mem["pose"]
                if any(abs(float(v)) > 1e-12 for v in pose["position_mm"][:2]) or \
                        abs(_dot(_rotate(pose.get("quaternion_wxyz", (1, 0, 0, 0)), (0.0, 0.0, 1.0)),
                                 (0.0, 0.0, 1.0)) - 1.0) > 1e-9:
                    raise ConversionRefused("off_axis", f"{label}/{mem['member_id']} is off the axis or tilted")
                add(models[mem["model_id"]], z0 + float(pose["position_mm"][2]), f"{label}/{mem['member_id']}")
        elif kind == "SURFACE_SEQUENCE":
            surfaces, media = model["surfaces"], model["media"]
            for i, s in enumerate(surfaces):
                if s.get("traced", "TRANSMITTED") != "TRANSMITTED":
                    raise ConversionRefused("unsupported_surface", f"{label}/{s['surface_id']}: {s.get('traced')}")
                extra = set(s) - {"surface_id", "vertex_z_mm", "radius_mm", "clear_radius_mm", "traced", "status",
                                  "aspheric_coefficients", "conic", "edge_radius_mm", "coating_id"}
                if extra:
                    raise ConversionRefused("unsupported_surface", f"{label}/{s['surface_id']}: {sorted(extra)}")
                events.append(("surface", z0 + float(s["vertex_z_mm"]), s, media[i] if i < len(media) else None))
            for i in range(len(surfaces) - 1):
                glass_spans.append((z0 + float(surfaces[i]["vertex_z_mm"]), z0 + float(surfaces[i + 1]["vertex_z_mm"]),
                                    label))
        elif kind == "APERTURE_STOP":
            # The stop's place and opening are what the record needs; an outer edge equal to the opening is
            # upstream's plate with no rim, still the stop (its aperture_validity says it blocks).
            opening, edge = float(model["opening_radius_mm"]), float(model["edge_radius_mm"])
            if opening > 0.0 and edge >= opening:
                events.append(("stop", z0 + float(model.get("plane_z_mm", 0.0)), opening, None))
        else:
            raise ConversionRefused("unsupported_surface", f"{label}: a {kind} model")

    for c in parts:
        add(models[c["optical_model_id"]], axis.z(c["nominal_pose"], c["instance_id"]), c["instance_id"])
    # At one z, a surface that ends a glass comes first, then the stop, then a surface that starts one: the stop
    # always stands in air.
    events.sort(key=lambda e: (e[1], 1 if e[0] == "stop" else (0 if e[3] is None else 2)))
    for kind, z, _, _ in events:
        for a, b, label in glass_spans:
            if a + 1e-9 < z < b - 1e-9:
                raise ConversionRefused("overlap", f"a {kind} at {z:.4f} mm inside {label}'s glass")
    stops = [e for e in events if e[0] == "stop"]
    if not stops:
        raise ConversionRefused("no_stop", "the project has no aperture stop that limits the beam")
    if len(stops) > 1:
        raise ConversionRefused("several_stops", f"{len(stops)} aperture stops")

    obs = project.get("observations") or []
    if len(obs) != 1:
        raise ConversionRefused("observation", f"{len(obs)} observation planes")
    z_image = axis.z(obs[0]["pose"], "the image plane")
    bfl = _value((record.get("first_order") or {}).get("back_focal_length_mm"))
    if events and abs(z_image - events[-1][1]) < 1e-6 and bfl and bfl > 0:
        # An image plane on the last vertex holds no image: the record's paraxial back focus is used instead.
        z_image = events[-1][1] + bfl
        notes.append(f"the image plane stood on the last surface; placed at the stated back focus, {bfl:.4f} mm")

    mats = {m["material_id"]: m for m in project.get("model_materials", [])}
    absolute = any(str(a.get("code")) in _ABSOLUTE for a in record.get("approximations") or ())
    media_cache: Dict[str, Medium] = {}

    def medium(mid: Optional[str]) -> Optional[Medium]:
        if mid is None or str(mid).lower() in ("air", "vacuum"):
            return None
        if mid not in media_cache:
            if mid not in mats:
                raise ConversionRefused("unsupported_material", f"material {mid!r} is not defined")
            media_cache[mid] = _medium(mats[mid], notes, absolute)
        return media_cache[mid]

    surfaces: List[PrescriptionSurface] = []
    stop_index = 0
    for i, (kind, z, s, mid) in enumerate(events):
        nxt = events[i + 1][1] if i + 1 < len(events) else z_image
        t = nxt - z
        if kind == "stop":
            surfaces.append(PrescriptionSurface(thickness=t, semi_diameter=float(s)))
            stop_index = len(surfaces)
            continue
        r = s.get("radius_mm")
        radius = math.inf if r is None or float(r) == 0.0 else float(r)
        asph = tuple(float(a) for a in s.get("aspheric_coefficients", ()))
        clear = s.get("clear_radius_mm")
        surfaces.append(PrescriptionSurface(radius=radius, thickness=t, medium=medium(mid),
                                            conic=float(s.get("conic", 0.0)),
                                            aspheric=((0.0,) + asph) if any(asph) else (),
                                            semi_diameter=None if clear is None or float(clear) <= 0 else float(clear)))
    if events and z_image < events[-1][1] - 1e-6:
        raise ConversionRefused("observation", "the image plane is before the last surface")

    # Wavelengths: the air values upstream lists beside its vacuum ones.
    spec = record.get("spectrum") or {}
    vac = [float(w) for w in spec.get("sampling_wavelengths_nm") or ()]
    air = [float(w) for w in spec.get("sampling_wavelengths_air_nm") or vac]
    if not air:
        raise ConversionRefused("invalid", "no wavelength")
    prim = float(spec.get("primary_wavelength_nm") or vac[len(vac) // 2])
    # The air list need not be in the vacuum list's order: each is matched by value (λ_air ≈ λ_vac / 1.000277).
    order = [min(range(len(air)), key=lambda j, w=w: abs(air[j] - w / _AIR)) for w in (vac or air)]
    waves = tuple(round(air[j] / 1000.0, 10) for j in order) if len(set(order)) == len(order) \
        else tuple(round(w / 1000.0, 10) for w in air)
    k = min(range(len(waves)), key=lambda j: abs(waves[j] * 1000.0 - prim / _AIR))
    weights = tuple(float(x) for x in spec.get("incident_weights") or ())
    if len(weights) != len(waves) or not all(x > 0 for x in weights):
        weights = ()

    # Fields.
    fld = record.get("field") or {}
    fkind = str(fld.get("kind") or "").lower()
    efl = _value((record.get("first_order") or {}).get("effective_focal_length_mm"))
    angles: Tuple[float, ...] = ()
    heights: Tuple[float, ...] = ()
    half: Optional[float] = None
    if conj == "infinite_to_finite":
        obj_distance = math.inf
        if fkind == "angular":
            half = _value(fld.get("half_field_deg"))
            pts = [float(p) for p in fld.get("field_points_deg") or ()]
            angles = tuple(pts) if pts else ((0.0, 0.7 * half, half) if half else (0.0,))
        elif fkind == "image_height" and _value(fld.get("stated_full_field_deg")):
            half = _value(fld.get("stated_full_field_deg")) / 2.0
            angles = (0.0, 0.7 * half, half)
            notes.append("field: the printed full angle of view, beside the printed real image height")
        elif fkind == "image_height" and _value(fld.get("max_image_height_mm")) and efl:
            h = _value(fld.get("max_image_height_mm"))
            half = math.degrees(math.atan(h / abs(efl)))
            angles = (0.0, 0.7 * half, half)
            notes.append(f"field: the paraxial angle of the printed real image height {h:g} mm at the focal length "
                         f"{abs(efl):.6g} mm; distortion makes the real field differ")
        else:
            angles = (0.0,)
            notes.append("field: none stated; on axis only")
        if any(abs(a) >= 90.0 for a in angles):
            raise ConversionRefused("field_beyond_90", f"a half field of {max(abs(a) for a in angles):g} deg")
    else:
        if fkind != "object_height":
            raise ConversionRefused("finite_object_angle_field", f"a finite object with its field as {fkind or 'missing'}")
        srcs = [c for c in project["components"] if c.get("optical_role") == "source"]
        on_axis = []
        for c in srcs:
            try:
                on_axis.append(axis.z(c["nominal_pose"], c["instance_id"])
                               + float((c.get("source_model") or {}).get("waist_position_mm", 0.0)))
            except ConversionRefused:
                continue
        if not on_axis:
            raise ConversionRefused("finite_object_angle_field", "no source on the axis to place the object")
        obj_distance = min(e[1] for e in events) - on_axis[0]
        pts = [float(p) for p in fld.get("field_points_mm") or ()]
        hmax = _value(fld.get("max_object_height_mm"))
        heights = tuple(pts) if pts else ((0.0, 0.7 * hmax, hmax) if hmax else (0.0,))

    attr = attribution
    licence, terms, notices = _licence(attr)
    credit = None
    for nm in notices:
        m = _CREDIT.search((notice_texts or {}).get(nm, ""))
        if m:
            credit = m.group(1).strip()
    said = str((attr or {}).get("attribution", "")).strip()
    patents = tuple(dict.fromkeys("".join(p).replace(" ", "") for p in _PATENT.findall(said)))
    rev = record.get("record_revision")
    origin = f"{SOURCE} {version}, record {rid}, revision {rev}"
    citation = (f"{said} " if said else "") + f"{origin} ({licence})." + (f" Credit: {credit}." if credit else "")

    try:
        lens = LensPrescription(surfaces=tuple(surfaces), stop=stop_index, aperture=("stop_diameter",
                                2.0 * float(stops[0][2])), wavelengths_um=waves, primary_um=waves[k],
                                field_angles_deg=angles, field_heights=heights, object_distance=obj_distance,
                                wavelength_weights=weights, name=str(record.get("title", rid))[:200],
                                citation=citation)
    except PrescriptionError as exc:
        raise ConversionRefused("invalid", str(exc)) from None

    ap = record.get("aperture") or {}
    fo = record.get("first_order") or {}
    stated = {"efl_mm": efl, "bfl_mm": _value(fo.get("back_focal_length_mm")),
              "total_track_mm": _value(fo.get("total_track_mm")),
              "f_number": _value(ap.get("f_number")) or _value(ap.get("entrance_pupil_f_number"))
              or _value(ap.get("working_f_number")),
              "half_field_deg": half, "max_image_height_mm": _value(fld.get("max_image_height_mm")),
              "field_kind": fkind or None, "conjugate": conj,
              "elements": design.get("powered_element_count"), "aspheric_elements": design.get("aspheric_element_count"),
              "groups": design.get("powered_group_count"), "lens_type": design.get("lens_type"),
              "upstream_paraxial_check": (record.get("validation") or {}).get("paraxial"),
              "placeholder_glasses": sum(1 for x in notes if x.startswith("placeholder glass"))}
    return CollectionEntry(id=rid, lens=lens, kind=str(design.get("lens_type") or "unknown"),
                           title=str(record.get("title", rid)), citation=citation, licence=licence, terms=terms,
                           notices=notices, credit=credit, patents=patents, origin=origin,
                           approximations=tuple(str(a.get("code")) for a in record.get("approximations") or ()),
                           notes=tuple(notes), stated=stated)


# --- the whole collection ------------------------------------------------------------------------------------------

def build_collection(root: Optional[Path] = None, out: Optional[Path] = None, *,
                     version: Optional[str] = None, allow_other_version: bool = False) -> Dict[str, Any]:
    """Convert every record of a corpus into ``out`` (``designs.jsonl``, ``refused.jsonl``, ``manifest.json``,
    ``licenses/``) and return the manifest.

    ``root`` is the installed package's corpus by default (`corpus_root`); a checkout's root works as well.

    Raises:
        ValueError: the installed release is not `PINNED_VERSION` and ``allow_other_version`` is False.
    """
    import collections  # noqa: PLC0415
    import datetime  # noqa: PLC0415
    root = Path(root) if root is not None else corpus_root()
    version = version or installed_version() or "unknown"
    if version != PINNED_VERSION and not allow_other_version:
        raise ValueError(f"{SOURCE} {version} is installed; this collection is pinned to {PINNED_VERSION} "
                         "(pass allow_other_version=True to build from it anyway)")
    out = Path(out) if out is not None else default_collection_dir(version)
    out.mkdir(parents=True, exist_ok=True)
    attributions, texts = read_notices(root)
    codes: collections.Counter = collections.Counter()
    n_ok = 0
    with open(out / "designs.jsonl", "w", encoding="utf-8") as good, \
            open(out / "refused.jsonl", "w", encoding="utf-8") as bad:
        for _, record, project in read_corpus(root):
            rid = str(record.get("record_id"))
            try:
                entry = convert(record, project, attribution=attributions.get(rid), notice_texts=texts,
                                version=version)
            except ConversionRefused as exc:
                codes[exc.code] += 1
                bad.write(json.dumps({"id": rid, "title": record.get("title"), "code": exc.code,
                                      "detail": exc.detail}, ensure_ascii=False) + "\n")
                continue
            n_ok += 1
            good.write(json.dumps(entry.to_dict(), ensure_ascii=False) + "\n")
    lic = out / "licenses"
    lic.mkdir(exist_ok=True)
    for p in sorted((root / "licenses").iterdir()):
        if p.is_file():
            shutil.copyfile(p, lic / p.name)
    if (root / "LICENSE").exists():
        shutil.copyfile(root / "LICENSE", lic / "LICENSE")
    manifest = {"source": SOURCE, "version": version, "corpus": str(root), "built": datetime.datetime.now(
        datetime.timezone.utc).isoformat(timespec="seconds"), "converted": n_ok, "refused": sum(codes.values()),
        "refused_by_code": dict(codes.most_common()), "checked": False}
    (out / "manifest.json").write_text(json.dumps(manifest, indent=1), encoding="utf-8")
    return manifest


def load_collection(path: Optional[Path] = None) -> List[CollectionEntry]:
    """The entries of a built collection (`default_collection_dir` by default)."""
    path = Path(path) if path is not None else default_collection_dir()
    with open(path / "designs.jsonl", encoding="utf-8") as f:
        return [CollectionEntry.from_dict(json.loads(line)) for line in f if line.strip()]


def load_refusals(path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """The records a built collection did not convert, each with its code and reason."""
    path = Path(path) if path is not None else default_collection_dir()
    with open(path / "refused.jsonl", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# --- the index and the search ----------------------------------------------------------------------------------------

#: The index's file, beside ``designs.jsonl``, and its format.
INDEX_FILE = "index.sqlite"
INDEX_FORMAT = "lens_collection_index/1"

#: The index's tables as an agent sees them: what a row is and each column's type and meaning. ``_entries`` (each
#: entry's whole JSON, for opening it) and ``meta`` are not described.
INDEX_TABLES: Dict[str, Tuple[str, Tuple[Tuple[str, str, str], ...]]] = {
    "designs": ("one converted design", (
        ("id", "TEXT", "the entry's id (upstream's record id); the tool open_collection_design and the block lens_from_collection open it"),
        ("title", "TEXT", "upstream's title"),
        ("kind", "TEXT", "upstream's lens type: camera_lens, eyepiece, microscope_objective, projection_lens, ..."),
        ("efl_mm", "REAL", "the focal length the record states, mm"),
        ("f_number", "REAL", "the F-number the record states (its stated, entrance-pupil or working F-number)"),
        ("half_field_deg", "REAL", "the half field angle, degrees (from a printed image height where the record "
                                   "gives one: paraxial, see notes)"),
        ("image_height_mm", "REAL", "the largest image height the record states, mm; NULL if none"),
        ("total_track_mm", "REAL", "first surface to image, mm, as stated"),
        ("bfl_mm", "REAL", "back focal length, mm, as stated"),
        ("elements", "INTEGER", "powered elements, as stated"),
        ("aspheric_elements", "INTEGER", "elements with an aspheric surface, as stated"),
        ("groups", "INTEGER", "groups, as stated"),
        ("surfaces", "INTEGER", "the lens record's surfaces, the stop included"),
        ("conjugate", "TEXT", "infinite_to_finite (an object at infinity) or finite_to_finite"),
        ("field_kind", "TEXT", "how the record gives its field: angular, image_height, object_height or none"),
        ("primary_um", "REAL", "the primary wavelength in air, µm"),
        ("licence", "TEXT", "the terms in short: MIT, 'MIT (site default)' (lens-designs.com; the file's own notes "
                            "may say otherwise) or unknown"),
        ("credit", "TEXT", "a person a notice credits for the file, or NULL"),
        ("patents", "TEXT", "the patent numbers the citation names, comma-separated, or NULL"),
        ("placeholder_glasses", "INTEGER", "glasses that are the source file's blank (n_d 1.5, V_d 40)"),
        ("efl_checked_mm", "REAL", "the focal length Optiland computes for the converted lens, mm; NULL unchecked"),
        ("efl_rel_diff", "REAL", "|efl_checked_mm - efl_mm| / |efl_mm|; NULL unchecked"),
        ("within_1pct", "INTEGER", "1 if the check agrees with the record to 1 %, 0 if not, NULL unchecked"),
        ("in_default_search", "INTEGER", "1 if checked within 1 %, with no blank glass and a known licence: what "
                                         "find() returns unless asked for the rest"),
        ("citation", "TEXT", "the sentence that cites the source: give it with any answer that uses the design"),
        ("group_id", "TEXT", "the lens this design is: the same lens published twice (another source, or the same "
                             "prescription scaled; its surfaces the same at f = 1) has one group_id, the id of its "
                             "best design. To list each lens once, keep per group_id the row of least group_rank "
                             "among the rows your filter keeps"),
        ("group_size", "INTEGER", "how many designs the group holds"),
        ("group_rank", "INTEGER", "0 for the group's best design (in the default search, the closest check, MIT), "
                                  "then 1, 2, ..."),
        ("confirmed_by", "TEXT", "a source other than the design's own transcription that agrees with it surface by "
                                 "surface (the patent itself, or a second transcription), its reference and the "
                                 "largest differences at f = 1; NULL when none has been compared. A design not "
                                 "confirmed is converted and checked against its own numbers only"))),
    "glasses": ("one glass of a design, at the surface it follows", (
        ("id", "TEXT", "the design (designs.id)"),
        ("surface", "INTEGER", "the surface the glass follows, from 1"),
        ("glass", "TEXT", "the glass's name, or NULL for a glass given only by its numbers"),
        ("n_d", "REAL", "the index at the d line (587.56 nm)"),
        ("v_d", "REAL", "the Abbe number at the d line; NULL for an index alone"),
        ("medium_kind", "TEXT", "model (n_d and V_d only), formula (a catalogue's dispersion formula) or index"),
        ("placeholder", "INTEGER", "1 if it is the source file's blank glass"))),
    "notes": ("one decision the converter wrote on a design", (
        ("id", "TEXT", "the design (designs.id)"),
        ("note", "TEXT", "the note"))),
    "refused": ("one record not converted", (
        ("id", "TEXT", "upstream's record id"),
        ("title", "TEXT", "upstream's title"),
        ("code", "TEXT", "why: no_stop, several_configurations, field_beyond_90, several_stops, image_at_infinity, "
                         "finite_object_angle_field, observation, unsupported_material, ..."),
        ("detail", "TEXT", "the detail"))),
}

_D_UM, _F_UM, _C_UM = 0.5875618, 0.4861327, 0.6562725


def _n_v(m: Medium) -> Tuple[Optional[float], Optional[float], str]:
    if m.kind == "formula":
        nd = m.index_at(_D_UM)
        return nd, (nd - 1.0) / (m.index_at(_F_UM) - m.index_at(_C_UM)), "formula"
    if m.n is not None:
        return float(m.n), (None if m.v is None else float(m.v)), "model" if m.v is not None else "index"
    return None, None, m.kind


def in_default_search(entry: CollectionEntry) -> bool:
    """Checked within 1 %, with no blank glass and a known licence."""
    return bool(entry.checks.get("within_1pct")) and not entry.stated.get("placeholder_glasses") \
        and entry.licence != "unknown"


def _index_rows(e: CollectionEntry) -> Tuple[Tuple[Any, ...], List[Tuple[Any, ...]]]:
    st, ck = e.stated, e.checks
    within = ck.get("within_1pct")
    design = (e.id, e.title, e.kind, st.get("efl_mm"), st.get("f_number"), st.get("half_field_deg"),
              st.get("max_image_height_mm"), st.get("total_track_mm"), st.get("bfl_mm"), st.get("elements"),
              st.get("aspheric_elements"), st.get("groups"), len(e.lens.surfaces), st.get("conjugate"),
              st.get("field_kind") or "none", e.lens.primary_um, e.licence, e.credit,
              ", ".join(e.patents) or None, int(st.get("placeholder_glasses") or 0), ck.get("efl_mm"),
              ck.get("efl_rel_diff"), None if within is None else int(bool(within)), int(in_default_search(e)),
              e.citation)
    glasses = []
    for i, s in enumerate(e.lens.surfaces, start=1):
        if s.medium is None:
            continue
        nd, vd, kind = _n_v(s.medium)
        blank = s.medium.glass is None and (nd, vd) == PLACEHOLDER
        glasses.append((e.id, i, s.medium.glass, nd, vd, kind, int(blank)))
    return design, glasses


_PATENT_NUMBER = re.compile(r"^([A-Z]{2})0*([0-9]+?)([A-Z][0-9]?)?$")


def normal_patent(number: str) -> str:
    """A patent number as one form: the country and the digits, without spaces, commas, slashes, dashes, leading
    zeros or kind code (``US002828671``, ``US 2,828,671 A`` are ``US2828671``; ``US 2025/0258361`` is
    ``US20250258361``); a short example suffix (``-1``) is dropped. A number in another form (a Japanese era year) is returned without its separators."""
    text = re.sub(r"[^A-Z0-9]", "", re.sub(r"-[0-9]{1,2}$", "", number.strip().upper()))
    m = _PATENT_NUMBER.match(text)
    return f"{m.group(1)}{m.group(2)}" if m else text


#: Two designs are one lens when every surface agrees to these, scaled to a focal length of 1: the same lens
#: from two sources agrees to about 1e-3; a patent's separate examples differ by 0.1 or more.
SAME_LENS = {"curvature": 0.01, "thickness": 0.005, "index": 0.01}


def lens_fingerprint(e: CollectionEntry) -> Optional[Tuple[Tuple[float, float, float], ...]]:
    """The lens scaled to a focal length of 1: per curved or glass surface its curvature, the thickness after it
    (a plane in air, such as the stop, adds its gap to the one before; the last, to the image, is left out) and
    the index after it at the d line. None without a stated focal length."""
    efl = e.stated.get("efl_mm") or e.checks.get("efl_mm")
    if not efl:
        return None
    rows: List[List[float]] = []
    previous = None
    for s in e.lens.surfaces:
        plane_in_air = math.isinf(s.radius) and s.medium is None and previous is None
        if plane_in_air and rows:
            rows[-1][1] += s.thickness / efl
        elif not plane_in_air:
            n = (_n_v(s.medium)[0] or 0.0) if s.medium is not None else 1.0
            rows.append([0.0 if math.isinf(s.radius) else efl / s.radius, s.thickness / efl, n])
        previous = s.medium
    if rows:
        rows[-1][1] = 0.0
    return tuple((c, t, n) for c, t, n in rows)


def same_lens(a: Sequence[Tuple[float, float, float]], b: Sequence[Tuple[float, float, float]]) -> bool:
    """Whether two fingerprints are one lens: the same surfaces, each within `SAME_LENS`."""
    return len(a) == len(b) and all(abs(x[0] - y[0]) <= SAME_LENS["curvature"] and
                                    abs(x[1] - y[1]) <= SAME_LENS["thickness"] and
                                    abs(x[2] - y[2]) <= SAME_LENS["index"] for x, y in zip(a, b))


def _groups(entries: List[CollectionEntry]) -> Dict[str, Tuple[str, int]]:
    """Each design's group: designs whose fingerprints are `same_lens`, compared within a shared patent or a
    coarse bucket of their surfaces; per design its group's id (the best design: in the default search, the
    smallest check difference, MIT, then the smallest id) and its rank in the group."""
    parent = {e.id: e.id for e in entries}

    def find_root(x: str) -> str:
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    prints = {e.id: lens_fingerprint(e) for e in entries}
    buckets: Dict[Tuple[Any, ...], List[str]] = {}
    for e in entries:
        fp = prints[e.id]
        if fp is None:
            continue
        buckets.setdefault(("surfaces", tuple(round(c, 1) for c, _, _ in fp)), []).append(e.id)
        for number in {normal_patent(p) for p in e.patents}:
            buckets.setdefault(("patent", number, len(fp)), []).append(e.id)
    for ids in buckets.values():
        for i, a in enumerate(ids):
            for b in ids[i + 1:]:
                ra, rb = find_root(a), find_root(b)
                if ra != rb and same_lens(prints[a], prints[b]):  # type: ignore[arg-type]
                    parent[max(ra, rb)] = min(ra, rb)
    members: Dict[str, List[CollectionEntry]] = {}
    for e in entries:
        members.setdefault(find_root(e.id), []).append(e)
    out: Dict[str, Tuple[str, int]] = {}
    for group in members.values():
        ranked = sorted(group, key=lambda e: (not in_default_search(e), e.checks.get("efl_rel_diff") is None,
                                              e.checks.get("efl_rel_diff") or 0.0, e.licence != "MIT", e.id))
        for k, e in enumerate(ranked):
            out[e.id] = (ranked[0].id, k)
    return out


def build_index(path: Optional[Path] = None) -> Path:
    """Write the collection's SQLite index (`INDEX_FILE`, tables `INDEX_TABLES`) from its ``designs.jsonl`` and
    ``refused.jsonl``, replacing any older one, and return its path."""
    import sqlite3  # noqa: PLC0415
    path = Path(path) if path is not None else default_collection_dir()
    target, tmp = path / INDEX_FILE, path / (INDEX_FILE + ".tmp")
    tmp.unlink(missing_ok=True)
    conn = sqlite3.connect(tmp)
    try:
        for name, (_, cols) in INDEX_TABLES.items():
            conn.execute(f'CREATE TABLE "{name}" (' + ", ".join(f'"{c}" {t}' for c, t, _ in cols) + ")")
        conn.execute('CREATE TABLE "_entries" ("id" TEXT PRIMARY KEY, "entry" TEXT)')
        conn.execute('CREATE TABLE "meta" ("key" TEXT PRIMARY KEY, "value" TEXT)')
        n = len(INDEX_TABLES["designs"][1])
        with open(path / "designs.jsonl", encoding="utf-8") as f:
            lines = [line.strip() for line in f if line.strip()]
        entries = [CollectionEntry.from_dict(json.loads(line)) for line in lines]
        group = _groups(entries)
        from .collection_reference import confirmation_of, confirmation_text  # noqa: PLC0415 -- imports this module
        size: Dict[str, int] = {}
        for g, _ in group.values():
            size[g] = size.get(g, 0) + 1
        for e, line in zip(entries, lines):
            design, glasses = _index_rows(e)
            g, rank = group[e.id]
            c = confirmation_of(e.id)
            design = design + (g, size[g], rank, confirmation_text(c) if c else None)
            conn.execute(f'INSERT INTO "designs" VALUES ({", ".join("?" * n)})', design)
            conn.executemany('INSERT INTO "glasses" VALUES (?, ?, ?, ?, ?, ?, ?)', glasses)
            conn.executemany('INSERT INTO "notes" VALUES (?, ?)', [(e.id, t) for t in e.notes])
            conn.execute('INSERT INTO "_entries" VALUES (?, ?)', (e.id, line))
        conn.executemany('INSERT INTO "refused" VALUES (?, ?, ?, ?)',
                         [(r["id"], r.get("title"), r["code"], r.get("detail")) for r in load_refusals(path)])
        for col in ("efl_mm", "f_number", "elements", "kind"):
            conn.execute(f'CREATE INDEX "designs_{col}" ON "designs" ("{col}")')
        conn.execute('CREATE INDEX "glasses_id" ON "glasses" ("id")')
        manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
        conn.executemany('INSERT INTO "meta" VALUES (?, ?)', [
            ("format", INDEX_FORMAT), ("source", str(manifest.get("source"))),
            ("version", str(manifest.get("version"))), ("checked", json.dumps(bool(manifest.get("checked"))))])
        conn.commit()
    finally:
        conn.close()
    os.replace(tmp, target)
    return target


def open_index(path: Optional[Path] = None) -> "sqlite3.Connection":  # noqa: F821 -- imported lazily
    """A read-only connection to the collection's index, built first when it is missing or older than
    ``designs.jsonl``.

    Raises:
        FileNotFoundError: no collection at ``path`` (build it first: the bridge's ``lens_collection build``).
    """
    import sqlite3  # noqa: PLC0415
    path = Path(path) if path is not None else default_collection_dir()
    designs, index = path / "designs.jsonl", path / INDEX_FILE
    if not designs.exists():
        raise FileNotFoundError(f"no lens collection at {path}: build it with "
                                "`python -m ray_tracing_shapely_optiland.lens_collection build`")
    if not index.exists() or index.stat().st_mtime < designs.stat().st_mtime:
        build_index(path)
    return sqlite3.connect(f"file:{index}?mode=ro", uri=True, check_same_thread=False)


def describe_index() -> Dict[str, Any]:
    """The index's tables: what a row is, and each column's type and meaning."""
    return {name: {"one_row_per": row, "columns": [{"name": c, "type": t, "meaning": m} for c, t, m in cols]}
            for name, (row, cols) in INDEX_TABLES.items()}


def find(*, focal_length_mm: Optional[Tuple[float, float]] = None, f_number_max: Optional[float] = None,
         elements_max: Optional[int] = None, elements_min: Optional[int] = None,
         half_field_min_deg: Optional[float] = None, kind: Optional[str] = None, title: Optional[str] = None,
         include_flagged: bool = False, every_variant: bool = False, confirmed_only: bool = False, limit: int = 50,
         path: Optional[Path] = None) -> List[Dict[str, Any]]:
    """The designs that meet every condition given, fastest first (then by id), as rows of ``designs``: each lens
    once (its group's design), unless ``every_variant``.

    Args:
        focal_length_mm: ``(lowest, highest)`` stated focal length, inclusive.
        f_number_max: this F-number or faster (f/2 or faster: 2.0).
        elements_max, elements_min: the powered elements, inclusive.
        half_field_min_deg: at least this half field.
        kind: upstream's lens type (``camera_lens``, ``eyepiece``, ...).
        title: a piece of the title, case ignored.
        include_flagged: also the designs outside the default search (unchecked, off by more than 1 %, holding the
            blank glass, or of unknown licence).
        every_variant: every design of a group, not only the one that stands for it.
        confirmed_only: only designs a second source or the patent confirms (``confirmed_by``).
        limit: the most rows returned.
        path: the collection's folder; `default_collection_dir` by default.
    """
    where, args = [], []  # type: List[str], List[Any]
    if focal_length_mm is not None:
        lo, hi = sorted(float(x) for x in focal_length_mm)
        where.append("efl_mm BETWEEN ? AND ?")
        args += [lo, hi]
    for col, op, value in (("f_number", "<=", f_number_max), ("elements", "<=", elements_max),
                           ("elements", ">=", elements_min), ("half_field_deg", ">=", half_field_min_deg),
                           ("kind", "=", kind)):
        if value is not None:
            where.append(f"{col} {op} ?")
            args.append(value)
    if title:
        where.append("LOWER(title) LIKE ?")
        args.append(f"%{title.lower()}%")
    if not include_flagged:
        where.append("in_default_search = 1")
    if confirmed_only:
        where.append("confirmed_by IS NOT NULL")
    kept = 'SELECT * FROM "designs"' + (" WHERE " + " AND ".join(where) if where else "")
    if not every_variant:
        # Each lens once: of the rows the filter keeps, its group's best.
        kept = ('SELECT * FROM (SELECT *, ROW_NUMBER() OVER (PARTITION BY group_id ORDER BY group_rank) AS "_one" '
                f'FROM ({kept})) WHERE "_one" = 1')
    sql = f"SELECT * FROM ({kept}) ORDER BY f_number IS NULL, f_number, id LIMIT ?"
    conn = open_index(path)
    try:
        cur = conn.execute(sql, args + [int(limit)])
        cols = [d[0] for d in cur.description]
        return [{k: v for k, v in zip(cols, row) if k != "_one"} for row in cur]
    finally:
        conn.close()


def entry(entry_id: str, path: Optional[Path] = None) -> CollectionEntry:
    """One entry of the collection, by its id.

    Raises:
        KeyError: no such entry (a refused record says why it is not there).
    """
    conn = open_index(path)
    try:
        row = conn.execute('SELECT "entry" FROM "_entries" WHERE id = ?', (entry_id,)).fetchone()
        if row is None:
            why = conn.execute('SELECT code, detail FROM "refused" WHERE id = ?', (entry_id,)).fetchone()
            raise KeyError(f"no design {entry_id!r} in the collection" +
                           (f": it was refused ({why[0]}: {why[1]})" if why else ""))
    finally:
        conn.close()
    return CollectionEntry.from_dict(json.loads(row[0]))


__all__ = ["ENTRY_FORMAT", "INDEX_FILE", "INDEX_FORMAT", "INDEX_TABLES", "PINNED_VERSION", "SOURCE", "UPSTREAM_AIR_D",
           "CollectionEntry", "ConversionRefused", "build_collection", "build_index", "convert", "corpus_root",
           "default_collection_dir", "describe_index", "entry", "find", "in_default_search", "installed_version",
           "SAME_LENS", "lens_fingerprint", "load_collection", "load_refusals", "normal_patent", "open_index",
           "read_corpus", "read_notices", "same_lens"]
