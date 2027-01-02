# `imaging_agentic`

An imaging lens on a wire for the graph, and in front of an agent.

A lens designed in a notebook is a live Optiland object. This component gives
it the two forms the rest of the program needs. **On a wire**, a lens is a
value type (`lens`, with its JSON form) that blocks pass from one to the
next, so a graph can specify, construct, change, optimise and draw a lens,
and a user can edit any step. **In front of an agent**, a set lens is read
by tools that answer with the envelope every tool uses.

Today it covers the steps of Sasián's method and the lens operations. It is
the place where the other books' instruments join the graph and the agent's
tools.

## Concepts this component realises

- **`KA9`.** Each block checks its inputs at the wire: a specification, a
  lens, quantities with their units.
- **`KA4`**, **`KA3`.** The lens tools answer `{"status": ...}` with plain
  data, and never raise.
- **`KA5`.** A lens reaches the tools through the core's context registry,
  in the namespaced slot `optiland.lenses`.
- **`KA10`.** A graph of lens blocks runs only as the notebook it compiles
  to.
- **`KC9`.** Each block is a step of the design, recorded on the lens it
  returns (`steps`).
- **`KC8`.** The tools report per surface where the measures do.
- **`KD16`.** The collection index an agent queries by SQL carries each
  design's `confirmed_by`, so a design found says what confirms it, or that
  nothing does yet.

## Modules

| File | What it holds |
|---|---|
| `ray_tracing_shapely_optiland/lens_blocks.py` | The `lens_specification` and `lens` value types and the lens blocks: specify, construct (`two_doublet_lens`, from f_A and d or a layout, its construction's numbers readable, `generated_lens`), edit (`edit_lens`, and `scale_lens`, `reverse_lens`, `split_lens_element`, `bend_lens_element`, `reaim_lens`, `lens_offsets` as its operations), optimise (with a staged `merit`), measure (`lens_metrics`, `lens_merit`, `spectral_weights`), draw (`lens_view`, `lens_section`, traced on request), the record (`prescription_of_lens`, `lens_from_prescription`); two graph templates. |
| `ray_tracing_shapely_optiland/lens_general.py` | The general lens blocks, each one step on any lens: `lens_from_listing`, `first_order_layout`, `thin_solve`, `join_lens`, `choose_glass`, `thicken_lens`, `lens_tables`, `lens_tolerance`, `merit_function` (the `merit` type's stages); `thin_solve` and `join_lens` read a `first_order_layout`'s groups and separation; `lens_tables` asks the Seidel tables with the paraxial or the aimed chief ray; two graph templates (`lens_steps`, `lens_recipe`). |
| `ray_tracing_shapely_optiland/lens_recipe.py` | The books' common recipe as a flow (`LensRecipeFlow`, the flow kind `lens_recipe`): specification, layout, Petzval budget, groups (thin solves, bricks, chains of surface rules, the two-doublet construction), glass, thickness, a staged merit run as a job, limits, tolerances, a reference set beside; each box's decision recorded with the lens it made (`steps/<nn>_<box>.json`); `run_recipe` answers every box. |
| `ray_tracing_shapely_optiland/lens_agentic.py` | Thirteen tools on the lenses set in the context: seven summaries (`list_lenses`, `describe_lens`, `lens_aberrations`, `lens_wavefront_by_surface`, `lens_section_check`, `lens_merit`, `lens_sampling`) and five on the lens database (`describe_lens_schema`, `query_lens`, `lens_stop_shift`, `lens_sensitivity`, `lens_limit`), and one that runs the 2D section into a context of its own, its faces mapped to the surfaces (`trace_lens_section`). The lens collection's three tools (`imaging_measures`'s `lens_collection.py`: `describe_collection_schema`, `query_collection`, `open_collection_design`) put a published design among these lenses. |

## What it produces

- **`P-LENS`**: a lens on a wire, its specification, Optiland lens and steps;
  its JSON form carries its `P-LENS-PRESCRIPTION`.
- Lens blocks in the block registry, and lens tools in `P-TOOL-REGISTRY`,
  answering with `P-AGENTIC-ENVELOPE`.

## What it needs from elsewhere

- **`P-LENS-SPEC`** from `imaging_measures`, and **`P-LENS-PRESCRIPTION`**
  from `imaging_algebra` through `imaging_measures`.
- **`P-LENS-DATABASE`** from `imaging_measures`, which the five database
  tools query, one database per lens.
- The design steps and measures of `imaging_measures`.
- `blocks`: the block registry and value types; `graph` for templates.
- **`P-KERNEL-CONTEXT`** and **`P-TOOL-REGISTRY`** from `agentic_layer`.
- `optiland_scene_bridge`'s `to_3d` and `spot_3d`, which take a lens's
  section into the 3D scene.

## Promises this component makes and relies on

| Contract | This component's part |
|---|---|
| `C-IMG-03` | **Shares** it with `imaging_measures`. A design report is never a prescription alone: it carries the specification, the construction, its steps, the lens and its glasses with their catalogues. |
| `C-IMG-06` | **Makes** it. The lens tools reach an assistant only when registered, read the lenses set in the extension context, change none of them, and answer an error as a result. |
| `C-IMG-07` | **Shares** it with `imaging_measures`. With hard edges, the re-solve and the optimiser keep every element's and every air space's edge at its real rays' height as constraints, or name the surface whose rays a face cannot reach. |
| `C-IMG-08` | **Shares** it with `imaging_algebra`, `imaging_measures`. A lens on its axis, or with a group moved off it, is one lens in the sequential trace, the 2D section and the 3D trace. |
| `C-IMG-18` | **Shares** it with `imaging_algebra`, `imaging_measures`. A lens operation keeps what it should (scaled, the aberrations in proportion and the distortion in per cent; turned round, the even terms; split or bent, the element's focal length), and the merit function by categories is the merit function. |
| `C-IMG-47` | **Shares** it with `imaging_measures`. Every builder's lens is its record's lens - an Optiland Optic read back as a LensPrescription and built again is the same lens, surface by surface, Seidel sums and real rays exactly. |
| `C-IMG-48` | **Shares** it with `imaging_algebra`, `imaging_measures`. A lens is asked by SQL - thirteen tables filled from its record by the functions that already compute each number, only when a query names them, read-only and capped, and five tools that read them. |
| `C-IMG-49` | **Shares** it with `imaging_algebra`, `imaging_measures`. A lens's section is traced on request into a context of its own - each object and face mapped to the lens's surface, in a barrel with a mount ring at each rim, its rims the record's clear semi-diameters, for the questions a sequential trace cannot answer. |
| `C-IMG-62` | **Shares** it with `imaging_algebra`. Wave coefficients in waves take the wavelength in µm and refuse a value that is not light in µm; lengths have their own name; the agent tool's answer carries its unit, wavelength, sign and terms. |
| `C-IMG-63` | **Shares** it with `imaging_measures`. Each surface's share of the real wavefront is the change of the Zernike fit across it, each space measured against its own reference; the surfaces and the image shift add up to Optiland's ZernikeOPD, and the agent tool's answer carries its unit, sign and the Seidel terms in the same units. |
| `C-IMG-55` | **Makes** it. The general lens blocks - each one step of a design on any lens (read a listing, a first-order layout, a thin solve, a join, glass chosen, thickened, its tables, its tolerances), edit_lens doing what the five operation blocks do with each operation taking only its own inputs, and a staged merit function run stage by stage. |
| `C-IMG-57` | **Makes** it. The lens recipe as a flow - one box per step of the books' common recipe (specify, lay out, budget the Petzval sum, solve the groups, choose glass, thicken, optimise in stages, find the limits, tolerance, set beside a reference), each decision recorded with the lens it made, the flow's lens the lens the same blocks give in the same order. |
| `C-IMG-58` | **Shares** it with `blocks`. A notebook's claims as a graph - each claim a check_against node fed by the general blocks, the graph's Checked table its claim nodes' outputs in the document's order, each verdict the notebook's for the claims it rebuilds. |
| `C-VOCAB-02` | **Shares** it with `imaging_algebra`, `imaging_measures`. The imaging modules' parameters use the vocabulary's words, and no name is both a block and an agent tool. |

## How it is shipped

In the Optiland bridge distribution, `ray_tracing_shapely_optiland`. The
tools are registered by `ray_tracing_shapely_optiland.agentic.register()`; the
server needs the core's `agentic` extra.
