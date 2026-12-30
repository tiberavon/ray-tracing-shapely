---
id: C-IMG-06
title: The lens tools reach an assistant only when registered, read the lenses set in the extension context, change none of them, and answer an error as a result
parties:
  provides: imaging_agentic (ray_tracing_shapely_optiland.lens_agentic: list_lenses, describe_lens, lens_aberrations, lens_section_check, lens_merit, lens_sampling, describe_lens_schema, query_lens, lens_stop_shift, lens_sensitivity, lens_limit, trace_lens_section, lens_wavefront_by_surface, set_lens_context); agentic_layer (set_extension_context, register_tool)
  relies:   MCP clients / LLM agents asking about a lens
binds: null
port: P-AGENTIC-ENVELOPE
viewpoint: agentic
status: enforced
failure_mode: loud
checked_by: src-python/ray_tracing_shapely_optiland/tests/test_lens_blocks.py::test_the_lens_tools_read_what_is_set; src-python/ray_tracing_shapely_optiland/tests/test_agentic_3d.py::test_register_adds_the_twenty_one_tools_once
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_blocks.py::test_the_lens_tools_read_what_is_set
tracked_by: null
conflicts_with: null
refines: C-AGENT-02
rationale: KA9
since: 0.6
---

# C-IMG-06 — An assistant can read a lens, and only read it

**Assumptions.** Lenses are set by the person or the notebook
(`set_lens_context`), each under a name.

**Guarantees.**
- `agentic.register()` adds the twelve lens tools with the 3D ones, once.
  They are never registered at import.
- Without a lens set, or with a name not set, a tool answers
  `{"status": "error"}` with what to call or the names it has. It never
  raises (`C-AGENT-01`).
- `describe_lens` gives the specification, first order, wave coefficients,
  RMS spot and distortion; `lens_aberrations` the wave coefficients surface
  by surface, with their unit, wavelength, sign and terms (`C-IMG-62`);
  `lens_wavefront_by_surface` the Zernike terms each surface adds to the
  real wavefront, with the Seidel terms in the same units (`C-IMG-63`);
  `lens_section_check` the 2D comparison (`C-IMG-05`) without
  its per-ray table. The database tools (`describe_lens_schema`,
  `query_lens`, `lens_stop_shift`, `lens_sensitivity`, `lens_limit`) are
  `C-IMG-48`'s. `trace_lens_section` runs the 2D section into a context of
  its own, named after the lens (`C-IMG-49`): the one tool that adds
  something, a context, and leaves the active one as it was.
- No tool changes a lens: its JSON form is the same after every call.

**Not covered.** Designing or optimising a lens through the tools: that is
the blocks' and the graph's.

**Checked by.** `test_lens_blocks.py`, `test_agentic_3d.py`.
