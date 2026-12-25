---
id: C-IMG-58
title: A notebook's claims as a graph - each claim a check_against node fed by the general blocks, the graph's Checked table its claim nodes' outputs in the document's order, each verdict the notebook's for the claims it rebuilds
parties:
  provides: blocks (blocks/claims.py: checked_table, with check_against, value_at, combine_numbers, table_difference); imaging_agentic (the general lens blocks the graph is made of)
  relies:   C-IMG-56's claim blocks; C-IMG-55's general blocks; C-IMG-48's lens database and its chief ray; the graph package's check_graph and GraphRunner (KA10)
binds: blocks (ray_tracing_shapely/blocks/claims.py)
port: null
viewpoint: structural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_block_claims.py::test_a_graph_of_claims_gives_its_checked_table_in_order
witness: src-python/ray_tracing_shapely_optiland/tests/test_lens_general.py::test_a_lens_claim_as_a_graph_gives_the_number_the_blocks_give
tracked_by: null
conflicts_with: null
refines: C-IMG-56
rationale: KC9
since: 0.7
---

# C-IMG-58 — A notebook's claims as a graph

**Assumptions.** A notebook's claim compares a number its code computes with a reference. The same number can be
had from the general blocks: a lens from its listing, its tables asked by one query, the number picked out of an
output (`value_at`), two numbers made one (`combine_numbers`), a table set against a printed one
(`table_difference`).

**Guarantees.**
- `checked_table(doc, outputs)` is the outputs of the document's `check_against` nodes, each with its node's id, in
  the order the document lists them. A claim that fails is in it, failing.
- A claim node's value is the number the blocks give: the graph adds no arithmetic of its own beyond
  `combine_numbers` and the query it asks.
- A notebook rebuilt as a graph names, for each graph claim, the notebook claim it rebuilds; a notebook claim made
  of several graph claims holds when all hold. A claim the graph does not rebuild is listed with the block it would
  need or the reason it stays in the notebook (a refusal, a second route to the same number, the book's numbers set
  against each other).

**On violation.** A claim node with no output (the graph not run to it) raises `KeyError`. A verdict that differs
from the notebook's is not raised by the blocks: the notebook that sets the two tables side by side reports it.
