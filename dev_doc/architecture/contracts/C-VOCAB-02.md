---
id: C-VOCAB-02
title: The imaging modules' parameters use the vocabulary's words, and no name is both a block and an agent tool
parties:
  provides: imaging_algebra, imaging_measures, imaging_agentic (every public function and dataclass field of the core's optical_elements/imaging/ and the bridge's imaging.py and lens_*.py; the lens blocks and the lens tools)
  relies:   AI assistants and the programs acting for them, which read a function through its parameters' names and reach blocks and tools by name
binds: imaging_algebra (ray_tracing_shapely/optical_elements/imaging/); imaging_measures (ray_tracing_shapely_optiland/imaging.py, lens_*.py); imaging_agentic (ray_tracing_shapely_optiland/lens_blocks.py, lens_agentic.py)
port: P-LENS-PRESCRIPTION
viewpoint: structural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vocabulary.py::test_no_new_parameter_takes_a_ruled_out_name; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_vocabulary.py::test_the_known_list_only_shrinks; src-python/ray_tracing_shapely_optiland/tests/test_lens_vocabulary.py::test_no_new_name_is_both_a_block_and_a_tool
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_vocabulary.py::test_the_shared_list_only_shrinks
tracked_by: null
conflicts_with: null
refines: C-VOCAB-01
rationale: KA9
since: 0.7
---

# C-VOCAB-02 — A lens's words mean one thing

**Assumptions.** None on any caller.

**Guarantees.**
- No public function or dataclass field of the imaging modules takes a name
  that `05_vocabulary.md` rules out: a wavelength without its unit
  (`wavelength`, `wavelengths`, `lam`), a field without saying whether it is
  an angle, a height or a fraction (`field`, `fields`, `field_deg`,
  `half_field`), or `clear` and its variants for a semi-diameter. New code
  takes the word the page gives.
- No name is both a block and an agent tool.

**Invariants.** The names published before the rule are listed in the tests
(`KNOWN`, `SHARED_BEFORE_THE_RULE`) and keep working. The lists only shrink: a
name that is fixed must leave its list, or the test fails.

**On violation.** Nothing breaks at once, which is why it is checked: an
agent reads `field=0.7` as degrees, or as 0.7 of the field, or calls the
tool when it meant the block, and gets a wrong answer that looks right.
