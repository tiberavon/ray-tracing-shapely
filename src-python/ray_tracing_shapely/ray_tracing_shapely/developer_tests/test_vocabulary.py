"""
Python-specific module: test vocabulary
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
VOCABULARY -- the imaging modules' parameters use the vocabulary's words
(dev_doc/architecture/05_vocabulary.md; C-VOCAB-02)
===============================================================================

An agent reads a function through its parameters' names. `05_vocabulary.md`
rules some names out because they have more than one meaning or hide a unit
(`wavelength` without µm or nm; `field` without saying angle, height or
fraction; `clear` for a semi-diameter). This test reads the public functions
and dataclass fields of the imaging modules, without importing them, and
fails on a ruled-out name that is not in `KNOWN`. `KNOWN` holds the names
published before the rule: it only shrinks, so a name that is fixed must also
leave the list, and the test fails until it does.

The core's imaging modules are always read. The Optiland bridge's are read in
a repository checkout, where its source sits beside the core's.
===============================================================================
"""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

import ray_tracing_shapely.optical_elements.imaging as _imaging

#: A ruled-out parameter name, and the word to use instead (05_vocabulary.md).
RULED_OUT = {
    "wavelength": "wavelength_um, or wavelength_nm at a block boundary",
    "wavelengths": "wavelengths_um, or wavelengths_nm at a block boundary",
    "lam": "wavelength_um",
    "field_deg": "field_angle_deg, or field_angles_deg for several",
    "half_field": "half_field_deg",
    "fields": "field_angles_deg, field_heights or field_hy",
    "field": "field_angle_deg, field_height or field_hy",
    "clear": "semi_diameter",
    "clear_radius": "semi_diameter",
    "clear_aperture": "semi_diameter",
}

#: The ruled-out names published before the rule, as module.function:parameter. Only shrinks.
KNOWN = frozenset({
    "decentred.DecentredSurface:clear",
    "gaussian_beam.beam_from_q:wavelength",
    "gaussian_beam.beam_radius:wavelength",
    "gaussian_beam.divergence:wavelength",
    "gaussian_beam.q_parameter:wavelength",
    "gaussian_beam.rayleigh_range:wavelength",
    "gaussian_beam.wavefront_radius:wavelength",
    "lens_blocks.lens_section:fields",
    "lens_blocks.lens_section:wavelength",
    "lens_blocks.lens_specification:half_field",
    "lens_blocks.reaim_lens:half_field",
    "lens_blocks.spectral_weights:wavelengths",
    "lens_catadioptric.blocked_rays:field",
    "lens_catadioptric.catadioptric_optic:field_deg",
    "lens_catadioptric.draw_faces:fields",
    "lens_catadioptric.draw_faces_3d:field",
    "lens_catadioptric.face_extents:fields",
    "lens_catadioptric.obscured_share:field",
    "lens_colour.best_foci:field",
    "lens_colour.best_foci:wavelengths",
    "lens_colour.paraxial_foci:wavelengths",
    "lens_colour.zonal_foci:wavelength",
    "lens_configurations.desensitising:fields",
    "lens_configurations.wavefront_residuals:fields",
    "lens_design.QualityTarget:field",
    "lens_design.merit_by_categories:fields",
    "lens_design.optimise_rms:fields",
    "lens_design.separation_for:half_field",
    "lens_evaluation.ee_radius_um:field",
    "lens_evaluation.mtf_at:field",
    "lens_evaluation.rms_wavefront:field",
    "lens_evaluation.strehl_fft:field",
    "lens_evaluation.strehl_seidel:field",
    "lens_ghosts.ghosts_3d:field",
    "lens_ghosts.real_ghosts:field",
    "lens_merit.focal_lines:field",
    "lens_merit.kidger_items:fields",
    "lens_merit.pupil_for_cosines:field",
    "lens_merit.ray_heights:fields",
    "lens_miniature.highest_nyquist:fields",
    "lens_mirrors.mirror_optic:field_deg",
    "lens_mirrors.two_mirror_optic:field_deg",
    "lens_operating.distortion_by_field:fields",
    "lens_operating.mtf_curves:wavelengths",
    "lens_operating.opd_by_field:fields",
    "lens_operating.opd_by_field:wavelengths",
    "lens_operating.through_focus_mtf:wavelengths",
    "lens_operations.rebuilt:fields",
    "lens_orders.astigmatic_foci:field",
    "lens_section.compare_section:fields",
    "lens_section.field_pupils:fields",
    "lens_section.lit_section:fields",
    "lens_staged.axial_rms_spot:wavelengths",
    "lens_staged.minimum_ray_set:fields",
    "lens_staged.ray_set_errors:wavelengths",
    "lens_staged.rms_wavefront_errors:field",
    "lens_staged.rms_wavefront_errors:wavelengths",
    "lens_stock.optimise:fields",
    "lens_stock.ray_heights:fields",
    "lens_stock.rms_summary:fields",
    "lens_stock.wavefront_rms:fields",
    "lens_tables.aimed_chief_start:field_deg",
    "lens_tables.seidel_table_from_optic:field_deg",
    "lens_tolerance.build_tolerancing:fields",
    "lens_tolerance.compensated_rms:field",
    "lens_tolerance.compensated_rms:wavelengths",
    "lens_tolerance.mtf_at_best_focus:wavelengths",
    "lens_vignetting.compare_vignetting:fields",
    "lens_vignetting.section_vignetting:fields",
    "lens_vignetting.vignetting_factors:fields",
    "lens_zoom.listing_optic:fields",
    "miniature.MtfTarget:field",
    "miniature.image_circle:half_field",
    "mirrors.MirrorSystem.surfaces:field",
    "mirrors.TwoMirror.surfaces:field",
    "mirrors.trace:field",
    "pupils.pupil_coefficients:wavelength",
    "pupils.pupil_from_image:wavelength",
    "sampling.area_weights:fields",
    "seidel_tables.aimed_chief_start:field",
    "seidel_tables.seidel_table:field",
    "structural.SeidelSums.wave_coefficients:wavelength",
    "two_group.TwoGroup:half_field",
    "zoom.ZoomListing:clear",
})


def _bridge_dir() -> Path | None:
    for parent in Path(__file__).resolve().parents:
        candidate = parent / "src-python" / "ray_tracing_shapely_optiland" / "ray_tracing_shapely_optiland"
        if candidate.is_dir():
            return candidate
    return None


def _modules() -> list[Path]:
    files = sorted(Path(_imaging.__file__).parent.glob("*.py"))
    bridge = _bridge_dir()
    if bridge is not None:
        files += sorted(bridge.glob("lens_*.py")) + [bridge / "imaging.py"]
    return [f for f in files if f.name != "__init__.py"]


def _ruled_out_names(path: Path) -> set[str]:
    found: set[str] = set()
    module = path.stem

    def visit(node: ast.AST, prefix: str) -> None:
        for item in getattr(node, "body", []):
            if isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)) and not item.name.startswith("_"):
                for arg in item.args.args + item.args.kwonlyargs:
                    if arg.arg in RULED_OUT:
                        found.add(f"{module}.{prefix}{item.name}:{arg.arg}")
            elif isinstance(item, ast.ClassDef) and not item.name.startswith("_"):
                for field in item.body:
                    if (isinstance(field, ast.AnnAssign) and isinstance(field.target, ast.Name)
                            and field.target.id in RULED_OUT):
                        found.add(f"{module}.{item.name}:{field.target.id}")
                visit(item, f"{item.name}.")

    visit(ast.parse(path.read_text(encoding="utf-8")), "")
    return found


def _scan() -> tuple[set[str], set[str]]:
    modules = _modules()
    found: set[str] = set()
    for path in modules:
        found |= _ruled_out_names(path)
    scanned = {p.stem for p in modules}
    return found, {k for k in KNOWN if k.split(".", 1)[0] in scanned}


def test_no_new_parameter_takes_a_ruled_out_name():
    found, _ = _scan()
    new = sorted(found - KNOWN)
    assert not new, "use the vocabulary's word (05_vocabulary.md): " + "; ".join(
        f"{n} -> {RULED_OUT[n.rsplit(':', 1)[1]]}" for n in new)


def test_the_known_list_only_shrinks():
    found, known = _scan()
    fixed = sorted(known - found)
    assert not fixed, f"these names were fixed or removed; take them out of KNOWN: {fixed}"


def test_the_rule_reads_the_bridge_in_a_checkout():
    if _bridge_dir() is None:
        pytest.skip("not in a repository checkout: the bridge's source is not beside the core's")
    assert any(p.name == "lens_design.py" for p in _modules())
