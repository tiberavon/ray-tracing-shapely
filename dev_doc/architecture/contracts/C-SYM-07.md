---
id: C-SYM-07
title: The reduction report claims a 2D result exact only for the rays the declared generator makes it exact for, and says which
parties:
  provides: nonimaging_design (generators.reduction_report, generators.reduce_one)
  relies:   whoever reads a 2D trace as a statement about a solid (the profile export's user, the 3D bridge, an agent reporting a design)
binds: nonimaging_design (generators.py)
port: null
viewpoint: behavioural
status: enforced
failure_mode: silent
checked_by: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_generators.py::test_the_reduction_report_claims_only_what_the_generator_gives; src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_generators.py::test_the_groups
witness: src-python/ray_tracing_shapely/ray_tracing_shapely/developer_tests/test_generators.py::test_the_editor_and_the_tools
tracked_by: null
conflicts_with: null
refines: null
rationale: KD5
since: 0.4
---

# C-SYM-07 — A 2D trace is exact for the rays its generator says, and no others

**Assumptions.** Each optic of a scene may declare a generator, how its
section becomes a solid: an extrusion (a length, its ends), a revolve (an
axis), or free. The section does not decide it, so nothing is assumed: an
optic that declares none has none.

**Guarantees.**
- **Each optic claims what its generator gives, and no more:**
  - an extrusion of mirrors only: all rays (every medium is air, so the
    apparent index √(n² − p₃²) scales away, Chaves eq. 17.22);
  - an extrusion with a glass: rays in the section plane, p₃ = 0. The report
    says why the others differ: a skew ray refracts by
    √(n² − p₃²)/√(1 − p₃²) (eq. 17.17), 1.50, 1.63 and 1.86 for n = 1.5 at
    p₃ = 0, 0.5 and 0.7;
  - a revolve: meridional rays, h = 0 (eq. 17.28, 17.37);
  - free, or no generator: nothing.
- **The scene claims the narrowest of its optics' claims**, and only when they
  share one group: extrusions together, or revolves about one axis. A mix, two
  axes, or an optic with no generator gives a scene exact for no 3D ray, with
  the reason.
- **The light widens a claim only when it must:** a revolve whose only
  sources are points on its axis, and whose receivers are symmetric about it,
  is exact for all the rays those sources emit, since each lies in a meridian
  plane.

**If the assumption is violated.** A wrong generator gives a wrong claim, and
nothing traced shows it: the failure is silent. That is why the generator is
the user's declaration, offered by the element (`generators.offers`) and
shown where the user sees it (the builder's inspector, `list_generators`),
never guessed.

**Checked by.** `test_generators.py`: the hand cases (a trough CPC, the RR
lens extruded and revolved, with its point source on and off the axis, free,
undeclared, a revolve and an extrusion together) and the groups.
